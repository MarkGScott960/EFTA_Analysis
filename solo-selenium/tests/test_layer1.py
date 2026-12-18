"""Layer 1 on synthetic PDFs: the read stage, the derive stage, the protected-page list,
the shared page-image function, and the summary report. Expected values are worked out by
hand from tests/fixtures/make_layer1_fixtures.py."""
import shutil

import pymupdf
import pytest
import yaml

from conftest import DERIVE_SETTINGS, snapshot, write_project
from make_fixtures import file_name
from make_layer1_fixtures import (DARK_BOX, READABLE_FILES, READABLE_PAGES, make_layer1_fixtures)
from solo_selenium import io as ssio
from solo_selenium import protected as gate
from solo_selenium.config import load_config
from solo_selenium.page_image import Caller, PageImageReader, PageRefused
from solo_selenium.runner import RunnerError, StageStop, run_stage, table_base
from solo_selenium.schemas import load_schema
from solo_selenium.stages import layer1_read
from solo_selenium.stages.layer0_files import Layer0Files
from solo_selenium.stages.layer1_derive import Layer1Derive
from solo_selenium.stages.layer1_read import Layer1Read, build_parts, hash_file, hundredths
from solo_selenium.stages.layer1_summary import layer1_counts, render_summary
from solo_selenium.stages.protected_pages import ProtectedPages

QUIET = lambda *args: None
LAYER1 = (Layer0Files, Layer1Read, Layer1Derive, ProtectedPages)
PAGE_W, PAGE_H = 61200, 79200          # a letter page in hundredths of a point


def project_for(folder, rawDir, manifestPath, **overrides):
    return write_project(folder, rawDir, manifestPath, numberingArtifacts=[], layer0Expected=None, **overrides)


def run_all(config, stages=LAYER1):
    return {stage.name: run_stage(stage(), config, out=QUIET) for stage in stages}


def rows(config, stage, tableName, **where):
    instance = stage()
    schemaName = instance.errorsSchema if tableName == instance.errorsTable else tableName
    base = table_base(config, instance, tableName, load_schema(schemaName, config.schemasDir))
    found = ssio.read_table_dir(base).to_pylist()
    return [row for row in found if all(row[key] == value for key, value in where.items())]


def one(config, stage, tableName, **where):
    found = rows(config, stage, tableName, **where)
    assert len(found) == 1, found
    return found[0]


@pytest.fixture(scope="module")
def release1(tmp_path_factory):
    return make_layer1_fixtures(tmp_path_factory.mktemp("release1"))


@pytest.fixture(scope="module")
def built(tmp_path_factory, release1):
    """The four stages, run once with one worker."""
    config = project_for(tmp_path_factory.mktemp("built"), *release1)
    return config, run_all(config)


# ------------------------------------------------------------------ the read stage

def test_every_readable_file_is_read_included_or_not(built):
    config, records = built
    read = records["layer1Read"]
    assert read["exitCode"] == 0 and read["errorCount"] == 0 and read["unitCount"] == READABLE_FILES
    metadata = rows(config, Layer1Read, "fileMetadata")
    assert len(metadata) == READABLE_FILES
    assert len(rows(config, Layer1Read, "pages")) == READABLE_PAGES == sum(m["pageCountRead"] for m in metadata)
    # Both copies of 301 are read; layer 0 excludes one of them, and that is applied when querying.
    assert {m["dataSet"] for m in metadata if m["fileId"] == 301} == {"Data_Set_01", "Data_Set_03"}
    assert "Data_Set_00" not in {m["dataSet"] for m in metadata}                 # test copies are never read
    assert not [m for m in metadata if m["fileId"] == 204]                        # the HTML file is not a PDF
    assert all(m["sha256Matches"] and m["sizeMatches"] and m["pageCountMatchesManifest"] for m in metadata)
    assert all(m["eofMarkerCount"] == 1 and m["pdfVersion"] == "PDF 1.7" and m["producer"] is None for m in metadata)
    assert all(len(m["sha256Read"]) == 64 for m in metadata)
    # A long test file is cut into parts of 5 pages; here every file fits, so parts hold whole files.
    assert read["outputs"]["pages"]["partCount"] >= 3


def test_words_carry_position_visibility_and_font_size(built):
    config, _ = built
    words = rows(config, Layer1Read, "words", dataSet="Data_Set_01", fileId=101)
    assert [w["text"] for w in words][:3] == ["Hidden", "words", "from"] and len(words) == 14
    assert all(w["textSource"] == "dojLayer" for w in words)
    hidden, stamp = words[0], words[-1]
    assert (hidden["x0"], hidden["y0"]) == (7200, 8818) and hidden["isVisible"] is False and hidden["fontSize"] == 1100
    assert stamp["text"] == "EFTA00000101" and stamp["isVisible"] is True and stamp["fontSize"] == 900
    assert (stamp["x0"], stamp["y1"]) == (47000, 77269)
    page = one(config, Layer1Read, "pages", dataSet="Data_Set_01", fileId=101)
    assert (page["visibleCharCount"], page["invisibleCharCount"]) == (12, 55)        # the stamp; the two hidden lines
    assert page["visibleCharCount"] + page["invisibleCharCount"] == sum(len(w["text"]) for w in words)
    text = one(config, Layer1Read, "pageText", dataSet="Data_Set_01", fileId=101)
    assert text["wordRows"] == 14 and text["text"].endswith("EFTA00000101\n") and text["textSource"] == "dojLayer"


