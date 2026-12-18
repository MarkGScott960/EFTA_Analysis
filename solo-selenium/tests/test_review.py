"""The review tool on synthetic PDFs: the sample, the pixel helpers, the server, and the label log."""
import json
import threading
import urllib.error
import urllib.request

import pymupdf
import pytest

from conftest import write_project
from make_fixtures import build_manifest, file_name
from make_layer1_fixtures import scan, stamp
from solo_selenium.protected import ProtectedListError
from solo_selenium.review import review_settings
from solo_selenium.review.labels import log_path, read_lines, reports_path, sample_path
from solo_selenium.review.pixels import box_pixels, dark_mask, dark_share, png_gray, thumbnail
from solo_selenium.review.sample import draw_sample, page_quotas
from solo_selenium.review.server import ReviewApp, ReviewError, start_server
from solo_selenium.runner import RunnerError, StageStop, run_stage
from solo_selenium.stages.layer0_files import Layer0Files
from solo_selenium.stages.layer1_derive import Layer1Derive
from solo_selenium.stages.layer1_read import Layer1Read
from solo_selenium.stages.protected_pages import ProtectedPages

QUIET = lambda *args: None
REVIEW = {"perSet": 3, "repeatShare": 0.34, "darkPixelLevel": 96, "darkBoxMinShare": 0.5, "thumbnailDivisor": 8}
SECRET = "Covered"                       # the hidden word that sits under the dark box
DARK = (60, 186, 400, 206)


def build(kind, fileId):
    doc = pymupdf.open()
    page = doc.new_page(width=612, height=792)
    if kind == "photo":                  # an image and no text: protected
        scan(page, hidden=[])
    elif kind == "dark":                 # a scan with a hidden word under a black box, and one beside it
        scan(page)
        page.insert_text((72, 200), SECRET, fontsize=11, render_mode=3)
        page.insert_text((450, 200), "Beside", fontsize=11, render_mode=3)
        page.draw_rect(pymupdf.Rect(*DARK), color=None, fill=(0, 0, 0))
    else:
        scan(page)
    stamp(page, fileId)
    if kind == "long":                   # four pages of scan: a set with too few clean files draws several of them
        for index in range(1, 4):
            extra = doc.new_page(width=612, height=792)
            scan(extra)
            stamp(extra, fileId + index)
    if kind == "mixed":                  # a second page that is a photograph: the whole file is left out
        scan(doc.new_page(width=612, height=792), hidden=[])
    data = doc.tobytes(garbage=3, deflate=True, no_new_id=True)
    doc.close()
    return data


FILES = ([("Data_Set_01", n, "scan") for n in range(101, 107)] + [("Data_Set_01", 110, "photo"), ("Data_Set_01", 120, "mixed")]
         + [("Data_Set_02", 201, "dark"), ("Data_Set_02", 202, "scan")]
         + [("Data_Set_03", 301, "long"), ("Data_Set_03", 310, "scan")])


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    out = tmp_path_factory.mktemp("reviewRelease")
    for dataSet, fileId, kind in FILES:
        (out / "raw" / dataSet).mkdir(parents=True, exist_ok=True)
        (out / "raw" / dataSet / file_name(fileId)).write_bytes(build(kind, fileId))
    build_manifest(out / "raw", out / "manifest.csv")
    config = write_project(tmp_path_factory.mktemp("reviewProject"), out / "raw", out / "manifest.csv",
                           numberingArtifacts=[], layer0Expected=None, review=dict(REVIEW))
    for stage in (Layer0Files, Layer1Read, Layer1Derive, ProtectedPages):
        run_stage(stage(), config, out=QUIET)
    path = draw_sample(config, "wb-test")
    return config, json.loads(path.read_text(encoding="utf-8"))


