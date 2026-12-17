import shutil

import pytest

from conftest import snapshot, write_project
from solo_selenium import io as ssio
from solo_selenium.runner import RunnerError, StageStop, run_stage
from solo_selenium.stages.layer0_files import Layer0Error, Layer0Files
from solo_selenium.stages.layer0_summary import layer0_counts

QUIET = lambda *args: None


def run_layer0(config, **kwargs):
    return run_stage(Layer0Files(), config, out=QUIET, **kwargs)


def table(config, name):
    rows = ssio.read_table_dir(ssio.table_dir(config.dataDir, "layer0", name, 1)).to_pylist()
    return rows


@pytest.fixture
def built(project):
    record = run_layer0(project)
    files = {(r["dataSet"], r["fileId"]): r for r in table(project, "files")}
    return project, record, files, table(project, "gaps")


def test_every_manifest_row_is_kept_and_reconciled(built):
    project, record, files, _ = built
    assert record["exitCode"] == 0 and record["errorCount"] == 0
    assert len(files) == 27 == record["outputs"]["files"]["rows"]
    reasons = {}
    for row in files.values():
        reasons[row["excludeReason"]] = reasons.get(row["excludeReason"], 0) + 1
        assert row["included"] == (row["excludeReason"] is None)
    assert reasons == {None: 21, "testCopy": 2, "notPdf": 1, "zeroPages": 1,
                       "crossSetDuplicate": 1, "misfiledConflict": 1}
    included = [row["fileId"] for row in files.values() if row["included"]]
    assert len(included) == len(set(included))


def test_exclusion_and_duplicate_rules(built):
    _, _, files, _ = built
    assert files[("Data_Set_00", 1)]["excludeReason"] == "testCopy"
    html = files[("Data_Set_02", 16)]
    assert (html["excludeReason"], html["isPdf"], html["pageCount"], html["eftaEnd"]) == ("notPdf", False, None, None)
    empty = files[("Data_Set_02", 18)]
    assert (empty["excludeReason"], empty["isPdf"], empty["pageCount"], empty["eftaEnd"]) == ("zeroPages", True, 0, None)
    kept, copy = files[("Data_Set_03", 26)], files[("Data_Set_04", 26)]
    assert kept["included"] and kept["duplicateOf"] is None
    assert (copy["excludeReason"], copy["duplicateOf"]) == ("crossSetDuplicate", "Data_Set_03")
    assert kept["sha256"] == copy["sha256"]
    home, misfiled = files[("Data_Set_02", 17)], files[("Data_Set_04", 17)]
    assert home["included"] and misfiled["excludeReason"] == "misfiledConflict"
    assert home["sha256"] != misfiled["sha256"] and misfiled["duplicateOf"] is None


def test_columns_derived_from_neighbors(built):
    _, _, files, _ = built
    first = files[("Data_Set_02", 11)]
    assert (first["eftaStart"], first["eftaEnd"], first["pageCount"]) == (11, 13, 3)
    assert (first["prevFileId"], first["nextFileId"], first["gapBefore"], first["overlapsNext"]) == (None, 12, None, True)
    # neighbors skip excluded files
    assert (files[("Data_Set_02", 17)]["prevFileId"], files[("Data_Set_02", 17)]["nextFileId"]) == (14, 19)
    assert (files[("Data_Set_02", 16)]["prevFileId"], files[("Data_Set_02", 16)]["nextFileId"]) == (14, 17)
    # after a file of unknown or zero page count the distance cannot be judged
    assert files[("Data_Set_02", 17)]["gapBefore"] is None
    assert files[("Data_Set_02", 19)]["gapBefore"] is None
    assert files[("Data_Set_02", 16)]["overlapsNext"] is None
    assert files[("Data_Set_01", 7)]["gapBefore"] == 2
    assert files[("Data_Set_04", 50)]["gapBefore"] == 18
    assert files[("Data_Set_02", 23)]["overlapsNext"] is False
    assert files[("Data_Set_00", 4)]["gapBefore"] is None
    assert all(row["publicStatus"] is None and row["publicStatusCheckedOn"] is None for row in files.values())


