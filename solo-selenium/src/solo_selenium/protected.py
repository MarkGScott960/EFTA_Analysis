"""The one gate every sample, labeling sheet, viewer, and export passes its pages through.

    exclude_protected(config, rows)          keep only pages that may be shown to a person or an LLM
    assert_no_protected(config, rows)        raise if any row would have been removed
    protected_files(config)                  files holding at least one protected page
    exclude_protected_files(config, rows)    drop every row of such a file

All of them fail closed. A page is kept only when the list positively clears it: it must
have a row in pages (it was read) and no row in protectedPages. If the list is missing,
unfinished, or older than the tables it was built from, nothing is returned and
ProtectedListError is raised.

Local, non-agentic tools (OCR engines, detectors, hashing) do not use this module; they
may read listed pages, and their output stays in the working tier.
"""
import collections

import pyarrow as pa

from . import io as ssio
from .runner import StageStop, latest_complete_record, table_base
from .schemas import load_schema

PAGE_KEY = ("dataSet", "fileId", "pageNo")
FILE_KEY = ("dataSet", "fileId")
KEY_TYPES = {"dataSet": pa.string(), "fileId": pa.int64(), "pageNo": pa.int32()}
Family = collections.namedtuple("Family", "read derive protected")


class ProtectedListError(Exception):
    """The protected-page list is missing, unfinished, or out of date; nothing may be shown."""


def family(name="layer1"):
    """The three stages whose tables go together: the layer 1 tables, or the pilot's."""
    if name == "layer1":
        from .stages.layer1_derive import Layer1Derive
        from .stages.layer1_read import Layer1Read
        from .stages.protected_pages import ProtectedPages
        return Family(Layer1Read(), Layer1Derive(), ProtectedPages())
    if name == "pilot":
        from .stages.layer1_pilot import Layer1DerivePilot, Layer1ReadPilot, ProtectedPagesPilot
        return Family(Layer1ReadPilot(), Layer1DerivePilot(), ProtectedPagesPilot())
    raise ValueError(f"unknown table family '{name}'")


def _read(config, stage, tableName, columns):
    base = table_base(config, stage, tableName, load_schema(tableName, config.schemasDir))
    return ssio.read_table_dir(base, columns=columns)


def load_protected(config, familyName="layer1"):
    """Return (known pages, protected pages) as tables of dataSet, fileId, pageNo. Fails closed."""
    stages = family(familyName)
    record = latest_complete_record(config, stages.protected.name)
    if record is None:
        raise ProtectedListError("The protected-page list has not been built. Run the protected-pages stage "
                                 "first; until then no page may be shown.")
    try:
        current = stages.protected.input_hashes(config)
    except StageStop as stop:
        raise ProtectedListError(f"The protected-page list cannot be checked against its inputs: {stop}") from None
    if record.get("inputHashes") != current or record.get("stageConfigHash") != config.stage_config_hash(
            stages.protected.configKeys):
        raise ProtectedListError("The protected-page list is older than the layer 1 tables or the settings it is "
                                 "built from. Re-run the protected-pages stage; until then no page may be shown.")
    try:
        known = _read(config, stages.read, "pages", list(PAGE_KEY))
    except FileNotFoundError:
        raise ProtectedListError("The pages table is missing; no page may be shown.") from None
    try:
        listed = _read(config, stages.protected, "protectedPages", list(PAGE_KEY))
    except FileNotFoundError:
        raise ProtectedListError("The protected-page table is missing; no page may be shown.") from None
    if listed.num_rows != record["outputs"]["protectedPages"]["rows"]:
        raise ProtectedListError("The protected-page table on disk does not match its run record; "
                                 "no page may be shown.")
    return known, listed


def _as_table(rows, keys):
    if isinstance(rows, pa.Table):
        table = rows
    else:
        rows = list(rows)
        if not rows:
            return pa.table({key: pa.array([], type=KEY_TYPES[key]) for key in keys}), True
        table = pa.Table.from_pylist(rows)
    for key in keys:
        if key not in table.column_names:
            raise ValueError(f"rows need the columns {', '.join(keys)}")
        table = table.set_column(table.column_names.index(key), key, table.column(key).cast(KEY_TYPES[key]))
    return table, not isinstance(rows, pa.Table)


def _keep(table, keys, mustBeIn, mustNotBeIn):
    """Rows of table whose key is in mustBeIn and not in mustNotBeIn, in their original order."""
    order = "__rowOrder"
    table = table.append_column(order, pa.array(range(table.num_rows), type=pa.int64()))
    kept = table.join(mustBeIn.select(list(keys)).group_by(list(keys)).aggregate([]), keys=list(keys),
                      join_type="left semi")
    kept = kept.join(mustNotBeIn.select(list(keys)).group_by(list(keys)).aggregate([]), keys=list(keys),
                     join_type="left anti")
    return kept.sort_by(order).drop_columns([order])


def exclude_protected(config, rows, familyName="layer1"):
    """Return the rows (a table, or a list of dicts, with dataSet, fileId, pageNo) that may be shown."""
    known, listed = load_protected(config, familyName)
    table, wasList = _as_table(rows, PAGE_KEY)
    kept = _keep(table, PAGE_KEY, known, listed)
    return kept.to_pylist() if wasList else kept


def assert_no_protected(config, rows, familyName="layer1"):
    """Raise ProtectedListError if any row is a protected or unknown page. For use right before showing."""
    table, _ = _as_table(rows, PAGE_KEY)
    kept = exclude_protected(config, table, familyName)
    if kept.num_rows != table.num_rows:
        raise ProtectedListError(f"{table.num_rows - kept.num_rows} of {table.num_rows} pages are protected or "
                                 "unknown and may not be shown.")
    return rows


def protected_files(config, familyName="layer1"):
    """Table of dataSet, fileId, protectedPageCount: every file with at least one protected page."""
    _, listed = load_protected(config, familyName)
    counted = listed.group_by(list(FILE_KEY)).aggregate([("pageNo", "count")])
    return counted.rename_columns([name if name != "pageNo_count" else "protectedPageCount"
                                   for name in counted.column_names]).sort_by(
        [("dataSet", "ascending"), ("fileId", "ascending")])


def exclude_protected_files(config, rows, familyName="layer1"):
    """Drop every row (dataSet, fileId, ...) of a file that holds a protected page or was never read."""
    known, listed = load_protected(config, familyName)
    table, wasList = _as_table(rows, FILE_KEY)
    kept = _keep(table, FILE_KEY, known, listed)
    return kept.to_pylist() if wasList else kept