def test_positions_are_on_the_page_as_displayed(built):
    """File 104 is file 101 on a page rotated 90 degrees: a point (x, y) moves to (height - y, x)."""
    config, _ = built
    upright = rows(config, Layer1Read, "words", dataSet="Data_Set_01", fileId=101)
    turned = rows(config, Layer1Read, "words", dataSet="Data_Set_01", fileId=104)
    assert len(upright) == len(turned) == 14
    for before, after in zip(upright, turned):
        expected = (PAGE_H - before["y1"], before["x0"], PAGE_H - before["y0"], before["x1"])
        assert before["text"][:4] == after["text"][:4]
        assert all(abs(a - b) <= 1 for a, b in zip(expected, (after["x0"], after["y0"], after["x1"], after["y1"])))
    page = one(config, Layer1Read, "pages", dataSet="Data_Set_01", fileId=104)
    assert (page["pageWidth"], page["pageHeight"], page["rotation"]) == (PAGE_H, PAGE_W, 90)
    assert (page["mediaWidth"], page["mediaHeight"]) == (PAGE_W, PAGE_H)
    assert (page["imageX0"], page["imageY0"], page["imageX1"], page["imageY1"]) == (0, 0, PAGE_H, PAGE_W)
    drawing = one(config, Layer1Read, "drawings", dataSet="Data_Set_01", fileId=104)
    assert (drawing["x0"], drawing["y0"], drawing["x1"], drawing["y1"]) == (0, 0, PAGE_H, PAGE_W)
    # File 107: an annotation at (72, 300, 200, 320) and a link at (72, 400, 200, 420) before rotation.
    marks = {m["kind"]: (m["x0"], m["y0"], m["x1"], m["y1"])
             for m in rows(config, Layer1Read, "annotations", dataSet="Data_Set_01", fileId=107)}
    assert marks["link"] == (PAGE_H - 42000, 7200, PAGE_H - 40000, 20000)
    x0, y0, x1, y1 = marks["Highlight"]             # the reader pads a highlight a little beyond its box
    assert x0 <= PAGE_H - 32000 and x1 >= PAGE_H - 30000 and y0 <= 7200 and y1 >= 20000 and x1 - x0 < 2500


def test_objects_are_recorded_as_read(built):
    config, _ = built
    page = one(config, Layer1Read, "pages", dataSet="Data_Set_02", fileId=201)
    assert page["paintOrder"] == "fill-path>fill-image>ignore-text>fill-text>fill-path"
    assert (page["imageCount"], page["imagePaintCount"], page["annotationCount"], page["linkCount"]) == (1, 1, 1, 1)
    drawings = rows(config, Layer1Read, "drawings", dataSet="Data_Set_02", fileId=201)
    assert page["drawingCount"] == len(drawings) == 3          # background, the dark box, the highlight's own shape
    dark = [d for d in drawings if d["fillLuminance"] == 0]
    assert len(dark) == 1 and dark[0]["itemKinds"] == "re" and dark[0]["pathType"] == "f"
    assert (dark[0]["x0"], dark[0]["y0"], dark[0]["x1"], dark[0]["y1"]) == tuple(100 * v for v in DARK_BOX)
    assert dark[0]["seqNo"] > page["imagePaintSeq"] > drawings[0]["seqNo"]       # drawn over the image
    assert [a["kind"] for a in rows(config, Layer1Read, "annotations", dataSet="Data_Set_02", fileId=201)] == ["Highlight", "link"]

    two = one(config, Layer1Read, "pages", dataSet="Data_Set_02", fileId=202)
    images = rows(config, Layer1Read, "images", dataSet="Data_Set_02", fileId=202)
    assert (two["imageCount"], two["imagePaintCount"], len(images)) == (2, 2, 2)
    assert [i["imageNo"] for i in images] == [1, 2] and images[0]["sha256"] != images[1]["sha256"]
    assert all(len(i["sha256"]) == 64 and i["storedBytes"] > 0 and (i["widthPx"], i["heightPx"]) == (41, 106) for i in images)
    assert (two["imageX0"], two["imageX1"]) == (0, 30600)                         # the largest paint; here the first of two equal ones
    # The same picture stored the same way has the same hash wherever it appears.
    same = {one(config, Layer1Read, "images", dataSet=d, fileId=f)["sha256"]
            for d, f in (("Data_Set_01", 101), ("Data_Set_03", 300), ("Data_Set_01", 104))}
    assert len(same) == 1
    text_only = one(config, Layer1Read, "pages", dataSet="Data_Set_02", fileId=203)
    assert (text_only["imageCount"], text_only["imagePaintSeq"], text_only["imageX0"], text_only["paintOrder"]) == (0, None, None, "fill-text")
    mixed = rows(config, Layer1Read, "pages", dataSet="Data_Set_01", fileId=105)
    assert [(p["pageNo"], p["pageWidth"], p["pageHeight"], p["eftaExpected"]) for p in mixed] == [(1, PAGE_W, PAGE_H, 105), (2, 50000, 70000, 106)]


