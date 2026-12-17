"""Synthetic release for the layer 1 tests. Nothing here is real data.

    python tests/fixtures/make_layer1_fixtures.py OUT_DIR

The files imitate the structure the pilots found in the release, and the departures from
it that layer 1 has to record:

  Data_Set_01  101  a "scan": background fill, page image, hidden text, visible stamp
               102  a "photograph": fill, image, visible stamp, no hidden text
               103  a photograph whose hidden text is OCR noise (over 20 characters, no words)
               104  the scan of 101 on a page rotated 90 degrees
               105  two pages of different sizes, visible text only; page 1 carries the wrong
                    stamp number and page 2 none
               107  visible text, an annotation, and a link on a page rotated 90 degrees
               301  a byte-for-byte copy of Data_Set_03/301 (excluded in layer 0, still read)
  Data_Set_02  201  a scan with a dark box drawn over the image, an annotation, and a link
               202  two images on one page; the stamp is there twice, hidden and visible
               203  no image; the stamp is split over two words
               204  an HTML file with a .pdf name (not readable; never opened)
  Data_Set_03  300, 301, 302  plain scans; 302 also has visible body text
  Data_Set_00  101  a test copy

Every name and number in the text is invented.
"""
import shutil
import sys
from pathlib import Path

import pymupdf

from make_fixtures import build_manifest, file_name

HIDDEN = ["Hidden words from the scanned page", "appear here on two lines of text"]
NOISE = ["x7 ;;1 |l| 0O0 q9 #@ 5%5 l1I ~~ 3x 77 ;: z9"]
LETTER = (612, 792)
STAMP_AT = (470, 770)
HIDDEN_AT = (72, 100)
DARK_BOX = (100, 200, 300, 220)
HIGHLIGHT = (72, 300, 200, 320)
LINK = (72, 400, 200, 420)


def stamp(page, number, at=STAMP_AT, visible=True):
    page.insert_text(at, f"EFTA{number:08d}", fontsize=9, render_mode=0 if visible else 3)


def scan(page, hidden=HIDDEN, gray=200):
    """Background fill, a page-size image, and hidden text: the standard page of the release."""
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 82, 106), False)
    pixmap.clear_with(gray)
    page.insert_image(page.rect, pixmap=pixmap, keep_proportion=False)
    y = HIDDEN_AT[1]
    for line in hidden:
        page.insert_text((HIDDEN_AT[0], y), line, fontsize=11, render_mode=3)
        y += 15


def build(kind, fileId):
    doc = pymupdf.open()
    page = doc.new_page(width=LETTER[0], height=LETTER[1])
    if kind == "scan":
        scan(page)
        stamp(page, fileId)
    elif kind == "photo":
        scan(page, hidden=[])
        stamp(page, fileId)
    elif kind == "noise":
        scan(page, hidden=NOISE)
        stamp(page, fileId)
    elif kind == "rotated":
        scan(page)
        stamp(page, fileId)
        page.set_rotation(90)
    elif kind == "mixed":
        page.insert_text((72, 100), "Visible text on a page without an image", fontsize=11)
        stamp(page, 999)
        second = doc.new_page(width=500, height=700)
        second.insert_text((72, 100), "Second page of another size", fontsize=11)
    elif kind == "rotatedMarks":
        page.insert_text((72, 100), "Marks on a rotated page", fontsize=11)
        page.add_highlight_annot(pymupdf.Rect(*HIGHLIGHT))
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(*LINK), "uri": "https://example.org"})
        page.set_rotation(90)
    elif kind == "overlay":
        scan(page)
        stamp(page, fileId)
        page.draw_rect(pymupdf.Rect(*DARK_BOX), color=None, fill=(0, 0, 0))
        page.add_highlight_annot(pymupdf.Rect(*HIGHLIGHT))
        page.insert_link({"kind": pymupdf.LINK_URI, "from": pymupdf.Rect(*LINK), "uri": "https://example.org"})
    elif kind == "twoImages":
        page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
        for gray, box in ((200, (0, 0, 306, 792)), (120, (306, 0, 612, 792))):
            pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 41, 106), False)
            pixmap.clear_with(gray)
            page.insert_image(pymupdf.Rect(*box), pixmap=pixmap, keep_proportion=False)
        page.insert_text(HIDDEN_AT, HIDDEN[0], fontsize=11, render_mode=3)
        stamp(page, fileId, at=(470, 768), visible=False)
        stamp(page, fileId)
    elif kind == "splitStamp":
        page.insert_text((72, 100), "A page of visible text and no image", fontsize=11)
        page.insert_text(STAMP_AT, f"EFTA {fileId:08d}", fontsize=9)
    elif kind == "scanWithBody":
        scan(page)
        page.insert_text((72, 500), "Visible body text over the scan", fontsize=11)
        stamp(page, fileId)
    data = doc.tobytes(garbage=3, deflate=True, no_new_id=True)
    doc.close()
    return data


FILES = [
    ("Data_Set_01", 101, "scan"), ("Data_Set_01", 102, "photo"), ("Data_Set_01", 103, "noise"),
    ("Data_Set_01", 104, "rotated"), ("Data_Set_01", 105, "mixed"), ("Data_Set_01", 107, "rotatedMarks"),
    ("Data_Set_02", 201, "overlay"), ("Data_Set_02", 202, "twoImages"), ("Data_Set_02", 203, "splitStamp"),
    ("Data_Set_02", 204, "html"),
    ("Data_Set_03", 300, "scan"), ("Data_Set_03", 301, "scan"), ("Data_Set_03", 302, "scanWithBody"),
]
COPIES = [("Data_Set_01", 101, "Data_Set_00"), ("Data_Set_03", 301, "Data_Set_01")]
READABLE_FILES = 13         # 12 PDFs in sets 01 to 03, plus the copy of 301 in set 01
READABLE_PAGES = 14         # one page each, two in 105


def make_layer1_fixtures(outDir):
    """Create the synthetic release under outDir. Returns (rawDir, manifestPath)."""
    outDir = Path(outDir)
    rawDir = outDir / "raw"
    for dataSet, fileId, kind in FILES:
        folder = rawDir / dataSet
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / file_name(fileId)
        path.write_bytes(b"\n<!DOCTYPE html><html><body>Not a PDF.</body></html>\n" if kind == "html"
                         else build(kind, fileId))
    for sourceSet, fileId, targetSet in COPIES:
        (rawDir / targetSet).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(rawDir / sourceSet / file_name(fileId), rawDir / targetSet / file_name(fileId))
    manifestPath = outDir / "manifest.csv"
    build_manifest(rawDir, manifestPath)
    return rawDir, manifestPath


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    raw, manifest = make_layer1_fixtures(sys.argv[1])
    print(f"Synthetic release: {raw}\nManifest: {manifest}")
