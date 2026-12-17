"""Stage runner.

A stage declares its output tables and knows how to plan its work as parts and how
to process one part. The runner provides the rest: output paths, atomic writes,
resume, append-only versions, schema checks, content hashes, the run record, the
errors table, parallelism by part, and progress lines.

Output path: data/<layerDir>/<table>/v<schemaVersion>/dataSet=<set>/part-<n>.parquet
Tables with more than one text source add a level above the data set:
             data/<layerDir>/<table>/v<schemaVersion>/textSource=<source>/dataSet=<set>/part-<n>.parquet

Rules the runner enforces:
  - Append-only: a table version is never rewritten by a run with other inputs, settings,
    logic version, or reader version.
  - One writer: a table path belongs to the stage that first wrote it.
  - Committed code: a stage that sets requiresCleanTree runs only when the code, schemas,
    config, and lock files match the current commit. The one way around it is a
    provisional config, whose outputs all go under data/provisional.
"""
import dataclasses
import datetime
import hashlib
import importlib
import importlib.metadata
import json
import multiprocessing
import platform
import subprocess
import time
import uuid
from pathlib import Path

from . import io as ssio
from .config import require_data_root
from .ids import file_id_from_name
from .schemas import check_table, extra_partitions, key_columns, load_schema, table_from_columns

ERRORS_SCHEMA = "errors"
ERROR_TEXT_LIMIT = 500
PROGRESS_EVERY = 1000
LIBRARIES = ("pymupdf", "pyarrow", "duckdb", "pyyaml")
OWNER_FILE = "_owner.json"
FINGERPRINT_SHOWN = 12
# What "committed code" means: these paths, relative to the project folder, match the commit.
CODE_PATHS = ("src", "schemas", "reference", "config.yaml", "pyproject.toml", "uv.lock")


class RunnerError(Exception):
    """The run cannot proceed without breaking a rule (for example append-only)."""


class StageStop(Exception):
    """A stage asks to stop before any work, with a message for the person running it."""

    def __init__(self, message, exitCode=2):
        super().__init__(message)
        self.exitCode = exitCode


@dataclasses.dataclass(frozen=True)
class Part:
    dataSet: str
    partNo: int
    unitCount: int          # files (or other units) this part covers, for progress and error rate
    payload: object = None

    @property
    def key(self):
        return ssio.part_key(self.dataSet, self.partNo)


@dataclasses.dataclass
class PartResult:
    tables: dict                                   # {tableName: {columnName: list}} or pyarrow tables
    errors: list = dataclasses.field(default_factory=list)    # [{fileName, errorType, errorText}]
    metrics: dict = dataclasses.field(default_factory=dict)   # {name: number}, summed per data set


class Stage:
    name = None            # camelCase; also names the errors table (<name>Errors)
    layerDir = None        # folder under data/, for example "layer0"
    tables = ()            # schema names of the output tables
    parallel = False       # True: parts may run in worker processes
    needsDataRoot = False  # True: the stage opens PDFs
    configKeys = ()        # config.yaml keys that define the output; a change to any other key
                           # does not stop a later run or a resume
    logicVersion = None    # whole number, raised whenever the stage's logic changes; part of the
                           # fingerprint, so parts made by different logic are never mixed
    fingerprintLibraries = ()   # libraries whose version defines the output (for example pymupdf)
    requiresCleanTree = False   # True: refuses to run unless the code is committed (layer stages)
    errorsSchema = ERRORS_SCHEMA    # schema file of this stage's errors table
    textSource = None      # value of the textSource folder level, for tables partitioned by it
    unitLabel = "files"    # what Part.unitCount counts, for progress lines

    def before_run(self, config):
        """Checks before any work. May raise StageStop."""

    def input_hashes(self, config):
        """Return {name: hash} for the inputs that define the output."""
        return {}

    def plan(self, config):
        """Return the full list of Part objects, the same on every run."""
        raise NotImplementedError

    def process(self, config, part):
        """Return a PartResult for one part. Must not write anything itself."""
        raise NotImplementedError

    def after_run(self, config, record):
        """Called once after a complete run, for reports."""

    def errors_columns(self, errors):
        """Turn the error dicts of one part into the columns of the errors table."""
        return _errors_columns(errors)

    def max_error_rate(self, config):
        return config.maxErrorRate

    @property
    def errorsTable(self):
        return f"{self.name}Errors"

    @classmethod
    def reference(cls):
        return f"{cls.__module__}:{cls.__qualname__}"