def test_runs_characters_and_paths_are_captured(built):
    config, _ = built
    spans = rows(config, Layer1Read, "spans", dataSet="Data_Set_01", fileId=101)
    assert [(r["text"], r["charCount"], r["isVisible"], r["fontSize"]) for r in spans] == [
        ("Hidden words from the scanned page", 34, False, 1100), ("appear here on two lines of text", 32, False, 1100),
        ("EFTA00000101", 12, True, 900)]
    assert all(r["fontName"] == "Helvetica" and (r["dirX"], r["dirY"]) == (1000, 0) for r in spans)
    assert (spans[0]["originX"], spans[0]["originY"], spans[0]["alpha"], spans[2]["alpha"], spans[2]["charFlags"]) == (7200, 10000, 0, 255, 16)
    words = rows(config, Layer1Read, "words", dataSet="Data_Set_01", fileId=101)
    assert [w["spanNo"] for w in words] == [0] * 14            # every line here is one run
    chars = rows(config, Layer1Read, "chars", dataSet="Data_Set_01", fileId=101)
    assert len(chars) == 34 + 32 + 12 == sum(r["charCount"] for r in spans)
    first = [c for c in chars if (c["blockNo"], c["lineNo"]) == (0, 0)]
    assert "".join(c["c"] for c in first) == spans[0]["text"] and first[6]["c"] == " "      # white space is kept
    assert (first[0]["x0"], first[0]["y0"], first[0]["x1"], first[0]["y1"], first[0]["originY"]) == (7200, 8818, 7994, 10329, 10000)
    assert first[1]["x0"] == first[0]["x1"] and [c["charNo"] for c in first] == list(range(34))
    turned = rows(config, Layer1Read, "spans", dataSet="Data_Set_01", fileId=104)[0]     # the same run on the rotated page
    assert (turned["dirX"], turned["dirY"], turned["originX"], turned["originY"]) == (0, 1000, PAGE_H - 10000, 7200)

    items = rows(config, Layer1Read, "drawingItems", dataSet="Data_Set_02", fileId=201)
    dark = [i for i in items if i["drawingNo"] == 2]
    assert [(i["kind"], i["x0"], i["y0"], i["x1"], i["y1"], i["x2"]) for i in dark] == [("re",) + tuple(100 * v for v in DARK_BOX) + (None,)]
    curve = [i for i in items if i["drawingNo"] == 3 and i["kind"] == "c"][0]            # the highlight's rounded end
    assert None not in (curve["x0"], curve["y0"], curve["x3"], curve["y3"]) and curve["orientation"] is None
    drawing = rows(config, Layer1Read, "drawings", dataSet="Data_Set_02", fileId=201)[1]
    assert (drawing["fillRgb"], drawing["evenOdd"], drawing["strokeRgb"]) == (0, False, None)
    assert rows(config, Layer1Read, "drawings", dataSet="Data_Set_02", fileId=201)[0]["fillRgb"] == 0xFFFFFF
    paints = rows(config, Layer1Read, "imagePaints", dataSet="Data_Set_02", fileId=202)
    assert [(r["paintNo"], r["kind"], r["x0"], r["x1"]) for r in paints] == [(1, "fill-image", 0, 30600), (2, "fill-image", 30600, PAGE_W)]
    assert paints[0]["seqNo"] < paints[1]["seqNo"]
    same = {one(config, Layer1Read, "pages", dataSet=d, fileId=301)["contentSha256"] for d in ("Data_Set_01", "Data_Set_03")}
    other = one(config, Layer1Read, "pages", dataSet="Data_Set_03", fileId=300)["contentSha256"]
    assert len(same) == 1 and other not in same and len(other) == 64        # 300 differs only in its stamp


def test_pdf_objects_hold_everything_but_the_pictures(built, release1):
    import hashlib
    config, _ = built
    objects = rows(config, Layer1Read, "pdfObjects", dataSet="Data_Set_02", fileId=201)
    with pymupdf.open(release1[0] / "Data_Set_02" / file_name(201)) as doc:
        assert [o["xref"] for o in objects] == list(range(doc.xref_length()))        # xref 0 is the trailer
        for o in objects[1:]:
            assert o["objectText"] == doc.xref_object(o["xref"], compressed=True)
            if o["streamKind"] is not None:                                         # checkable against the file
                assert o["rawSha256"] == hashlib.sha256(doc.xref_stream_raw(o["xref"])).hexdigest()
    assert "/Root" in objects[0]["objectText"] and objects[0]["streamKind"] is None
    picture = [o for o in objects if o["streamKind"] == "image"]
    image = one(config, Layer1Read, "images", dataSet="Data_Set_02", fileId=201)
    assert len(picture) == 1 and picture[0]["streamBytes"] is None and picture[0]["streamLength"] is None
    assert (picture[0]["xref"], picture[0]["rawLength"], picture[0]["rawSha256"]) == (image["xref"], image["storedBytes"], image["sha256"])
    stored = [o for o in objects if o["streamKind"] == "stored"]
    assert stored and all(len(o["streamBytes"]) == o["streamLength"] for o in stored)
    assert not [o for o in objects if o["streamBytes"] is not None and bytes([200]) * 64 in o["streamBytes"]]   # no pixels
    # The page's drawing instructions are there in full: joined, they are what pages.contentSha256 hashes.
    pageObject = [o for o in objects if "/Type/Page/" in (o["objectText"] or "")][0]["objectText"]
    numbers = [int(n) for n in pageObject.split("/Contents[")[1].split("]")[0].replace(" 0 R", "").split()]
    byXref = {o["xref"]: o for o in objects}
    content = b" ".join(byXref[n]["streamBytes"] for n in numbers)       # the reader joins streams with a space
    page = one(config, Layer1Read, "pages", dataSet="Data_Set_02", fileId=201)
    assert (len(content), hashlib.sha256(content).hexdigest()) == (page["contentLength"], page["contentSha256"])
    assert b"3 Tr" in content and b"re" in content                     # hidden text and the boxes
    # Every file opened has its objects, and nothing but text streams and the like is stored.
    everything = rows(config, Layer1Read, "pdfObjects")
    assert len({(o["dataSet"], o["fileId"]) for o in everything}) == READABLE_FILES
    assert {o["streamKind"] for o in everything} <= {None, "stored", "image"}
    assert all(o["streamBytes"] is None for o in everything if o["streamKind"] == "image")
    offsets = one(config, Layer1Read, "fileMetadata", dataSet="Data_Set_02", fileId=201)
    assert offsets["eofOffsets"] == str(offsets["sizeBytesRead"] - 6) and offsets["eofMarkerCount"] == 1


def test_heavy_tables_can_be_switched_off(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1, layer1={"pagesPerPart": 5, "storeWordFontSize": False,
                                                            "storeChars": False, "storePdfObjects": False})
    records = run_all(config)
    outputs = records["layer1Read"]["outputs"]
    assert (outputs["chars"]["rows"], outputs["pdfObjects"]["rows"], outputs["spans"]["rows"] > 0) == (0, 0, True)
    assert all(w["fontSize"] is None for w in rows(config, Layer1Read, "words"))
    text = render_summary(config)
    assert "chars is switched off" in text and "pdfObjects is switched off" in text and "FINDING" not in text


