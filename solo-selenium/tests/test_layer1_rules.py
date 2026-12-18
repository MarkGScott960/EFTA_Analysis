"""The rules around layer 1: committed code, one writer per table, fingerprints, the
text-source register, table tiers, the pilot, the command line, and the golden hashes
that must be the same on every operating system."""
import json
import os
import subprocess
import sys

import pymupdf
import pytest

from conftest import write_project
from make_fixtures import build_manifest, file_name
from make_golden import HASH_FILE, golden_hashes, make_golden
from make_layer1_fixtures import READABLE_FILES, READABLE_PAGES, make_layer1_fixtures
from solo_selenium import io as ssio
from solo_selenium import protected as gate
from solo_selenium import runner
from solo_selenium.__main__ import main
from solo_selenium.config import load_config
from solo_selenium.runner import RunnerError, StageStop, run_stage, table_base
from solo_selenium.schemas import (SchemaError, effective_tier, load_schema, partition_columns, stored_columns,
                                   validate_schema)
from solo_selenium.stages import STAGES
from solo_selenium.stages.layer0_files import Layer0Files
from solo_selenium.stages.layer1_derive import Layer1Derive
from solo_selenium.stages.layer1_pilot import Layer1DerivePilot, Layer1ReadPilot, ProtectedPagesPilot
from solo_selenium.stages.layer1_read import Layer1Read
from solo_selenium.stages.layer1_summary import render_summary
from solo_selenium.stages.protected_pages import ProtectedPages

QUIET = lambda *args: None
LAYER1 = (Layer0Files, Layer1Read, Layer1Derive, ProtectedPages)


def project_for(folder, rawDir, manifestPath, **overrides):
    return write_project(folder, rawDir, manifestPath, numberingArtifacts=[], layer0Expected=None, **overrides)


@pytest.fixture(scope="module")
def release1(tmp_path_factory):
    return make_layer1_fixtures(tmp_path_factory.mktemp("release1"))


@pytest.fixture
def built(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1)
    return config, {stage.name: run_stage(stage(), config, out=QUIET) for stage in LAYER1}


# ------------------------------------------------------------------ committed code and provisional runs

def test_layer_stages_run_only_from_committed_code(tmp_path, release1):
    provisional = project_for(tmp_path / "p", *release1)
    real = load_config(provisional.projectDir)                # the same project, not provisional; the folder has no commit
    for stage in LAYER1:
        assert stage.requiresCleanTree
    with pytest.raises(RunnerError, match="committed code"):
        run_stage(Layer0Files(), real, out=QUIET)
    assert not (real.dataDir / "layer0").exists()             # nothing was written
    assert main(["--projectDir", str(real.projectDir), "run", "layer0"]) == 2
    # Pilots are rehearsals, never layer tables, so they do not ask for a commit.
    assert not any(stage.requiresCleanTree for stage in (Layer1ReadPilot, Layer1DerivePilot, ProtectedPagesPilot))
    assert run_stage(Layer0Files(), real, check=True, out=QUIET)["exitCode"] == 1    # a check writes no table, so it may run


def test_provisional_outputs_are_kept_apart(built):
    config, records = built
    assert config.provisional and config.dataDir.name == "provisional"
    assert config.reportsDir == config.dataDir / "reports" and (config.reportsDir / "layer0-summary.md").is_file()
    assert not (config.projectDir / "reports").exists() and not (config.projectDir / "provenance").exists()
    for record in records.values():
        assert record["provisional"] is True and record["requiresCleanTree"] is True
        kept = json.loads((config.provenanceDir / f"{record['runId']}.json").read_text(encoding="utf-8"))
        assert kept["fingerprint"] == record["fingerprint"] and kept["outputs"] == record["outputs"]
    assert records["layer1Read"]["logicVersion"] == Layer1Read.logicVersion == 2 and "pymupdf" in records["layer1Read"]["libraries"]
    assert records["layer1Derive"]["libraries"] == {"duckdb": records["layer1Derive"]["libraryVersions"]["duckdb"]}


# ------------------------------------------------------------------ one writer, and fingerprints

class Intruder(Layer1Derive):
    name = "intruder"


class NewerLogic(Layer1Read):
    logicVersion = Layer1Read.logicVersion + 1


def test_a_table_path_has_one_writer(built):
    config, _ = built
    with pytest.raises(RunnerError, match="was written by layer1Derive, not by stage intruder"):
        run_stage(Intruder(), config, out=QUIET)


def test_other_logic_or_another_reader_version_cannot_resume(built, monkeypatch):
    config, _ = built
    assert run_stage(Layer1Read(), config, out=QUIET)["parts"] == {}              # same everything: nothing to do
    with pytest.raises(RunnerError, match="append-only"):
        run_stage(NewerLogic(), config, out=QUIET)
    versions = runner.library_versions()
    monkeypatch.setattr(runner, "library_versions", lambda: dict(versions, pymupdf="9.9.9"))
    with pytest.raises(RunnerError, match="append-only"):
        run_stage(Layer1Read(), config, out=QUIET)