def stage_from_reference(reference):
    moduleName, className = reference.split(":")
    return getattr(importlib.import_module(moduleName), className)()


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def git_state(projectDir):
    """Commit hash and whether the code is committed. Read-only: no locks, no index refresh.

    "Clean" covers CODE_PATHS inside this folder only: the code, schemas, reference tables,
    config, and lock files. Reports, documents, and the rest of the repository do not count,
    because a run itself rewrites reports.
    """
    def run(*args):
        try:
            done = subprocess.run(["git", "--no-optional-locks", *args], cwd=str(projectDir),
                                  capture_output=True, text=True, timeout=30)
        except (OSError, subprocess.SubprocessError):
            return None
        return done.stdout.strip() if done.returncode == 0 else None
    commit = run("rev-parse", "HEAD")
    status = run("status", "--porcelain", "--", *CODE_PATHS)
    return {"gitCommit": commit, "gitTreeClean": None if status is None else status == "",
            "gitPathsChecked": list(CODE_PATHS)}


def library_versions():
    versions = {"python": platform.python_version()}
    for name in LIBRARIES:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return versions


def _schemas_for(stage, config):
    schemas = {name: load_schema(name, config.schemasDir) for name in stage.tables}
    schemas[stage.errorsTable] = load_schema(stage.errorsSchema, config.schemasDir)
    return schemas


def table_base(config, stage, tableName, schema):
    """Folder that holds the dataSet=... folders of one table version written by a stage."""
    base = ssio.table_dir(config.dataDir, stage.layerDir, tableName, schema["schemaVersion"])
    for name in extra_partitions(schema):
        value = getattr(stage, name, None)
        if not value:
            raise RunnerError(f"stage {stage.name}: table {tableName} is partitioned by {name}, "
                              f"but the stage sets no {name}")
        base = base / f"{name}={value}"
    return base


def errors_base(config, stage, fingerprint):
    """Folder of a stage's errors table for one fingerprint (one set of inputs, settings, and logic).

    The errors table has one schema for every stage, so its version does not change when a
    stage's own tables get a new version. Keeping each fingerprint's errors in its own folder
    means a later version never overwrites the errors of an earlier one.
    """
    schema = load_schema(stage.errorsSchema, config.schemasDir)
    return table_base(config, stage, stage.errorsTable, schema) / f"fingerprint={fingerprint[:FINGERPRINT_SHOWN]}"


def _bases_for(stage, config, schemas, fingerprint):
    bases = {tableName: table_base(config, stage, tableName, schema) for tableName, schema in schemas.items()}
    bases[stage.errorsTable] = errors_base(config, stage, fingerprint)
    return bases


def _claim_tables(stage, bases, hasRecords, write, dataRoot):
    """One writer per table path: refuse a path that another stage wrote."""
    for tableName, base in bases.items():
        marker = base / OWNER_FILE
        owner = None
        if marker.is_file():
            try:
                with open(marker, encoding="utf-8") as handle:
                    owner = json.load(handle).get("stage")
            except (OSError, ValueError):
                owner = "unreadable owner file"
        elif any(base.glob("dataSet=*/part-*.parquet")) and not hasRecords:
            owner = "an unknown stage (no owner file and no run record of this stage)"
        if owner is not None and owner != stage.name:
            raise RunnerError(f"Table path {base} was written by {owner}, not by stage {stage.name}. "
                              "A table path has one writer; nothing was written.")
        if write and not marker.is_file():
            ssio.write_json_atomic({"stage": stage.name, "table": tableName}, marker, dataRoot)


def _errors_columns(errors):
    rows = sorted({(e["fileName"], e["errorType"]): e for e in errors}.values(),
                  key=lambda e: (e["fileName"], e["errorType"]))
    return {
        "fileName": [e["fileName"] for e in rows],
        "fileId": [file_id_from_name(e["fileName"]) for e in rows],
        "errorType": [e["errorType"] for e in rows],
        "errorText": [" ".join(str(e["errorText"]).split())[:ERROR_TEXT_LIMIT] for e in rows],
    }