def test_plan_cuts_long_files_into_page_ranges():
    row = lambda fileId, pages: {"fileName": file_name(fileId), "fileId": fileId, "sha256": "x", "sizeBytes": 1, "pageCount": pages}
    parts = build_parts({"Data_Set_09": [row(1, 3), row(4, 4), row(8, 12), row(20, 1)]}, 5)
    plan = [[(item.fileId, item.pageFrom, item.pageTo, item.toEnd, item.isFirst) for item in part.payload] for part in parts]
    assert plan == [[(1, 1, 3, True, True)],                         # 3 pages; the next file would pass 5
                    [(4, 1, 4, True, True), (8, 1, 1, False, True)],  # 4 pages, then the first page of the long file
                    [(8, 2, 6, False, False)],
                    [(8, 7, 11, False, False)],
                    [(8, 12, 12, True, False), (20, 1, 1, True, True)]]
    assert [part.partNo for part in parts] == [0, 1, 2, 3, 4] and [part.unitCount for part in parts] == [1, 2, 0, 0, 1]
    assert all(sum(item.pageTo - item.pageFrom + 1 for item in part.payload) <= 5 for part in parts)
    capped = build_parts({"Data_Set_09": [dict(row(1, 9), pagesPlanned=3)]}, 5)       # a pilot's page cap
    assert [(i.pageFrom, i.pageTo, i.toEnd) for i in capped[0].payload] == [(1, 3, False)]


def test_long_file_spans_parts(tmp_path):
    rawDir = tmp_path / "raw" / "Data_Set_09"
    rawDir.mkdir(parents=True)
    doc = pymupdf.open()
    for index in range(12):
        doc.new_page(width=612, height=792).insert_text((72, 100), f"Page {index + 1} of twelve", fontsize=11)
    doc.save(rawDir / file_name(500), no_new_id=True)
    doc.close()
    from make_fixtures import build_manifest
    build_manifest(tmp_path / "raw", tmp_path / "manifest.csv")
    config = project_for(tmp_path / "p", tmp_path / "raw", tmp_path / "manifest.csv")
    records = run_all(config)
    assert records["layer1Read"]["outputs"]["pages"]["partCount"] == 3              # 5 + 5 + 2 pages
    assert len(rows(config, Layer1Read, "fileMetadata")) == 1                       # written once, by the first range
    pages = rows(config, Layer1Read, "pages")
    assert [p["pageNo"] for p in pages] == list(range(1, 13))
    words = rows(config, Layer1Read, "words")
    assert len(words) == 48 and {w["pageNo"] for w in words} == set(range(1, 13))
    assert len(rows(config, Layer1Derive, "pageObjectMeasures")) == 12
    assert run_stage(Layer1Read(), config, check=True, out=QUIET)["exitCode"] == 0


def test_hash_counts_end_of_file_markers_across_chunks(tmp_path):
    path = tmp_path / "f.bin"
    path.write_bytes(b"ab%%EOF" + b"x" * 10 + b"%%EOF\n")
    digest, size, offsets = hash_file(path, chunkBytes=4)            # chunks cut both markers
    assert (size, offsets) == (23, [2, 17]) and digest == ssio.sha256_file(path)
    assert hash_file(path)[2] == [2, 17]
    assert hundredths(88.175) == 8818 and hundredths(0.004) == 0 and hundredths(72) == 7200


# ------------------------------------------------------------------ the derive stage

def test_stamp_rule(built):
    config, _ = built
    measure = lambda dataSet, fileId, pageNo=1: one(config, Layer1Derive, "pageTextMeasures", dataSet=dataSet, fileId=fileId, pageNo=pageNo)
    plain = measure("Data_Set_01", 101)
    assert (plain["stampNumber"], plain["stampMatches"], plain["stampCandidates"], plain["stampFoundBy"]) == (101, True, 1, "visible")
    wrong = measure("Data_Set_01", 105)                                  # the page carries EFTA00000999
    assert (wrong["stampNumber"], wrong["stampMatches"]) == (999, False)
    none = measure("Data_Set_01", 105, 2)
    assert (none["stampNumber"], none["stampMatches"], none["stampCandidates"], none["stampFoundBy"]) == (None, None, 0, None)
    # 202: the stamp is there twice, hidden and visible. The visible one is chosen; both are stamp words.
    candidates = rows(config, Layer1Derive, "stamps", dataSet="Data_Set_02", fileId=202)
    assert [(c["isVisible"], c["isChosen"], c["matchesChosen"], c["stampNumber"]) for c in candidates] == \
        [(False, False, True, 202), (True, True, True, 202)]
    twice = measure("Data_Set_02", 202)
    assert (twice["stampCandidates"], twice["wordCount"], twice["visibleStampChars"]) == (2, 6, 12)
    # 203: EFTA and the digits are two words on one line.
    split = one(config, Layer1Derive, "stamps", dataSet="Data_Set_02", fileId=203)
    assert (split["wordCount"], split["stampNumber"], split["isVisible"], split["isChosen"]) == (2, 203, True, True)
    assert measure("Data_Set_02", 203)["wordCount"] == 8                 # both stamp words are left out