def test_text_source_register(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1)
    run_stage(Layer0Files(), config, out=QUIET)
    register = config.referenceDir / "text-sources.csv"
    original = register.read_text(encoding="utf-8")
    installed = original.splitlines()[1].split(",")[2]
    assert installed == pymupdf.__version__                                # the committed register names the pinned reader

    class Unregistered(Layer1Read):
        textSource = "mystery"
    with pytest.raises(StageStop, match="'mystery' is not in"):
        run_stage(Unregistered(), config, out=QUIET)
    register.write_text(original.replace(f",{installed},", ",0.0.1,"), encoding="utf-8")
    with pytest.raises(StageStop, match="engineVersion is 0.0.1"):
        run_stage(Layer1Read(), config, out=QUIET)
    register.write_text(original.replace("textpageFlags=195", "textpageFlags=1"), encoding="utf-8")
    with pytest.raises(StageStop, match="settings are"):
        run_stage(Layer1Read(), config, out=QUIET)
    assert not (config.dataDir / "layer1").exists()                        # nothing was written
    register.write_text(original, encoding="utf-8")
    first = run_stage(Layer1Read(), config, out=QUIET)
    assert first["inputHashes"]["textSources"] == ssio.sha256_file(register)
    register.write_text(original.replace("read without OCR", "read with no OCR"), encoding="utf-8")
    with pytest.raises(RunnerError, match="append-only"):                  # the register is an input
        run_stage(Layer1Read(), config, out=QUIET)


def test_tables_with_a_text_source_folder_and_table_tiers(built):
    config, _ = built
    words = load_schema("words", config.schemasDir)
    assert partition_columns(words) == ["textSource", "dataSet"]
    assert "textSource" not in [c["name"] for c in stored_columns(words)]
    base = table_base(config, Layer1Read(), "words", words)
    assert base.name == "textSource=dojLayer" and base.parent.name == "v1" and any(base.glob("dataSet=*/part-*.parquet"))
    assert (base / "_owner.json").is_file()
    whole = ssio.read_table_dir(base.parent)                               # read from the version folder
    assert set(whole.column("textSource").to_pylist()) == {"dojLayer"} and whole.num_rows == 156
    # The whole table stays in the working tier, whatever a column's own tier says.
    assert effective_tier(words, "pageNo") == 1 and effective_tier(words, "text") == 1
    assert effective_tier(load_schema("files", config.schemasDir), "fileId") == 3
    for name in ("fileMetadata", "pages", "pageText", "words", "images", "drawings", "annotations", "stamps",
                 "pageTextMeasures", "pageObjectMeasures", "protectedPages", "readErrors"):
        assert load_schema(name, config.schemasDir)["tableTier"] == 1
    bad = dict(words, partitionBy=["dataSet", "textSource"])
    with pytest.raises(SchemaError, match="partitionBy"):
        validate_schema(bad)
    with pytest.raises(SchemaError, match="tableTier"):
        validate_schema(dict(words, tableTier=4))


# ------------------------------------------------------------------ the pilot and the command line

def test_pilot_runs_the_real_stages_on_the_sample(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1)
    run_stage(Layer0Files(), config, out=QUIET)
    records = {stage.name: run_stage(stage(), config, out=QUIET)
               for stage in (Layer1ReadPilot, Layer1DerivePilot, ProtectedPagesPilot)}
    assert records["layer1ReadPilot"]["unitCount"] == READABLE_FILES              # small sets are sampled whole
    assert not (config.dataDir / "layer1").exists()
    base = config.dataDir / "scoping" / "layer1-pilot"
    assert (base / "words" / "v1" / "textSource=dojLayer").is_dir() and (base / "protectedPages" / "v0").is_dir()
    text = render_summary(config, "pilot")
    text.encode("ascii")
    assert "# Layer 1 pilot" in text and "### Projection for the whole release" in text and "`words.fontSize` on disk" in text
    assert "Not compared in a pilot." in text and "FINDING" not in text
    page = [{"dataSet": "Data_Set_01", "fileId": 101, "pageNo": 1}, {"dataSet": "Data_Set_01", "fileId": 102, "pageNo": 1}]
    assert gate.exclude_protected(config, page, "pilot") == page[:1]
    with pytest.raises(gate.ProtectedListError):                                   # the layer tables do not exist
        gate.exclude_protected(config, page)