def execute_part(stage, config, part, schemas, bases, write=True):
    """Process one part, check every table against its schema, sort it, hash it, and write it."""
    result = stage.process(config, part)
    produced = dict(result.tables)
    if set(produced) != set(stage.tables):
        raise RunnerError(f"stage {stage.name}: part {part.key} returned tables {sorted(produced)}, "
                          f"expected {sorted(stage.tables)}")
    produced[stage.errorsTable] = stage.errors_columns(result.errors)
    result.tables = None                    # each table is released as soon as it is written
    summary = {}
    errorCount = 0
    for tableName in list(produced):
        content = produced.pop(tableName)
        schema = schemas[tableName]
        table = content if not isinstance(content, dict) else table_from_columns(schema, content)
        del content
        table = check_table(table, schema)          # also puts the rows in key order
        keys = key_columns(schema)
        if tableName == stage.errorsTable:
            errorCount = table.num_rows
        summary[tableName] = {"rows": table.num_rows,
                              "contentHash": ssio.content_hash(table, keys, presorted=True)}
        path = bases[tableName] / (part.key + ".parquet")
        if write:
            ssio.write_parquet_atomic(table, path, config.dataRoot)
        else:       # check mode: also hash what is on disk
            summary[tableName]["onDisk"] = (
                ssio.content_hash(ssio.read_part(path), key_columns(schema)) if path.is_file() else None)
    return {"key": part.key, "dataSet": part.dataSet, "tables": summary,
            "errorCount": errorCount,
            "unitCount": part.unitCount, "metrics": dict(result.metrics)}


_WORKER_CACHE = {}


def _worker(task):
    reference, config, part, write, fingerprint = task
    if (reference, fingerprint) not in _WORKER_CACHE:
        stage = stage_from_reference(reference)
        schemas = _schemas_for(stage, config)
        _WORKER_CACHE[(reference, fingerprint)] = (stage, schemas, _bases_for(stage, config, schemas, fingerprint))
    stage, schemas, bases = _WORKER_CACHE[(reference, fingerprint)]
    return execute_part(stage, config, part, schemas, bases, write)


def _load_records(config, stageName):
    records = []
    if config.runsDir.is_dir():
        for path in sorted(config.runsDir.glob("*.json")):
            try:
                with open(path, encoding="utf-8") as handle:
                    record = json.load(handle)
            except (OSError, ValueError):
                continue
            if record.get("stage") == stageName and record.get("mode") == "run":
                records.append(record)
    return records


def _part_files_exist(bases, key, tables):
    for tableName in tables:
        if tableName not in bases or not (bases[tableName] / (key + ".parquet")).is_file():
            return False
    return True


def _completed_parts(config, stage, schemaVersions, fingerprint, bases):
    """Parts finished by earlier runs with the same inputs, settings, and schema versions."""
    done = {}
    for record in _load_records(config, stage.name):
        parts = record.get("parts", {})
        if record.get("fingerprint") == fingerprint:
            for key, summary in parts.items():
                if _part_files_exist(bases, key, summary["tables"]):
                    done[key] = dict(summary, completedInRun=record["runId"])
            continue
        sameVersion = [t for t, v in record.get("schemaVersions", {}).items()
                       if schemaVersions.get(t) == v]
        for key, summary in parts.items():
            clash = [t for t in sameVersion if t in summary["tables"]
                     and _part_files_exist(bases, key, [t])]
            if clash:
                raise RunnerError(
                    f"Output for stage {stage.name} already exists (table {clash[0]}, version "
                    f"{schemaVersions[clash[0]]}) from run {record['runId']}, which used different "
                    "inputs, settings, logic version, reader version, or an earlier runner. "
                    "Tables are append-only: raise schemaVersion in the schema "
                    "file to write a new version beside the old one, or move the old output away "
                    "yourself.")
    return done