def test_pixel_helpers():
    samples = bytes([0, 255, 100, 200] * 4)                  # 4 by 4
    png = png_gray(4, 4, samples)
    pixmap = pymupdf.Pixmap(png)                             # a standard reader decodes it to the same pixels
    assert (pixmap.width, pixmap.height, bytes(pixmap.samples)) == (4, 4, samples)
    assert thumbnail(4, 4, samples, 2) == (2, 2, bytes([0, 100] * 2))
    mask = dark_mask(samples, 96)
    assert mask == bytes([1, 0, 0, 0] * 4)
    assert dark_share(mask, 4, (0, 0, 1, 4)) == 1.0 and dark_share(mask, 4, (0, 0, 4, 4)) == 0.25
    assert box_pixels(0, 0, 7200, 7200, 816, 1056) == (0, 0, 96, 96)
    assert box_pixels(70000, 90000, 70010, 90010, 816, 1056) == (815, 1055, 816, 1056)     # kept inside the image
    with pytest.raises(ValueError):
        png_gray(4, 4, b"\x00")


def test_sample_is_drawn_from_clean_files_and_frozen(built):
    config, sample = built
    firsts = [i for i in sample["items"] if i["showing"] == 1]
    keys = {(i["dataSet"], i["fileId"]) for i in firsts}
    # 110 is a photograph and 120 holds one: neither file can be drawn. Three of the six clean files of set 01.
    assert not keys & {("Data_Set_01", 110), ("Data_Set_01", 120)}
    assert sample["strata"]["Data_Set_01"] == {"filesRead": 8, "filesEligible": 6, "filesSampled": 3,
                                               "pagesEligible": 6, "pagesSampled": 3}
    assert sample["strata"]["Data_Set_02"]["pagesSampled"] == 2                  # only two pages exist
    # Set 03 has two clean files for three pages: both are used, and the long one gives two of its four pages.
    assert sample["strata"]["Data_Set_03"] == {"filesRead": 2, "filesEligible": 2, "filesSampled": 2,
                                               "pagesEligible": 5, "pagesSampled": 3}
    perFile = {}
    for item in firsts:
        perFile.setdefault((item["dataSet"], item["fileId"]), []).append(item)
    assert sorted(len(v) for k, v in perFile.items() if k[0] == "Data_Set_03") == [1, 2]
    assert all(len(v) == 1 for k, v in perFile.items() if k[0] != "Data_Set_03")
    assert len({(i["dataSet"], i["fileId"], i["pageNo"]) for i in firsts}) == len(firsts) == sample["pages"] == 8
    expected = {"Data_Set_01": 0.5, "Data_Set_02": 1.0}
    assert all(i["inclusionProbability"] == expected[i["dataSet"]] for i in firsts if i["dataSet"] in expected)
    assert sorted(i["inclusionProbability"] for i in firsts if i["dataSet"] == "Data_Set_03") == [0.5, 0.5, 1.0]
    repeats = [i for i in sample["items"] if i["showing"] == 2]
    assert len(repeats) == 3 and [i["itemNo"] for i in sample["items"]] == list(range(1, 12))
    for repeat in repeats:                                                       # a repeat comes after its first showing
        first = next(i for i in firsts if (i["dataSet"], i["fileId"], i["pageNo"]) == (repeat["dataSet"], repeat["fileId"], repeat["pageNo"]))
        assert first["itemNo"] < repeat["itemNo"]
    assert sample["purpose"].startswith("exploratory") and sample["layer1Runs"]["read"]
    with pytest.raises(RunnerError, match="frozen"):                             # never redrawn in place
        draw_sample(config, "wb-test")
    with pytest.raises(RunnerError):
        draw_sample(config, "Bad ID")
    again = draw_sample(config, "wb-test-2")                                     # another ID: another draw, same rules
    other = json.loads(again.read_text(encoding="utf-8"))
    assert other["pages"] == 8 and sample_path(config, "wb-test-2") == again