def test_text_measures(built):
    config, _ = built
    measure = lambda dataSet, fileId, pageNo=1: one(config, Layer1Derive, "pageTextMeasures", dataSet=dataSet, fileId=fileId, pageNo=pageNo)
    scan = measure("Data_Set_01", 101)
    assert (scan["wordCount"], scan["charCount"], scan["hasText"], scan["alphaWordShare"]) == (13, 55, True, 1.0)
    assert (scan["visibleStampChars"], scan["visibleOtherChars"]) == (12, 0)
    words = [w for w in rows(config, Layer1Read, "words", dataSet="Data_Set_01", fileId=101) if not w["text"].startswith("EFTA")]
    area = sum((w["x1"] - w["x0"]) * (w["y1"] - w["y0"]) for w in words) / (PAGE_W * PAGE_H)
    assert scan["wordBoxCoverage"] == pytest.approx(area, rel=1e-6)
    photo = measure("Data_Set_01", 102)
    assert (photo["wordCount"], photo["charCount"], photo["hasText"], photo["alphaWordShare"], photo["wordBoxCoverage"]) == (0, 0, False, None, 0.0)
    noise = measure("Data_Set_01", 103)                                 # 31 characters of noise, no word of 2 to 15 letters
    assert (noise["wordCount"], noise["charCount"], noise["hasText"], noise["alphaWordShare"]) == (13, 31, True, 0.0)
    mixed = measure("Data_Set_01", 105)                                 # 8 words, one of them the single letter "a"
    assert (mixed["wordCount"], mixed["alphaWordShare"], mixed["visibleOtherChars"]) == (8, 0.875, 32)
    short = measure("Data_Set_01", 107)                                 # 19 characters: not above the threshold of 20
    assert (short["charCount"], short["hasText"]) == (19, False)


def test_object_measures(built):
    config, _ = built
    measures = {(m["dataSet"], m["fileId"], m["pageNo"]): m for m in rows(config, Layer1Derive, "pageObjectMeasures")}
    assert len(measures) == READABLE_PAGES
    scan = measures[("Data_Set_01", 101, 1)]
    assert (scan["largestImageCoverage"], scan["fullPageImage"], scan["drawingsAreStandard"]) == (1.0, True, True)
    assert scan["imageDpi"] == pytest.approx(82 / 8.5)
    overlay = measures[("Data_Set_02", 201, 1)]                 # a dark box and a highlight besides the background
    assert (overlay["fullPageImage"], overlay["drawingsAreStandard"]) == (True, False)
    two = measures[("Data_Set_02", 202, 1)]
    assert (two["largestImageCoverage"], two["fullPageImage"], two["imageDpi"]) == (0.5, False, None)
    none = measures[("Data_Set_01", 105, 2)]
    assert (none["largestImageCoverage"], none["fullPageImage"], none["drawingsAreStandard"]) == (0.0, False, False)
    turned = measures[("Data_Set_01", 104, 1)]
    assert turned["imageDpi"] == pytest.approx(82 / 8.5) and turned["fullPageImage"]
    assert all(p["cropDiffers"] is False for p in rows(config, Layer1Read, "pages"))


def test_crop_box_is_compared_by_size_and_offset(tmp_path):
    """A media box that does not start at zero is not a crop; a smaller crop box is."""
    from make_golden import pdf_bytes
    from make_fixtures import build_manifest
    rawDir = tmp_path / "raw" / "Data_Set_09"
    rawDir.mkdir(parents=True)
    content = b"BT /F1 11 Tf 72 500 Td (Words on a page) Tj ET\n"
    shifted = pdf_bytes([(612, 792, 0, content, False)]).replace(b"/MediaBox [0 0 612 792]", b"/MediaBox [0 -18 612 774]")
    cropped = pdf_bytes([(612, 792, 0, content, False)]).replace(
        b"/MediaBox [0 0 612 792]", b"/MediaBox [0 0 612 792] /CropBox [50 50 500 700]")
    moved = pdf_bytes([(612, 792, 270, content, False)]).replace(b"/MediaBox [0 0 612 792]", b"/MediaBox [10 -18 622 774]")
    (rawDir / file_name(800)).write_bytes(shifted)
    (rawDir / file_name(801)).write_bytes(cropped)
    (rawDir / file_name(802)).write_bytes(moved)
    build_manifest(tmp_path / "raw", tmp_path / "manifest.csv")
    config = project_for(tmp_path / "p", tmp_path / "raw", tmp_path / "manifest.csv")
    run_all(config, LAYER1[:2])
    pages = {p["fileId"]: p for p in rows(config, Layer1Read, "pages")}
    assert (pages[800]["cropDiffers"], pages[800]["pageWidth"], pages[800]["pageHeight"]) == (False, PAGE_W, PAGE_H)
    assert (pages[801]["cropDiffers"], pages[801]["pageWidth"], pages[801]["pageHeight"]) == (True, 45000, 65000)
    # A media box moved sideways as well, on a turned page: still not a crop (the first full run flagged these).
    assert (pages[802]["cropDiffers"], pages[802]["pageWidth"], pages[802]["pageHeight"]) == (False, PAGE_H, PAGE_W)
    boxes = lambda p: tuple(p[name] for name in ("mediaX0", "mediaY0", "cropOffsetX", "cropOffsetY", "cropWidth", "cropHeight"))
    assert boxes(pages[800]) == (0, -1800, 0, 0, PAGE_W, PAGE_H)
    assert boxes(pages[802]) == (1000, -1800, 0, 0, PAGE_W, PAGE_H)
    assert boxes(pages[801]) == (0, 0, 5000, 9200, 45000, 65000)        # 92 points down from the top: 792 - 700