def test_gap_kinds(built):
    _, _, _, gaps = built
    found = {(g["dataSet"], g["afterFileId"], g["kind"]): (g["eftaFrom"], g["eftaTo"], g["pagesMissing"])
             for g in gaps}
    assert found == {
        ("Data_Set_01", 4, "gap"): (5, 6, 2),
        ("Data_Set_01", 8, "betweenSets"): (9, 10, 2),
        ("Data_Set_02", 11, "consecutiveNumberOverlap"): (12, 13, 0),
        ("Data_Set_02", 20, "overlap"): (22, 22, 0),
        ("Data_Set_03", 27, "betweenSets"): (28, 29, 2),
        ("Data_Set_04", 17, "numberingArtifact"): (18, 25, 8),
        ("Data_Set_04", 26, "numberingArtifact"): (27, 29, 3),
        ("Data_Set_04", 31, "numberingArtifact"): (32, 49, 18),
    }
    reasons = {(g["dataSet"], g["afterFileId"]): g["kindReason"] for g in gaps}
    assert reasons[("Data_Set_04", 31)] == "late-numbered files"
    assert "misfiledConflict" in reasons[("Data_Set_04", 17)] and "crossSetDuplicate" in reasons[("Data_Set_04", 17)]
    assert "EFTA00000026" in reasons[("Data_Set_04", 26)]
    assert all(reason is None for key, reason in reasons.items() if key[0] != "Data_Set_04")


def test_summary_report_reconciles_and_passes(built):
    project, _, _, _ = built
    text = (project.reportsDir / "layer0-summary.md").read_text(encoding="utf-8")
    assert "| Manifest rows | 27 |" in text and "| Included | 21 |" in text
    assert "FINDING" not in text and "FAIL" not in text
    assert text.count("PASS") >= 8
    assert "EFTA00000017 has different content in two sets" in text
    text.encode("ascii")


def test_counts_through_duckdb_match(built):
    project, _, files, _ = built
    assert layer0_counts(project) == (27, sum(row["pageCount"] or 0 for row in files.values()))


def test_first_run_prints_the_manifest_hash_and_writes_nothing(tmp_path, release):
    config = write_project(tmp_path / "p", *release, manifestSha256=None)
    with pytest.raises(StageStop, match=ssio.sha256_file(release[1])):
        run_layer0(config)
    assert not config.dataDir.exists() and not config.reportsDir.exists()


def test_changed_manifest_is_refused(tmp_path, release):
    config = write_project(tmp_path / "p", *release, manifestSha256="0" * 64)
    with pytest.raises(StageStop, match="changed"):
        run_layer0(config)
    assert not config.dataDir.exists()


def test_stale_numbering_artifact_entry_is_an_error(tmp_path, release):
    config = write_project(tmp_path / "p", *release, numberingArtifacts=[
        {"dataSet": "Data_Set_04", "afterFileId": 30, "reason": "no gap here"}])
    with pytest.raises(Layer0Error, match="no plain gap"):
        run_layer0(config)


def test_two_runs_give_the_same_content_hashes(tmp_path, release, built):
    _, record, _, _ = built
    other = write_project(tmp_path / "second", *release)
    again = run_layer0(other)
    assert again["outputs"] == record["outputs"]
    assert {k: v["contentHash"] for k, v in again["outputs"].items()} == \
           {k: v["contentHash"] for k, v in record["outputs"].items()}


def test_rerun_skips_complete_parts_and_check_passes(built):
    project, record, _, _ = built
    before = snapshot(project.dataDir / "layer0")
    rerun = run_layer0(project)
    assert rerun["parts"] == {} and len(rerun["partsFromEarlierRuns"]) == 5
    assert rerun["outputs"] == record["outputs"]
    assert snapshot(project.dataDir / "layer0") == before
    check = run_layer0(project, check=True)
    assert check["exitCode"] == 0 and check["checkMismatches"] == []
    assert snapshot(project.dataDir / "layer0") == before


def test_check_notices_a_changed_part(built):
    project, _, _, _ = built
    base = ssio.table_dir(project.dataDir, "layer0", "gaps", 1)
    shutil.copyfile(base / "dataSet=Data_Set_03" / "part-00000.parquet",
                    base / "dataSet=Data_Set_01" / "part-00000.parquet")
    check = run_layer0(project, check=True)
    assert check["exitCode"] == 1
    assert any("Data_Set_01" in line and "gaps" in line for line in check["checkMismatches"])


def test_append_only_refuses_a_run_with_changed_settings(built, release):
    project, _, _, _ = built
    unrelated = write_project(project.projectDir, *release, seed=1, filesPerPart=9)
    assert run_layer0(unrelated)["parts"] == {}          # settings layer 0 does not use: no effect
    changed = write_project(project.projectDir, *release, excludedSets=["Data_Set_00", "Data_Set_03"])
    with pytest.raises(RunnerError, match="append-only"):
        run_layer0(changed)


def test_layer0_never_touches_the_raw_release(tmp_path, release):
    before = snapshot(release[0])
    run_layer0(write_project(tmp_path / "p", *release))
    assert snapshot(release[0]) == before
