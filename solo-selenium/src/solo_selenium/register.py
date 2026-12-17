"""The text-source register: reference/text-sources.csv.

One row per value of textSource. A stage may write only a text source that is in the
register, and only with the engine version and settings the register records, so the
same textSource always means the same reader.
"""
import csv
import importlib.metadata

from . import io as ssio
from .runner import StageStop

REGISTER_NAME = "text-sources.csv"
REGISTER_COLUMNS = ("textSource", "engine", "engineVersion", "model", "settings", "renderDpi",
                    "license", "addedOn", "notes")


def register_path(config):
    return config.referenceDir / REGISTER_NAME


def load_text_sources(config):
    """Return {textSource: row dict}. Raises StageStop when the register is missing or malformed."""
    path = register_path(config)
    if not path.is_file():
        raise StageStop(f"Text-source register not found: {path}")
    with open(path, newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != REGISTER_COLUMNS:
            raise StageStop(f"{path}: the columns must be {', '.join(REGISTER_COLUMNS)}")
        rows = list(reader)
    sources = {row["textSource"]: row for row in rows}
    if len(sources) != len(rows) or "" in sources:
        raise StageStop(f"{path}: every row needs a textSource, and none may repeat")
    return sources


def register_hash(config):
    return ssio.sha256_file(register_path(config))


def require_text_source(config, textSource, engine, settings):
    """Stop unless the register lists textSource with this engine, its installed version, and these settings."""
    sources = load_text_sources(config)
    if textSource not in sources:
        raise StageStop(f"textSource '{textSource}' is not in {register_path(config)}; nothing was written.")
    row = sources[textSource]
    installed = importlib.metadata.version(engine)
    problems = []
    if row["engine"] != engine:
        problems.append(f"engine is '{row['engine']}', this stage reads with '{engine}'")
    if row["engineVersion"] != installed:
        problems.append(f"engineVersion is {row['engineVersion']}, the installed {engine} is {installed}")
    if row["settings"] != settings:
        problems.append(f"settings are '{row['settings']}', this stage uses '{settings}'")
    if problems:
        raise StageStop(
            f"The register row for '{textSource}' does not match this run: " + "; ".join(problems) + ".\n"
            "A text source means one reader, one version, one set of flags. Restore the pinned environment "
            "(uv sync --locked), or register the new reader as a new schema version. Nothing was written.")
    return row