def test_pilot_caps_long_files(tmp_path):
    rawDir = tmp_path / "raw" / "Data_Set_09"
    rawDir.mkdir(parents=True)
    doc = pymupdf.open()
    for index in range(7):
        doc.new_page().insert_text((72, 100), f"Page {index + 1}", fontsize=11)
    doc.save(rawDir / file_name(500), no_new_id=True)
    doc.close()
    build_manifest(tmp_path / "raw", tmp_path / "manifest.csv")
    pilot = {"perSet": 2000, "longPerSet": 200, "runs": 150, "runLength": 10, "longFilePages": 20,
             "maxPagesPerFile": 3, "expectedSampleSize": 1}
    config = project_for(tmp_path / "p", tmp_path / "raw", tmp_path / "manifest.csv", wordPilot=pilot)
    run_stage(Layer0Files(), config, out=QUIET)
    record = run_stage(Layer1ReadPilot(), config, out=QUIET)
    assert record["outputs"]["pages"]["rows"] == 3 and record["metricsBySet"]["Data_Set_09"]["pages"] == 3


def test_layer1_through_the_command_line(tmp_path, release1, capsys):
    config = project_for(tmp_path / "p", *release1)
    command = lambda *args: main(["--provisional", "--projectDir", str(config.projectDir), *args])
    for name in ("layer1-read", "layer1-derive", "protected-pages", "layer1-read-pilot"):
        assert name in STAGES
    assert command("run", "layer1-read") == 2                              # layer 0 is not built yet
    assert "Layer 0 is not built" in capsys.readouterr().out
    for stage in ("layer0", "layer1-read", "layer1-derive", "protected-pages"):
        assert command("run", stage) == 0
    for stage in ("layer1-read", "layer1-derive", "protected-pages"):
        assert command("run", stage, "--check") == 0
    assert command("layer1-summary") == 0
    assert (config.reportsDir / "layer1-summary.md").is_file()
    capsys.readouterr()
    assert command("layer1-counts") == 0
    counts = capsys.readouterr().out.split()
    assert counts[0] == str(READABLE_PAGES) and counts[2] == "156"
    assert command("layer1-summary", "--pilot") == 2                       # no pilot run in this project


# ------------------------------------------------------------------ the same numbers on every system

def test_golden_hashes(tmp_path):
    """PDFs written byte by byte by plain Python must give the recorded table hashes on every system."""
    _, _, digests = make_golden(tmp_path / "bytes")
    recorded = json.loads(HASH_FILE.read_text(encoding="utf-8"))
    assert digests == recorded["files"], "the golden PDFs themselves differ: the fixture writer changed"
    found = golden_hashes(tmp_path / "work")["tables"]
    different = sorted(name for name in recorded["tables"] if found.get(name) != recorded["tables"][name])
    assert not different and set(found) == set(recorded["tables"]), (
        f"tables that differ from tests/fixtures/golden-hashes.json: {different}. If nothing in the stages, "
        "schemas, or pinned libraries changed, this system reads PDFs differently from the one that "
        "recorded the hashes: report it before any real run.")


def test_one_long_file_does_not_exhaust_memory(tmp_path):
    """12,000 pages of about 150 words each, read in parts of 5,000 pages by a fresh process."""
    rawDir = tmp_path / "raw" / "Data_Set_09"
    rawDir.mkdir(parents=True)
    doc = pymupdf.open()
    page = doc.new_page()
    for line in range(15):
        page.insert_text((40, 60 + 14 * line), " ".join(f"word{line}x{n}" for n in range(10)), fontsize=9)
    for _ in range(11999):
        doc.fullcopy_page(0)
    doc.save(rawDir / file_name(700), no_new_id=True)
    doc.close()
    build_manifest(tmp_path / "raw", tmp_path / "manifest.csv")
    config = project_for(tmp_path / "p", tmp_path / "raw", tmp_path / "manifest.csv",
                         layer1={"pagesPerPart": 5000, "storeWordFontSize": True, "storeChars": True, "storePdfObjects": True})
    for stage in ("layer0", "layer1-read"):
        done = subprocess.run([sys.executable, "-m", "solo_selenium", "--provisional", "--projectDir",
                               str(config.projectDir), "run", stage], capture_output=True, text=True, env=dict(os.environ))
        assert done.returncode == 0, done.stdout + done.stderr
    record = runner.latest_complete_record(config, "layer1Read")
    assert record["outputs"]["pages"] == dict(record["outputs"]["pages"], rows=12000, partCount=3)
    assert record["outputs"]["words"]["rows"] == 12000 * 150 and record["outputs"]["fileMetadata"]["rows"] == 1
    peak = record["metricsBySet"]["Data_Set_09"].get("peakMemoryMbMax")
    print(f"peak memory of the reading process: {peak} MB")
    if peak is not None:                # not every system reports it
        assert peak < 1500, f"one worker peaked at {peak} MB"
