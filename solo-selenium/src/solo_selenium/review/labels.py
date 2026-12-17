"""Label storage: append-only logs under data/labels (never committed).

One line of JSON per decision. Nothing is ever rewritten: a relabel is a new line, and the
latest line for an item is the label in force. Reports that a page should be protected go to
their own log, which the tool reads before showing anything.
"""
import json
import os

from .. import io as ssio

REPORTS_FILE = "protected-reports.jsonl"


def labels_dir(config):
    return config.dataDir / "labels"


def sample_path(config, sampleId):
    return labels_dir(config) / "samples" / f"{sampleId}.json"


def log_path(config, kind, sampleId):
    return labels_dir(config) / kind / f"{sampleId}.jsonl"


def reports_path(config):
    return labels_dir(config) / REPORTS_FILE


def append_line(path, record, dataRoot):
    """Add one record to a log and make sure it is on disk before returning."""
    ssio.assert_outside_data_root(path, dataRoot)
    path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(record, sort_keys=True, ensure_ascii=True)
    with open(path, "a", encoding="ascii", newline="\n") as handle:
        handle.write(line + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def read_lines(path):
    if not path.is_file():
        return []
    with open(path, encoding="ascii") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def latest_by_item(records):
    """{itemNo: record}: the last line written for each item."""
    latest = {}
    for record in records:
        latest[record["itemNo"]] = record
    return latest


def reported_pages(config):
    """Pages a reviewer reported as "should be protected": {(dataSet, fileId, pageNo)}."""
    return {(r["dataSet"], int(r["fileId"]), int(r["pageNo"])) for r in read_lines(reports_path(config))}