def test_text_outside_the_page_and_layers_are_counted(tmp_path):
    """The reader leaves out text off the page and text on a layer that is off; the tables must say so."""
    from make_golden import pdf_bytes
    from make_fixtures import build_manifest
    rawDir = tmp_path / "raw" / "Data_Set_09"
    rawDir.mkdir(parents=True)
    content = (b"BT /F1 11 Tf 72 500 Td (Inside) Tj ET\nBT /F1 11 Tf 700 500 Td (Right) Tj ET\n"
               b"BT /F1 11 Tf 595 300 Td (Straddle) Tj ET\nBT /F1 11 Tf 72 -40 Td (Below) Tj ET\n")
    (rawDir / file_name(810)).write_bytes(pdf_bytes([(612, 792, 0, content, False)]))
    (rawDir / file_name(811)).write_bytes(pdf_bytes([(612, 792, 90, content, False)]))        # the same, turned
    (rawDir / file_name(812)).write_bytes(pdf_bytes([(612, 792, 0, content, False)]).replace(
        b"/MediaBox [0 0 612 792]", b"/MediaBox [0 0 612 792] /CropBox [50 50 500 700]"))     # the crop cuts more off
    layered = pymupdf.open()
    page = layered.new_page(width=612, height=792)
    page.insert_text((72, 100), "Shown words", fontsize=11)
    page.insert_text((72, 200), "Concealed words", fontsize=11, oc=layered.add_ocg("off", on=False))
    layered.add_ocg("on", on=True)
    (rawDir / file_name(820)).write_bytes(layered.tobytes(garbage=3, deflate=True, no_new_id=True))
    layered.close()
    build_manifest(tmp_path / "raw", tmp_path / "manifest.csv")
    config = project_for(tmp_path / "p", tmp_path / "raw", tmp_path / "manifest.csv")
    run_all(config, LAYER1[:2])
    pages = {p["fileId"]: p for p in rows(config, Layer1Read, "pages")}
    words = lambda fileId: [w["text"] for w in rows(config, Layer1Read, "words", fileId=fileId)]
    for fileId in (810, 811):
        assert (pages[fileId]["textPaintsPartlyOutside"], pages[fileId]["textPaintsOutside"]) == (1, 2)
        assert words(fileId)[0] == "Inside" and "Right" not in words(fileId) and "Below" not in words(fileId)
        assert "Straddle" not in words(fileId) and len(words(fileId)) == 2                    # the word at the edge is cut
    assert (pages[812]["textPaintsPartlyOutside"], pages[812]["textPaintsOutside"]) == (0, 3)
    assert words(812) == ["Inside"]
    assert (pages[820]["textPaintsPartlyOutside"], pages[820]["textPaintsOutside"]) == (0, 0)
    meta = {m["fileId"]: m for m in rows(config, Layer1Read, "fileMetadata")}
    assert (meta[810]["layerCount"], meta[810]["layersOffCount"]) == (0, 0)
    assert (meta[820]["layerCount"], meta[820]["layersOffCount"]) == (2, 1)
    assert words(820) == ["Shown", "words"]                                                   # the layer that is off is not read


def test_a_threshold_change_never_rereads_the_pdfs(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1)
    run_all(config)
    changed = project_for(tmp_path / "p", *release1, layer1Derive=dict(DERIVE_SETTINGS, hasTextMinChars=60))
    again = run_stage(Layer1Read(), changed, out=QUIET)
    assert again["parts"] == {} and len(again["partsFromEarlierRuns"]) == again["outputs"]["pages"]["partCount"]
    with pytest.raises(RunnerError, match="append-only"):                # same version, other settings
        run_stage(Layer1Derive(), changed, out=QUIET)
    for name in ("stamps", "pageTextMeasures", "pageObjectMeasures"):    # a new version beside the old one
        path = changed.schemasDir / f"{name}.yaml"
        path.write_text(path.read_text(encoding="utf-8").replace("schemaVersion: 1", "schemaVersion: 2"), encoding="utf-8")
    assert run_stage(Layer1Derive(), changed, out=QUIET)["exitCode"] == 0
    newer = table_base(changed, Layer1Derive(), "pageTextMeasures", load_schema("pageTextMeasures", changed.schemasDir))
    assert newer.parent.name == "v2" and (newer.parent.parent / "v1").is_dir()
    scan = [r for r in ssio.read_table_dir(newer).to_pylist() if r["fileId"] == 101][0]
    assert (scan["charCount"], scan["hasText"]) == (55, False)


# ------------------------------------------------------------------ protected pages

def all_pages(config):
    return [{"dataSet": p["dataSet"], "fileId": p["fileId"], "pageNo": p["pageNo"]} for p in rows(config, Layer1Read, "pages")]


def test_protected_list_and_the_gate(built):
    config, _ = built
    listed = rows(config, ProtectedPages, "protectedPages")
    assert [(r["dataSet"], r["fileId"], r["pageNo"], r["reason"], r["definitionVersion"]) for r in listed] == \
        [("Data_Set_01", 102, 1, "noText", 0)]                           # an image and no usable text
    sample = all_pages(config) + [{"dataSet": "Data_Set_01", "fileId": 999, "pageNo": 1}]      # 999 was never read
    kept = gate.exclude_protected(config, sample)
    assert len(kept) == READABLE_PAGES - 1 and kept == [r for r in sample if r["fileId"] not in (102, 999)]
    # standing test: no protected page reaches a sample
    assert not [r for r in kept if (r["dataSet"], r["fileId"], r["pageNo"]) == ("Data_Set_01", 102, 1)]
    gate.assert_no_protected(config, kept)
    with pytest.raises(gate.ProtectedListError, match="1 of"):
        gate.assert_no_protected(config, kept + [{"dataSet": "Data_Set_01", "fileId": 102, "pageNo": 1}])
    with pytest.raises(gate.ProtectedListError):                         # an unknown page is treated as protected
        gate.assert_no_protected(config, [{"dataSet": "Data_Set_09", "fileId": 5, "pageNo": 1}])
    assert gate.protected_files(config).to_pylist() == [{"dataSet": "Data_Set_01", "fileId": 102, "protectedPageCount": 1}]
    files = [{"dataSet": "Data_Set_01", "fileId": 101}, {"dataSet": "Data_Set_01", "fileId": 102}]
    assert gate.exclude_protected_files(config, files) == files[:1]
    assert gate.exclude_protected(config, []) == []