def _finish_totals(record, allParts, tableNames):
    outputs = {}
    for tableName in tableNames:
        hashes = {key: (summary["tables"][tableName]["contentHash"], summary["tables"][tableName]["rows"])
                  for key, summary in allParts.items()}
        outputs[tableName] = {"rows": sum(rows for _, rows in hashes.values()),
                              "partCount": len(hashes),
                              "contentHash": ssio.combine_part_hashes(hashes)}
    metricsBySet = {}
    for summary in allParts.values():
        target = metricsBySet.setdefault(summary["dataSet"], {})
        for name, value in summary.get("metrics", {}).items():
            # A metric whose name ends in Max keeps its largest value; every other metric is summed.
            target[name] = max(target.get(name, value), value) if name.endswith("Max") else target.get(name, 0) + value
    record["outputs"] = outputs
    record["metricsBySet"] = metricsBySet
    record["unitCount"] = sum(s["unitCount"] for s in allParts.values())
    record["errorCount"] = sum(s["errorCount"] for s in allParts.values())
    record["errorRate"] = (record["errorCount"] / record["unitCount"]) if record["unitCount"] else 0.0


def run_stage(stage, config, check=False, out=print):
    """Run a stage, or with check=True recompute it and compare with what is on disk.

    Returns the run record (a dict). record["exitCode"] is 0 on success, 1 when the
    error rate passes config.maxErrorRate or a check finds a difference.
    """
    if stage.needsDataRoot:
        require_data_root(config)
    ssio.assert_outside_data_root(config.dataDir, config.dataRoot)
    ssio.assert_outside_data_root(config.reportsDir, config.dataRoot)
    schemas = _schemas_for(stage, config)
    schemaVersions = {name: schema["schemaVersion"] for name, schema in schemas.items()}
    gitState = git_state(config.projectDir)
    if (stage.requiresCleanTree and not check and not config.provisional
            and not (gitState["gitCommit"] and gitState["gitTreeClean"])):
        raise RunnerError(
            f"Stage {stage.name} writes layer tables, so it runs only from committed code. "
            f"These paths must match the current commit: {', '.join(CODE_PATHS)}. "
            "Commit them and run again. For a trial that does not count, add --provisional: "
            "its outputs go under data/provisional. Nothing was written.")
    stage.before_run(config)
    inputHashes = stage.input_hashes(config)
    libraries = library_versions()
    identity = {"stage": stage.name, "schemaVersions": schemaVersions,
                "stageConfigHash": config.stage_config_hash(stage.configKeys),
                "inputHashes": inputHashes}
    if stage.logicVersion is not None:
        identity["logicVersion"] = stage.logicVersion
    if stage.fingerprintLibraries:
        identity["libraries"] = {name: libraries.get(name) for name in sorted(stage.fingerprintLibraries)}
    fingerprint = hashlib.sha256(json.dumps(identity, sort_keys=True).encode("utf-8")).hexdigest()
    bases = _bases_for(stage, config, schemas, fingerprint)

    parts = stage.plan(config)
    if len({part.key for part in parts}) != len(parts):
        raise RunnerError(f"stage {stage.name}: the plan lists the same part twice")
    _claim_tables(stage, bases, bool(_load_records(config, stage.name)), not check, config.dataRoot)
    done = _completed_parts(config, stage, schemaVersions, fingerprint, bases)
    done = {key: value for key, value in done.items() if key in {p.key for p in parts}}
    todo = parts if check else [part for part in parts if part.key not in done]

    record = dict(identity)
    record.update(
        configHash=config.configHash, stageConfigKeys=sorted(stage.configKeys),
        notes=dict(getattr(stage, "notes", {})),
        runId=f"{datetime.datetime.now(datetime.timezone.utc):%Y%m%dT%H%M%SZ}-{stage.name}-{uuid.uuid4().hex[:6]}",
        mode="check" if check else "run", status="running", startedAt=utc_now(), endedAt=None,
        fingerprint=fingerprint, workers=config.workers, libraryVersions=libraries,
        provisional=config.provisional, requiresCleanTree=stage.requiresCleanTree,
        parts={}, partsFromEarlierRuns=sorted(done), exitCode=None)
    record.update(gitState)
    recordPath = config.runsDir / f"{record['runId']}.json"

    def save():
        ssio.write_json_atomic(record, recordPath, config.dataRoot)

    def keep_copy():
        # Layer stages keep a copy of the finished record where it can be committed.
        if stage.requiresCleanTree:
            ssio.write_json_atomic(record, config.provenanceDir / f"{record['runId']}.json", config.dataRoot)

    if not check:
        for base in bases.values():
            for leftover in ssio.find_temp_files(base):
                leftover.unlink()
    save()
    totalUnits = sum(part.unitCount for part in todo)
    label = stage.unitLabel
    out(f"[{stage.name}] {'check' if check else 'run'} {record['runId']}: {len(todo)} of {len(parts)} "
        f"parts to do ({totalUnits:,} {label}), {len(done) if not check else 0} already complete"
        + ("  [PROVISIONAL: outputs under data/provisional]" if config.provisional else ""))

    started = time.time()
    unitsDone = 0
    nextMark = PROGRESS_EVERY
    mismatches = []
    pool = None
    try:
        useWorkers = stage.parallel and config.workers > 1 and len(todo) > 1
        if useWorkers:
            pool = multiprocessing.get_context("spawn").Pool(processes=min(config.workers, len(todo)))
            tasks = [(stage.reference(), config, part, not check, fingerprint) for part in todo]
            results = pool.imap_unordered(_worker, tasks)
        else:
            results = (execute_part(stage, config, part, schemas, bases, not check) for part in todo)
        for summary in results:
            key = summary["key"]
            if check:
                recorded = done.get(key)
                for tableName, values in summary["tables"].items():
                    onDisk = values.pop("onDisk")
                    if recorded is None or onDisk is None:
                        mismatches.append(f"{key}: table {tableName} is not written yet")
                    elif recorded["tables"][tableName] != values:
                        mismatches.append(f"{key}: table {tableName}: recomputing gives a different "
                                          "content hash than the run record")
                    elif onDisk != values["contentHash"]:
                        mismatches.append(f"{key}: table {tableName}: the part on disk does not match "
                                          "the recomputed content hash")
            else:
                record["parts"][key] = summary
                save()
            unitsDone += summary["unitCount"]
            if unitsDone >= nextMark or unitsDone == totalUnits:
                elapsed = max(time.time() - started, 1e-9)
                rate = unitsDone / elapsed
                left = (totalUnits - unitsDone) / rate / 60 if rate else 0
                out(f"[{stage.name}] {unitsDone:,} / {totalUnits:,} {label}  {rate:,.1f} {label}/s  "
                    f"about {left:.1f} min left")
                nextMark = (unitsDone // PROGRESS_EVERY + 1) * PROGRESS_EVERY
        if pool is not None:
            pool.close()
            pool.join()
    except BaseException as exc:
        if pool is not None:
            pool.terminate()
            pool.join()
        record["status"] = ("interrupted" if isinstance(exc, KeyboardInterrupt)
                            else "stopped" if isinstance(exc, StageStop) else "failed")
        if isinstance(exc, StageStop):
            record["stopReason"] = str(exc)
        record["endedAt"] = utc_now()
        save()
        raise

    record["endedAt"] = utc_now()
    if check:
        record["status"] = "complete"
        record["checkMismatches"] = mismatches
        record["exitCode"] = 1 if mismatches else 0
        save()
        keep_copy()
        if mismatches:
            out(f"[{stage.name}] CHECK FAILED: {len(mismatches)} difference(s)")
            for line in mismatches[:20]:
                out("  " + line)
        else:
            out(f"[{stage.name}] CHECK PASSED: recomputing {len(parts)} parts gave the content hashes "
                "in the run record and on disk")
        return record

    allParts = dict(done)
    allParts.update(record["parts"])
    _finish_totals(record, allParts, list(schemas))
    record["status"] = "complete"
    limit = stage.max_error_rate(config)
    record["maxErrorRate"] = limit
    record["exitCode"] = 1 if record["errorRate"] > limit else 0
    save()
    keep_copy()
    for tableName, values in record["outputs"].items():
        location = bases[tableName]
        out(f"[{stage.name}] {tableName}: {values['rows']:,} rows in {values['partCount']} parts, "
            f"content hash {values['contentHash'][:16]}  ->  {location}")
    out(f"[{stage.name}] error rows: {record['errorCount']:,} for {record['unitCount']:,} {label} "
        f"({100 * record['errorRate']:.3f}%); run record: {recordPath}")
    if record["exitCode"]:
        out(f"[{stage.name}] ERROR RATE ABOVE THE LIMIT of {100 * limit:.2f}%")
    stage.after_run(config, record)
    return record


def latest_complete_record(config, stageName):
    """The newest complete run record of a stage, or None."""
    records = [r for r in _load_records(config, stageName) if r.get("status") == "complete"]
    return max(records, key=lambda r: r["runId"]) if records else None
