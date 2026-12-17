"""Parquet read and write, atomic rename, hashing, and the write guard.

Every write in the project goes through this module, and every write is refused
if its target lies under the raw release (dataRoot).
"""
import hashlib
import json
import os
from pathlib import Path

import pyarrow as pa
import pyarrow.csv as pacsv
import pyarrow.dataset as pads
import pyarrow.parquet as pq

from .config import is_inside

# Fixed writer settings, so the same rows give the same layout on every machine.
PARQUET_SETTINGS = {
    "compression": "zstd",
    "compression_level": 3,
    "use_dictionary": True,
    "write_statistics": True,
    "version": "2.6",
    "data_page_version": "1.0",
    "row_group_size": 1_000_000,
}
TEMP_MARK = ".tmp-"


class WriteGuardError(Exception):
    """A write was attempted under the raw release."""


def assert_outside_data_root(path, dataRoot):
    """Refuse any write whose target is the raw release or lies under it."""
    if dataRoot is not None and is_inside(path, dataRoot):
        raise WriteGuardError(f"refusing to write under the raw release: {path}")


def _temp_path(path):
    return Path(str(path) + f"{TEMP_MARK}{os.getpid()}")


def write_parquet_atomic(table, path, dataRoot):
    """Write a table to a temporary name, then rename it into place."""
    path = Path(path)
    assert_outside_data_root(path, dataRoot)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = _temp_path(path)
    pq.write_table(table, temp, **PARQUET_SETTINGS)
    os.replace(temp, path)


def write_bytes_atomic(data, path, dataRoot):
    path = Path(path)
    assert_outside_data_root(path, dataRoot)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = _temp_path(path)
    with open(temp, "wb") as handle:
        handle.write(data)
    os.replace(temp, path)


def write_text_atomic(text, path, dataRoot):
    """Write UTF-8 text with LF line endings."""
    write_bytes_atomic(text.replace("\r\n", "\n").encode("utf-8"), path, dataRoot)


def write_json_atomic(content, path, dataRoot):
    write_text_atomic(json.dumps(content, indent=2, sort_keys=True) + "\n", path, dataRoot)


def sha256_file(path, chunkBytes=1 << 20):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunkBytes)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


class _HashSink:
    """A write-only file object that hashes what it is given."""

    closed = False

    def __init__(self):
        self.digest = hashlib.sha256()

    def write(self, data):
        self.digest.update(data)
        return len(data)

    def flush(self):
        pass

    def close(self):
        self.closed = True


def content_hash(table, keyColumns, presorted=False):
    """Hash of a table's rows, sorted by key: independent of row order and of file bytes.

    The rows are sorted by the key columns and rendered as CSV text in column order
    (every non-null value quoted, nulls unquoted, so a null and an empty string differ),
    and that text is hashed with SHA-256.
    """
    if table.num_rows and keyColumns and not presorted:        # presorted: the caller has just sorted by these keys
        table = table.sort_by([(name, "ascending") for name in keyColumns])
    for index, field in enumerate(table.schema):
        if pa.types.is_binary(field.type) or pa.types.is_large_binary(field.type):
            # Bytes are not text, so each value is represented by its own SHA-256.
            digests = [None if value is None else hashlib.sha256(value).hexdigest()
                       for value in table.column(index).to_pylist()]
            table = table.set_column(index, field.name, pa.array(digests, type=pa.string()))
    sink = _HashSink()
    # A fixed batch size: the text, and so the hash, never depends on how the table is chunked.
    options = pacsv.WriteOptions(include_header=True, quoting_style="all_valid", batch_size=65536)
    with pa.PythonFile(sink, mode="w") as handle:
        pacsv.write_csv(table, handle, options)
    return sink.digest.hexdigest()


def combine_part_hashes(partHashes):
    """Table-level content hash from {partKey: (contentHash, rows)}."""
    digest = hashlib.sha256()
    for key in sorted(partHashes):
        partHash, rows = partHashes[key]
        digest.update(f"{key} {partHash} {rows}\n".encode("ascii"))
    return digest.hexdigest()


def table_dir(dataDir, layerDir, tableName, schemaVersion):
    return Path(dataDir) / layerDir / tableName / f"v{schemaVersion}"


def part_key(dataSet, partNo):
    return f"dataSet={dataSet}/part-{partNo:05d}"


def part_path(dataDir, layerDir, tableName, schemaVersion, dataSet, partNo):
    return table_dir(dataDir, layerDir, tableName, schemaVersion) / (part_key(dataSet, partNo) + ".parquet")


def read_part(path):
    return pq.read_table(path)


OUTER_LEVELS = ("textSource", "fingerprint")     # folder levels a table may have above dataSet


def part_files(path):
    """Every part file under one table version, whatever folder levels sit above dataSet."""
    return sorted(p for p in Path(path).rglob("part-*.parquet") if p.parent.name.startswith("dataSet="))


def read_table_dir(path, columns=None):
    """Read every part of one table version; the partition columns come back as columns."""
    found = part_files(path)
    files = [str(p) for p in found]
    if not files:
        raise FileNotFoundError(f"no parts found under {path}")
    fields = [("dataSet", pa.string())]
    base = Path(path)
    for level in OUTER_LEVELS:
        if any(part.startswith(level + "=") for p in found for part in p.relative_to(base).parts):
            fields.insert(0, (level, pa.string()))
    partitioning = pads.partitioning(pa.schema(fields), flavor="hive")
    dataset = pads.dataset(files, format="parquet", partitioning=partitioning,
                           partition_base_dir=str(path))
    inFolder = Path(path).name.partition("textSource=")[2]      # path is one text source's own folder
    if inFolder and columns is not None:
        columns = [name for name in columns if name != "textSource"]
    table = dataset.to_table(columns=columns)
    if inFolder:
        table = table.append_column("textSource", pa.array([inFolder] * table.num_rows, type=pa.string()))
    return table


def find_temp_files(root):
    """Leftover temporary files from a stopped run (safe to delete; never read)."""
    root = Path(root)
    if not root.exists():
        return []
    return sorted(p for p in root.rglob("*") if p.is_file() and TEMP_MARK in p.name)