def test_thresholds_widen_the_list(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1,
                         protectedPages={"definitionVersion": 0, "minWordBoxCoverage": 0.006, "minAlphaWordShare": 0.5})
    run_all(config)
    listed = {(r["fileId"], r["reason"]) for r in rows(config, ProtectedPages, "protectedPages")}
    # 103 is a photograph with OCR noise: little text, and none of it words. 202 has little text too, but it is
    # all words, so it is not listed: both thresholds must hold. 105, 107, 203 have no image.
    assert listed == {(102, "noText"), (103, "lowText")}
    one_sided = project_for(tmp_path / "q", *release1,
                            protectedPages={"definitionVersion": 0, "minWordBoxCoverage": 0.006, "minAlphaWordShare": None})
    run_all(one_sided)
    assert {(r["fileId"], r["reason"]) for r in rows(one_sided, ProtectedPages, "protectedPages")} == {
        (102, "noText"), (103, "lowText"), (202, "lowText")}


def test_gate_fails_closed(tmp_path, release1):
    config = project_for(tmp_path / "p", *release1)
    run_all(config, LAYER1[:3])                                          # no protected-pages run yet
    page = [{"dataSet": "Data_Set_01", "fileId": 101, "pageNo": 1}]
    with pytest.raises(gate.ProtectedListError, match="not been built"):
        gate.exclude_protected(config, page)
    with pytest.raises(PageRefused):
        PageImageReader(config, Caller.LOCAL_TOOL).page_image("Data_Set_01", 101, 1)
    run_stage(ProtectedPages(), config, out=QUIET)
    assert gate.exclude_protected(config, page) == page
    # The settings change after the list was built: the list is out of date and nothing may be shown.
    stale = project_for(tmp_path / "p", *release1,
                        protectedPages={"definitionVersion": 0, "minWordBoxCoverage": 0.5, "minAlphaWordShare": None})
    with pytest.raises(gate.ProtectedListError, match="older than"):
        gate.exclude_protected(stale, page)


# ------------------------------------------------------------------ the shared page-image function

def test_page_image_function(built):
    config, _ = built
    program = PageImageReader(config, Caller.PROGRAM)
    tool = PageImageReader(config, Caller.LOCAL_TOOL)
    inside = lambda image, x, y: image.samples[int(y * 96 / 72) * image.width + int(x * 96 / 72)]
    plain = program.page_image("Data_Set_01", 101, 1)                     # always rendered: the page as displayed
    assert (plain.method, plain.width, plain.height, len(plain.samples)) == ("rendered", 816, 1056, 816 * 1056)
    assert inside(plain, 200, 150) == 200                                 # the fixture image is one flat gray
    assert min(plain.samples[int(765 * 96 / 72) * 816:int(772 * 96 / 72) * 816]) < 100      # the stamp is drawn
    # 201 has a dark box drawn over the image: the box is in the result, not the pixels under it.
    rendered = program.page_image("Data_Set_02", 201, 1)
    assert inside(rendered, 200, 210) < 30 and inside(rendered, 200, 150) > 150
    turned = program.page_image("Data_Set_01", 104, 1)                    # rotated: as displayed
    assert (turned.method, turned.width, turned.height) == ("rendered", 1056, 816)
    assert program.may_show("Data_Set_01", 101, 1) and not program.may_show("Data_Set_01", 102, 1)
    with pytest.raises(PageRefused):                                      # protected
        program.page_image("Data_Set_01", 102, 1)
    with pytest.raises(PageRefused):                                      # never read
        program.page_image("Data_Set_01", 999, 1)
    assert tool.page_image("Data_Set_01", 102, 1).method == "rendered"    # a local non-agentic tool may read it
    with pytest.raises(TypeError):
        PageImageReader(config, "anyone")
    assert not hasattr(program, "save") and not hasattr(plain, "save")
    program.close()
    tool.close()


# ------------------------------------------------------------------ failures are recorded, not fatal

def test_file_and_page_failures(tmp_path, release1, monkeypatch):
    rawCopy = tmp_path / "raw"
    shutil.copytree(release1[0], rawCopy)
    before = snapshot(release1[0])
    (rawCopy / "Data_Set_03" / file_name(300)).unlink()                            # gone since the manifest
    shutil.copyfile(rawCopy / "Data_Set_01" / file_name(102), rawCopy / "Data_Set_03" / file_name(302))   # other bytes
    locked = pymupdf.open()
    locked.new_page().insert_text((72, 100), "locked")
    locked.save(rawCopy / "Data_Set_02" / file_name(203), encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="secret", owner_pw="owner")
    locked.close()
    real = layer1_read.read_page

    def flaky(doc, fileId, pageNo, *args, **kwargs):
        if (fileId, pageNo) == (105, 2):
            raise RuntimeError("synthetic failure on one page")
        return real(doc, fileId, pageNo, *args, **kwargs)
    monkeypatch.setattr(layer1_read, "read_page", flaky)

    config = project_for(tmp_path / "p", rawCopy, release1[1])
    records = run_all(config)
    read = records["layer1Read"]
    errors = rows(config, Layer1Read, "layer1ReadErrors")
    assert [(e["dataSet"], e["fileId"], e["pageNo"], e["errorType"]) for e in errors] == [
        ("Data_Set_01", 105, 2, "RuntimeError"), ("Data_Set_02", 203, 0, "PasswordRequired"),
        ("Data_Set_03", 300, 0, "FileNotFoundError")]
    assert all(e["errorText"] and e["fileName"] == file_name(e["fileId"]) for e in errors)
    assert read["errorCount"] == 3 and read["exitCode"] == 0                       # under the 50% test limit
    metadata = {(m["dataSet"], m["fileId"]): m for m in rows(config, Layer1Read, "fileMetadata")}
    # standing test: every planned file is opened or has a whole-file error row, never both
    failed = {(e["dataSet"], e["fileId"]) for e in errors if e["pageNo"] == 0}
    assert len(metadata) + len(failed) == READABLE_FILES == read["unitCount"] and not failed & set(metadata)
    swapped = metadata[("Data_Set_03", 302)]
    assert (swapped["sha256Matches"], swapped["sizeMatches"]) == (False, False) and swapped["pageCountRead"] == 1
    # The page that failed keeps its row, with nulls; the file's other page is intact.
    pages = rows(config, Layer1Read, "pages", dataSet="Data_Set_01", fileId=105)
    assert [(p["pageNo"], p["readError"], p["pageWidth"]) for p in pages] == [(1, None, PAGE_W), (2, "RuntimeError", None)]
    assert not rows(config, Layer1Read, "pageText", dataSet="Data_Set_01", fileId=105, pageNo=2)
    measure = one(config, Layer1Derive, "pageTextMeasures", dataSet="Data_Set_01", fileId=105, pageNo=2)
    assert (measure["wordCount"], measure["hasText"]) == (None, None)
    assert one(config, Layer1Derive, "pageObjectMeasures", dataSet="Data_Set_01", fileId=105, pageNo=2)["largestImageCoverage"] is None
    # A page that could not be read is protected: what it holds is unknown.
    listed = {(r["fileId"], r["pageNo"]): r["reason"] for r in rows(config, ProtectedPages, "protectedPages")}
    assert listed[(105, 2)] == "readError" and listed[(302, 1)] == "noText" and (300, 1) not in listed
    assert snapshot(release1[0]) == before                                         # nothing wrote under the raw release
    strict = project_for(tmp_path / "strict", rawCopy, release1[1], layer1MaxErrorRate=0.0)
    run_stage(Layer0Files(), strict, out=QUIET)
    assert run_stage(Layer1Read(), strict, out=QUIET)["exitCode"] == 1


