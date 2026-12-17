"""Runner behavior on a stage that reads PDFs: the word-extraction pilot on synthetic files."""
import os
import shutil
import subprocess
import sys

import pytest

from conftest import TESTS_DIR, snapshot, write_project
from helper_stages import WrongColumnPilot
from solo_selenium import io as ssio
from solo_selenium.config import ConfigError
from solo_selenium.runner import run_stage
from solo_selenium.schemas import SchemaError
from solo_selenium.stages.word_pilot import WordPilot, draw_sample, render_report

QUIET = lambda *args: None
WORDS_DIR = ("scoping/word-pilot", "pilotWords", 0)


def words(config):
    return ssio.read_table_dir(ssio.table_dir(config.dataDir, *WORDS_DIR)).to_pylist()


def hashes(record):
    return {name: (values["rows"], values["contentHash"]) for name, values in record["outputs"].items()}


@pytest.fixture(scope="module")
def reference(tmp_path_factory, release):
    """One uninterrupted run with one worker."""
    config = write_project(tmp_path_factory.mktemp("reference"), *release)
    return config, run_stage(WordPilot(), config, out=QUIET)


def test_sample_covers_every_readable_file(project):
    sample, populations = draw_sample(project.manifestPath, project.excludedSets, project.wordPilot, project.seed)
    assert len(sample) == 23 and {s[3] for s in sample} == {"all"}
    assert "Data_Set_00" not in populations
    assert ("Data_Set_02", "EFTA00000016.pdf") not in {(s[0], s[1]) for s in sample}


def test_words_are_extracted_with_positions(reference):
    config, record = reference
    rows = words(config)
    assert record["exitCode"] == 0 and record["errorCount"] == 0
    assert record["unitCount"] == 23 == sum(m["allFiles"] for m in record["metricsBySet"].values())
    page = [r for r in rows if r["dataSet"] == "Data_Set_02" and r["fileId"] == 11 and r["pageNo"] == 1]
    assert [r["text"] for r in sorted(page, key=lambda r: (r["blockNo"], r["lineNo"], r["wordNo"]))][:3] == \
        ["From:", "Alex", "Example"]
    assert "EFTA00000011" in {r["text"] for r in page}
    assert all(r["textSource"] == "dojLayer" and r["x0"] < r["x1"] and r["y0"] < r["y1"] for r in rows)
    assert {r["pageNo"] for r in rows if r["fileId"] == 11} == {1, 2, 3}
    assert not [r for r in rows if r["dataSet"] == "Data_Set_01" and r["fileId"] == 7]   # page with no text


def test_parallel_run_gives_the_same_content_hashes(tmp_path, release, reference):
    config = write_project(tmp_path / "parallel", *release, workers=2)
    assert hashes(run_stage(WordPilot(), config, out=QUIET)) == hashes(reference[1])


def test_killed_run_resumes_to_the_same_content_hashes(tmp_path, release, reference):
    config = write_project(tmp_path / "killed", *release)
    dieAt = "dataSet=Data_Set_02/part-00001"
    script = ("import sys; sys.path.insert(0, sys.argv[1]); "
              "from helper_stages import DyingWordPilot; "
              "from solo_selenium.config import load_config; "
              "from solo_selenium.runner import run_stage; "
              "run_stage(DyingWordPilot(), load_config(sys.argv[2], provisional=True))")
    killed = subprocess.run([sys.executable, "-c", script, str(TESTS_DIR), str(config.projectDir)],
                            env=dict(os.environ, SS_DIE_AT=dieAt), capture_output=True, text=True)
    assert killed.returncode == 9, killed.stderr
    base = ssio.table_dir(config.dataDir, *WORDS_DIR)
    assert (base / "dataSet=Data_Set_01" / "part-00000.parquet").is_file()      # finished before the kill
    assert not (base / (dieAt + ".parquet")).exists()
    assert len(ssio.find_temp_files(config.dataDir)) == 1                        # the half-written part
    finishedBefore = {name: digest for name, digest in snapshot(base).items() if name.endswith(".parquet")}

    resumed = run_stage(WordPilot(), config, out=QUIET)
    assert resumed["partsFromEarlierRuns"] and resumed["parts"]
    assert dieAt in resumed["parts"] and "dataSet=Data_Set_01/part-00000" in resumed["partsFromEarlierRuns"]
    assert hashes(resumed) == hashes(reference[1])
    assert ssio.find_temp_files(config.dataDir) == []
    after = snapshot(base)
    assert all(after[name] == digest for name, digest in finishedBefore.items())  # finished parts untouched
    assert sorted(words(config), key=str) == sorted(words(reference[0]), key=str)


def test_a_table_that_differs_from_its_schema_is_not_written(project):
    with pytest.raises(SchemaError, match="columns differ"):
        run_stage(WrongColumnPilot(), project, out=QUIET)
    assert not list(project.dataDir.rglob("*.parquet"))


def test_failed_file_goes_to_the_errors_table_and_the_run_continues(tmp_path, release):
    rawCopy = tmp_path / "raw"
    shutil.copytree(release[0], rawCopy)
    (rawCopy / "Data_Set_03" / "EFTA00000024.pdf").unlink()
    config = write_project(tmp_path / "p", rawCopy, release[1])
    record = run_stage(WordPilot(), config, out=QUIET)
    errors = ssio.read_table_dir(ssio.table_dir(config.dataDir, "scoping/word-pilot", "wordPilotErrors", 1)).to_pylist()
    assert [(e["dataSet"], e["fileName"], e["fileId"]) for e in errors] == [("Data_Set_03", "EFTA00000024.pdf", 24)]
    assert errors[0]["errorType"] and errors[0]["errorText"]
    assert record["errorCount"] == 1 and record["exitCode"] == 0                  # under the 50% test limit
    # standing test: every sampled file is either processed or in the errors table
    processed = sum(m["allFiles"] for m in record["metricsBySet"].values())
    assert processed + record["errorCount"] == record["unitCount"] == 23
    assert {r["fileId"] for r in words(config) if r["dataSet"] == "Data_Set_03"} == {26, 27}

    strict = write_project(tmp_path / "strict", rawCopy, release[1], maxErrorRate=0.0)
    assert run_stage(WordPilot(), strict, out=QUIET)["exitCode"] == 1


def test_stage_that_reads_pdfs_needs_the_raw_release(tmp_path, release):
    config = write_project(tmp_path / "p", tmp_path / "no-such-release", release[1])
    with pytest.raises(ConfigError, match="dataRoot does not exist"):
        run_stage(WordPilot(), config, out=QUIET)


def test_no_stage_writes_under_the_raw_release(tmp_path, release, reference):
    # The session-wide synthetic release has by now been read by every stage in the test run.
    rawCopy = tmp_path / "fresh"
    shutil.copytree(release[0], rawCopy)
    assert snapshot(release[0]) == snapshot(rawCopy)
    assert not ssio.find_temp_files(release[0])


def test_report_is_aggregate_only(reference):
    config, record = reference
    text = render_report(config)
    assert "| Total | 23 |" in text and "matches" in text and "DOES NOT MATCH" not in text
    for word in ("Alex", "Blake", "example.org", "Lunch"):
        assert word not in text
    text.encode("ascii")
