import collections

from conftest import snapshot, write_project
from solo_selenium.runner import run_stage
from solo_selenium.stages.objects_pilot import ObjectsPilot, bucket, luminance, render_report, COUNT_BUCKETS, AREA_BUCKETS

QUIET = lambda *args: None
SETTINGS = {"maxPagesPerFile": 300, "renderPagesPerFile": 2, "renderDpi": [50, 100], "renderSets": [2, 3]}


def test_buckets_and_luminance():
    assert [bucket(n, COUNT_BUCKETS) for n in (0, 1, 2, 4, 21, 500)] == ["0", "1", "2", "3to5", "21to100", "over100"]
    assert bucket(0.0005, AREA_BUCKETS) == "under0.1pct" and bucket(0.7, AREA_BUCKETS) == "50pctOrMore"
    assert luminance((0, 0, 0)) == 0 and luminance((1,)) == 1 and luminance(None) is None


def test_pilot_counts_objects_and_writes_no_table(tmp_path, release):
    before = snapshot(release[0])
    config = write_project(tmp_path / "p", *release, objectsPilot=SETTINGS, workers=2)
    record = run_stage(ObjectsPilot(), config, out=QUIET)
    assert record["exitCode"] == 0 and record["errorCount"] == 0 and record["unitCount"] == 23
    totals = collections.Counter()
    for metrics in record["metricsBySet"].values():
        totals.update({k.split("|", 1)[1]: v for k, v in metrics.items() if k.startswith("all|")})
    assert totals["files"] == 23 and totals["pages"] == 30
    assert totals["images.count"] == 2 and totals["images.perPage.1"] == 2 and totals["images.bytes"] > 0
    assert totals["annotations.count"] == 0
    assert totals["text.chars.filled"] > 0 and totals["text.bytes"] > 0
    one = record["metricsBySet"]["Data_Set_01"]
    assert not any("render" in key for key in one)                     # set 01 is not in renderSets
    two = record["metricsBySet"]["Data_Set_02"]
    assert two["all|render.pages"] == 12 and two["all|seconds.render100dpi"] > 0
    assert two["all|render.megapixels100dpi"] > two["all|render.megapixels50dpi"]
    tables = [p for p in config.dataDir.rglob("*.parquet") if "Errors" not in str(p)]
    assert tables == []
    assert snapshot(release[0]) == before
    text = render_report(config)
    assert "## Vector drawings" in text and "| Data_Set_02 |" in text and "Render at 100 dpi" in text
    text.encode("ascii")