# ------------------------------------------------------------------ determinism and the report

def test_parallel_run_and_check_give_the_same_content_hashes(tmp_path, release1, built):
    reference = built[1]
    config = project_for(tmp_path / "parallel", *release1, workers=2)
    records = run_all(config)
    for name in ("layer1Read", "layer1Derive", "protectedPages"):
        assert {t: v["contentHash"] for t, v in records[name]["outputs"].items()} == \
               {t: v["contentHash"] for t, v in reference[name]["outputs"].items()}
    for stage in LAYER1[1:]:
        assert run_stage(stage(), config, check=True, out=QUIET)["exitCode"] == 0


def test_summary_matches_a_hand_count(built):
    config, _ = built
    text = render_summary(config)
    text.encode("ascii")
    for word in ("scanned", "appear", "Visible body", "example.org"):          # no text from the pages
        assert word not in text
    expected = [
        # set: readable, included, opened, not opened, sha differs, size differs, page count differs, page errors
        "| Data_Set_01 | 7 | 6 | 7 | 0 | 0 | 0 | 0 | 0 |",
        "| Total | 13 | 12 | 13 | 0 | 0 | 0 | 0 | 0 |",
        # set: pages, in included files, unread, rotated, crop, no words besides stamp, hasText false, word rows, share
        "| Data_Set_01 | 8 | 7 | 0 | 2 | 0 | 1 | 2 | 76 | 25.00% |",
        "| Data_Set_02 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 32 | 0.00% |",
        "| Data_Set_03 | 3 | 3 | 0 | 0 | 0 | 0 | 0 | 48 | 0.00% |",
        "| Total | 14 | 13 | 0 | 2 | 0 | 1 | 2 | 156 | 14.29% |",
        # set: visible, hidden, share, visible in stamp words, visible in other words, share, pages with other visible text
        "| Data_Set_01 | 146 | 196 | 42.69% | 72 | 74 | 49.32% | 3 |",
        "| Data_Set_03 | 62 | 165 | 27.31% | 36 | 26 | 58.06% | 1 |",
        # set: pages read, stamp found, matches, does not match, none, hidden only, more than one candidate
        "| Data_Set_01 | 8 | 6 | 5 | 1 | 2 | 0 | 0 |",
        "| Data_Set_02 | 3 | 3 | 3 | 0 | 0 | 0 | 1 |",
        "| Data_Set_01 | noText | 1 | 1 |",
        "| Data_Set_02 | 0 to 249 (dark) | 1 | 0 | 1 |",
        "| numberingArtifact | 1 | 193 |",          # 108 to 300 in set 01, beside the excluded copy of 301
        "| betweenSets | 2 | 189 |",                # 108 to 200, and 204 to 299
        # set: files with one, two, three, more end-of-file markers; laid out for fast web viewing
        "| Data_Set_01 | 7 | 0 | 0 | 0 | 0 |",
        # the dark box of file 201 lies over the image and is drawn after it
        "| Data_Set_02 | overlapping the image | no | yes | 1 |",
        "| Data_Set_03 | the whole page | no | no | 3 |",
        # 103 (noise) is the one page in set 01 with text and a word share under 0.1
        "| Data_Set_01 | 4 | 0 (0.00%) | 4 (100.00%) | 4 (100.00%) | 1 (25.00%) | 1 (25.00%) | 1 (25.00%) | 1 (25.00%) | 4 (100.00%) |",
        "- 5. Rows in chars: 851; characters the text runs report: 851. PASS",
        "- 5. Files with rows in pdfObjects: 13 of 13 opened. PASS",
        "- 1. Files planned: 13; opened: 13; could not be opened: 0; in both: 0. PASS",
        "- 2. Rows in pages: 14; pages the opened files report: 14. PASS",
    ]
    for line in expected:
        assert line in text, line
    assert "FINDING" not in text and "PROVISIONAL" in text
    assert layer1_counts(config)[0] == READABLE_PAGES and layer1_counts(config)[2] == 156