def test_page_quotas():
    assert page_quotas([3, 1, 9, 2], 2) == [1, 1, 0, 0]                          # enough files: one page each
    assert page_quotas([4, 1], 3) == [2, 1] and page_quotas([1, 4], 3) == [1, 2]
    assert page_quotas([1, 1], 50) == [1, 1]                                     # never more than exist
    assert page_quotas([100, 3, 100], 50) == [24, 3, 23]                         # a short file gives what it has
    assert sum(page_quotas([700, 711], 50)) == 50 and page_quotas([], 5) == []


def test_sample_needs_the_protected_list(tmp_path, built):
    config, _ = built
    bare = write_project(tmp_path / "bare", config.dataRoot, config.manifestPath, numberingArtifacts=[],
                         layer0Expected=None, review=dict(REVIEW))
    for stage in (Layer0Files, Layer1Read, Layer1Derive):
        run_stage(stage(), bare, out=QUIET)
    with pytest.raises(ProtectedListError):
        draw_sample(bare, "wb-none")
    missing = write_project(tmp_path / "noSettings", config.dataRoot, config.manifestPath)
    with pytest.raises(StageStop):
        review_settings(missing)


def item_for(app, fileId):
    return next(n for n, item in app.items.items() if item["fileId"] == fileId and item["showing"] == 1)


def test_text_on_a_dark_region_never_leaves_the_program(built):
    config, _ = built
    app = ReviewApp(config, "wb-test")
    content = app.item(item_for(app, 201))
    words = {w["text"] or w["key"]: w for w in content["words"]}
    assert SECRET not in json.dumps(content)                                     # not in what the browser gets
    assert content["withheldCount"] == 1 and "Beside" in words and not words["Beside"]["withheld"]
    assert [w for w in content["words"] if w["withheld"]][0]["text"] is None
    plain = app.item(item_for(app, 202))
    assert plain["withheldCount"] == 0 and {"Hidden", "words"} <= {w["text"] for w in plain["words"]}
    assert any(w["visible"] for w in plain["words"]) and (plain["width"], plain["height"]) == (816, 1056)
    app.close()


def test_labels_are_checked_and_appended(built):
    config, _ = built
    app = ReviewApp(config, "wb-test")
    first = app.state()["next"]
    assert first == 1 and app.state()["labeled"] == 0
    key = app.item(first)["words"][0]["key"]
    for bad in ({"verdict": "fine"}, {"verdict": "good", "revealed": False},
                {"verdict": "good", "revealed": True, "reasons": ["other"]},
                {"verdict": "bad", "revealed": True},
                {"verdict": "bad", "revealed": True, "wordMarks": {key: "missingText"}},
                {"verdict": "bad", "revealed": True, "reasons": ["other"], "note": "caf\u00e9"},
                {"verdict": "good", "revealed": True, "features": ["signature"]},
                {"verdict": "good", "revealed": True, "notAllMarked": True},
                {"verdict": "skip", "notAllMarked": True}):
        with pytest.raises(ReviewError):
            app.label(dict(bad, itemNo=first))
    with pytest.raises(ReviewError):
        app.label({"itemNo": 99, "verdict": "skip"})
    assert not log_path(config, "wordBoxes", "wb-test").exists()                 # a refused label writes nothing
    state = app.label({"itemNo": first, "verdict": "bad", "revealed": True, "wordMarks": {key: "wrongText"},
                       "missingMarks": [[10, 20]], "note": "  two   spaces ", "counts": {"words": 12, "withheld": 0},
                       "features": ["formMarks", "handwriting"], "notAllMarked": True})
    assert state["labeled"] == 1 and state["next"] == 2
    app.label({"itemNo": first, "verdict": "good", "revealed": True, "features": ["handwriting"]})   # a relabel is a new line: good printed text on a page with handwriting
    app.label({"itemNo": 2, "verdict": "skip"})
    lines = read_lines(log_path(config, "wordBoxes", "wb-test"))
    assert [(r["itemNo"], r["verdict"]) for r in lines] == [(first, "bad"), (first, "good"), (2, "skip")]
    assert lines[0]["reasons"] == ["wrongText", "missingText"] and lines[0]["wordMarks"] == {key: "wrongText"}
    assert lines[0]["note"] == "two spaces" and lines[0]["wordCount"] == 12 and lines[0]["sampleId"] == "wb-test"
    assert lines[0]["layer1Runs"]["read"] and lines[0]["toolVersion"] == 2 and lines[0]["showing"] in (1, 2)
    assert lines[0]["features"] == ["handwriting", "formMarks"] and lines[0]["notAllMarked"] is True
    assert lines[1]["features"] == ["handwriting"] and lines[2]["features"] == [] and lines[2]["notAllMarked"] is False
    assert app.state()["labeled"] == 2
    app.close()


