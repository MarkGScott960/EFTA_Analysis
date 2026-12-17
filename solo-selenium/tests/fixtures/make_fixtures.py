"""Generate a small synthetic copy of the release for tests. Nothing here is real data.

    python tests/fixtures/make_fixtures.py OUT_DIR

Writes OUT_DIR/raw/Data_Set_NN/EFTAnnnnnnnn.pdf and OUT_DIR/manifest.csv (the audit
manifest's columns). The files cover: both email header layouts, a quoted message, a
page with no text, a file with an image, a non-PDF with a .pdf name, a zero-page PDF,
a test-copy folder, one number in two sets with the same content and with different
content, a gap, both kinds of overlap, a numbering jump, and numbers between sets.
Every name and address in the text is invented.
"""
import csv
import hashlib
import shutil
import sys
from pathlib import Path

import pymupdf

LAYOUT_SAME_LINE = [
    "From: Alex Example <alex@example.org>",
    "To: Blake Sample <blake@example.org>",
    "Sent: Monday, March 3, 2014 10:15 AM",
    "Subject: Lunch on Friday",
    "",
    "Blake, does noon on Friday still work for you?",
    "Alex",
]
LAYOUT_SPLIT_LINE = [
    "From:", "Casey Placeholder", "Sent:", "3/4/2014 9:02:11 AM", "To:", "Dana Madeup",
    "Subject:", "RE: Lunch on Friday", "", "Noon works. See you then.",
]
QUOTED_MESSAGE = [
    "From: Blake Sample <blake@example.org>",
    "To: Alex Example <alex@example.org>",
    "Date: Tue, 4 Mar 2014 08:30:00 -0500",
    "Subject: Re: Lunch on Friday",
    "",
    "Friday is fine.",
    "",
    "On Mon, Mar 3, 2014 at 10:15 AM, Alex Example <alex@example.org> wrote:",
    "> Blake, does noon on Friday still work for you?",
]
PLAIN = ["Synthetic page for tests.", "It has a few words and nothing else."]
OTHER = ["A different synthetic page.", "Same number, different content."]

# (dataSet, fileId, kind, pages); kind picks the content.
FILES = [
    ("Data_Set_01", 1, "plain", 1), ("Data_Set_01", 2, "plain", 2), ("Data_Set_01", 4, "plain", 1),
    ("Data_Set_01", 7, "noText", 1), ("Data_Set_01", 8, "image", 1),
    ("Data_Set_02", 11, "sameLine", 3), ("Data_Set_02", 12, "plain", 1), ("Data_Set_02", 13, "plain", 1),
    ("Data_Set_02", 14, "splitLine", 2), ("Data_Set_02", 16, "html", 0), ("Data_Set_02", 17, "plain", 1),
    ("Data_Set_02", 18, "zeroPages", 0), ("Data_Set_02", 19, "quoted", 1), ("Data_Set_02", 20, "plain", 3),
    ("Data_Set_02", 22, "plain", 1), ("Data_Set_02", 23, "plain", 1),
    ("Data_Set_03", 24, "plain", 2), ("Data_Set_03", 26, "plain", 1), ("Data_Set_03", 27, "plain", 1),
    ("Data_Set_04", 17, "other", 1), ("Data_Set_04", 30, "plain", 1), ("Data_Set_04", 31, "plain", 1),
    ("Data_Set_04", 50, "plain", 1), ("Data_Set_04", 51, "plain", 1),
]
# (source set, fileId, target set): byte-for-byte copies.
COPIES = [("Data_Set_01", 1, "Data_Set_00"), ("Data_Set_01", 4, "Data_Set_00"),
          ("Data_Set_03", 26, "Data_Set_04")]
TEXT_BY_KIND = {"plain": PLAIN, "other": OTHER, "sameLine": LAYOUT_SAME_LINE,
                "splitLine": LAYOUT_SPLIT_LINE, "quoted": QUOTED_MESSAGE}
MANIFEST_COLUMNS = ["dataset", "filename", "sizeBytes", "sha256", "magicHex", "isPdf", "pages",
                    "firstPageChars", "error"]


def file_name(fileId):
    return f"EFTA{fileId:08d}.pdf"


def zero_page_pdf():
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [] /Count 0 >>"]
    body = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + content + b"\nendobj\n"
    xref = len(body)
    body += b"xref\n0 3\n0000000000 65535 f \n"
    for offset in offsets:
        body += b"%010d 00000 n \n" % offset
    body += b"trailer\n<< /Size 3 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % xref
    return body


def write_pdf(path, fileId, kind, pages):
    doc = pymupdf.open()
    for index in range(pages):
        page = doc.new_page(width=612, height=792)
        if kind in ("noText", "image"):
            pixmap = pymupdf.Pixmap(pymupdf.csGRAY, pymupdf.IRect(0, 0, 120, 160), False)
            pixmap.clear_with(180)
            page.insert_image(page.rect, pixmap=pixmap)
        if kind != "noText":
            lines = TEXT_BY_KIND.get(kind, PLAIN) if index == 0 else [f"Continuation page {index + 1}."]
            y = 72
            for line in lines:
                if line:
                    page.insert_text((72, y), line, fontsize=11)
                y += 15
            page.insert_text((470, 770), f"EFTA{fileId + index:08d}", fontsize=9)
    doc.save(path, garbage=3, deflate=True, no_new_id=True)
    doc.close()


def build_manifest(rawDir, manifestPath):
    rows = []
    for folder in sorted(p for p in rawDir.iterdir() if p.is_dir()):
        for path in sorted(folder.glob("*.pdf")):
            data = path.read_bytes()
            isPdf = data.lstrip()[:4] == b"%PDF" and data[:4] == b"%PDF"
            pages, chars = -1, 0
            if isPdf:
                with pymupdf.open(path) as doc:
                    pages = doc.page_count
                    chars = len(doc[0].get_text()) if pages else 0
            rows.append([folder.name, path.name, len(data), hashlib.sha256(data).hexdigest(),
                         data[:8].hex(), int(isPdf), pages, chars, ""])
    with open(manifestPath, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(MANIFEST_COLUMNS)
        writer.writerows(rows)
    return len(rows)


def make_fixtures(outDir):
    """Create the synthetic release under outDir. Returns (rawDir, manifestPath)."""
    outDir = Path(outDir)
    rawDir = outDir / "raw"
    for dataSet, fileId, kind, pages in FILES:
        folder = rawDir / dataSet
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / file_name(fileId)
        if kind == "html":
            path.write_bytes(b"\n<!DOCTYPE html><html><body>Not a PDF.</body></html>\n")
        elif kind == "zeroPages":
            path.write_bytes(zero_page_pdf())
        else:
            write_pdf(path, fileId, kind, pages)
    for sourceSet, fileId, targetSet in COPIES:
        (rawDir / targetSet).mkdir(parents=True, exist_ok=True)
        shutil.copyfile(rawDir / sourceSet / file_name(fileId), rawDir / targetSet / file_name(fileId))
    manifestPath = outDir / "manifest.csv"
    build_manifest(rawDir, manifestPath)
    return rawDir, manifestPath


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    raw, manifest = make_fixtures(sys.argv[1])
    print(f"Synthetic release: {raw}\nManifest: {manifest}")