def test_server_answers_only_its_own_address_and_stores_nothing(built):
    config, _ = built
    app = ReviewApp(config, "wb-test")
    server, address = start_server(app)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def get(url, **headers):
        return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30)
    try:
        assert address.startswith("http://127.0.0.1:") and server.server_address[0] == "127.0.0.1"
        root = address.rsplit("/", 2)[0]
        for wrong in (root + "/", root + "/not-the-token/", root + "/not-the-token/api/image?i=3"):
            with pytest.raises(urllib.error.HTTPError) as refused:
                get(wrong)
            assert refused.value.code == 404
        with pytest.raises(urllib.error.HTTPError):                              # another host name: refused
            get(address, Host="example.org")
        page = get(address)
        assert b"solo-selenium review" in page.read() and page.headers["Cache-Control"].startswith("no-store")
        itemNo = item_for(app, 202)
        for name, size in (("thumb", (102, 132)), ("image", (816, 1056))):
            reply = get(f"{address}api/{name}?i={itemNo}")
            pixmap = pymupdf.Pixmap(reply.read())
            assert (pixmap.width, pixmap.height) == size and reply.headers["Content-Type"] == "image/png"
            assert reply.headers["Cache-Control"].startswith("no-store")
        assert json.loads(get(address + "api/state").read())["items"] == 11
        body = json.dumps({"itemNo": itemNo, "revealed": False}).encode("ascii")
        post = urllib.request.Request(address + "api/protect", data=body, headers={"Content-Type": "application/json"})
        assert json.loads(urllib.request.urlopen(post, timeout=30).read())["notShowable"] >= 0
        # Reported: logged, and never shown again by any item of this page.
        assert [(r["fileId"], r["report"]) for r in read_lines(reports_path(config))] == [(202, "shouldBeProtected")]
        for name in ("thumb", "image"):
            with pytest.raises(urllib.error.HTTPError) as refused:
                get(f"{address}api/{name}?i={itemNo}")
            assert refused.value.code == 403
        assert json.loads(get(f"{address}api/item?i={itemNo}").read())["refused"] == "reported"
    finally:
        server.shutdown()
        server.server_close()
        app.close()
    assert not [p for p in config.dataDir.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".pgm")]    # no image on disk


def test_a_protected_page_is_never_served(built):
    config, _ = built
    app = ReviewApp(config, "wb-test")
    app.items[99] = {"itemNo": 99, "dataSet": "Data_Set_01", "fileId": 110, "pageNo": 1, "showing": 1,
                     "partKey": "dataSet=Data_Set_01/part-00000"}                # forced in: a listed page
    app.items[98] = dict(app.items[99], itemNo=98, fileId=999)                   # and one that was never read
    for itemNo in (98, 99):
        assert app.item(itemNo)["refused"] == "protected"
        for call in (app.thumb, app.image):
            with pytest.raises(ReviewError):
                call(itemNo)
    app.close()
    with pytest.raises(RunnerError):
        ReviewApp(config, "no-such-sample")
