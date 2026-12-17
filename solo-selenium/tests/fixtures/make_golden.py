"""The golden set: three small PDFs assembled byte by byte, and the table hashes they must give.

    python tests/fixtures/make_golden.py OUT_DIR            write the PDFs and a manifest
    python tests/fixtures/make_golden.py --write-hashes     recompute tests/fixtures/golden-hashes.json

Why bytes: these files are written by plain Python, with no PDF library, so they are the
same on every operating system. Running layer 0 and the three layer 1 stages on them must
then give the content hashes recorded in golden-hashes.json on Windows, Linux, and macOS
alike. A difference means the reader gives different numbers on that system, which is
exactly what this test exists to catch. Regenerate the hashes only when the stages'
logic, schemas, or pinned libraries change on purpose, and say so in the changelog.

Nothing here is real data.
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

HASH_FILE = Path(__file__).resolve().parent / "golden-hashes.json"
MANIFEST_COLUMNS = ["dataset", "filename", "sizeBytes", "sha256", "magicHex", "isPdf", "pages", "firstPageChars", "error"]
IMAGE = (8, 10, bytes((x * 23 + y * 11) % 256 for y in range(10) for x in range(8)))      # width, height, gray pixels

SCAN = b"""1 g 0 0 612 792 re f
q 612 0 0 792 0 0 cm /Im0 Do Q
BT /F1 11 Tf 3 Tr 72 692.25 Td (Golden hidden words on the page) Tj ET
BT /F1 11 Tf 3 Tr 72.37 677.41 Td (a second line: 3 words, 1 number) Tj ET
BT /F1 9 Tf 0 Tr 470 22 Td (EFTA00000001) Tj ET
"""
TURNED = b"""1 g 0 0 612 792 re f
q 612 0 0 792 0 0 cm /Im0 Do Q
BT /F1 11 Tf 3 Tr 72 692.25 Td (Golden hidden words on a turned page) Tj ET
BT /F1 9 Tf 0 Tr 470 22 Td (EFTA00000002) Tj ET
0 g 100.5 500.25 200 20 re f
"""
VISIBLE = b"""BT /F1 11 Tf 0 Tr 72 692 Td (Visible words only, with a stamp below) Tj ET
BT /F1 9 Tf 0 Tr 470 22 Td (EFTA 00000003) Tj ET
"""
SMALL = b"""BT /F1 10.5 Tf 0 Tr 36.125 450.875 Td (A smaller page) Tj 0 -14.3 Td (with two lines and no stamp) Tj ET
"""
# (data set, file number, [(width, height, rotation, content stream, has image), ...])
FILES = [
    ("Data_Set_01", 1, [(612, 792, 0, SCAN, True)]),
    ("Data_Set_01", 2, [(612, 792, 90, TURNED, True)]),
    ("Data_Set_01", 3, [(612, 792, 0, VISIBLE, False), (400, 500, 0, SMALL, False)]),
]


def pdf_bytes(pages):
    """A minimal PDF, one object per line group, with a plain cross-reference table."""
    objects = [None, None, b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>"]
    kids = []
    for width, height, rotation, content, hasImage in pages:
        resources = b"/Font << /F1 3 0 R >>"
        if hasImage:
            w, h, pixels = IMAGE
            objects.append(b"<< /Type /XObject /Subtype /Image /Width %d /Height %d /ColorSpace /DeviceGray "
                           b"/BitsPerComponent 8 /Length %d >>\nstream\n" % (w, h, len(pixels)) + pixels + b"\nendstream")
            resources += b" /XObject << /Im0 %d 0 R >>" % len(objects)
        objects.append(b"<< /Length %d >>\nstream\n" % len(content) + content + b"\nendstream")
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Rotate %d /Resources << %s >> /Contents %d 0 R >>"
                       % (width, height, rotation, resources, len(objects)))
        kids.append(len(objects))
    objects[0] = b"<< /Type /Catalog /Pages 2 0 R >>"
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(b"%d 0 R" % kid for kid in kids), len(kids))
    body = b"%PDF-1.4\n"
    offsets = []
    for number, content in enumerate(objects, start=1):
        offsets.append(len(body))
        body += b"%d 0 obj\n" % number + content + b"\nendobj\n"
    xref = len(body)
    body += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    for offset in offsets:
        body += b"%010d 00000 n \n" % offset
    body += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref)
    return body


def make_golden(outDir):
    """Write the golden PDFs and their manifest under outDir. Returns (rawDir, manifestPath, {file name: sha256})."""
    outDir = Path(outDir)
    rawDir = outDir / "raw"
    rows, digests = [], {}
    for dataSet, number, pages in FILES:
        data = pdf_bytes(pages)
        name = f"EFTA{number:08d}.pdf"
        (rawDir / dataSet).mkdir(parents=True, exist_ok=True)
        (rawDir / dataSet / name).write_bytes(data)
        digests[name] = hashlib.sha256(data).hexdigest()
        rows.append([dataSet, name, len(data), digests[name], data[:8].hex(), 1, len(pages), 0, ""])
    manifestPath = outDir / "manifest.csv"
    with open(manifestPath, "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(MANIFEST_COLUMNS)
        writer.writerows(rows)
    return rawDir, manifestPath, digests


def golden_hashes(workDir):
    """Run layer 0 and the layer 1 stages on the golden set; return what golden-hashes.json holds."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from conftest import write_project
    from solo_selenium.runner import run_stage
    from solo_selenium.stages import Layer0Files, Layer1Derive, Layer1Read, ProtectedPages
    rawDir, manifestPath, digests = make_golden(Path(workDir) / "golden")
    config = write_project(Path(workDir) / "project", rawDir, manifestPath, numberingArtifacts=[], layer0Expected=None)
    tables = {}
    for stage in (Layer0Files, Layer1Read, Layer1Derive, ProtectedPages):
        record = run_stage(stage(), config, out=lambda *args: None)
        for name, output in sorted(record["outputs"].items()):
            tables[name] = {"rows": output["rows"], "contentHash": output["contentHash"]}
    return {"files": digests, "tables": tables}


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--write-hashes":
        import tempfile
        with tempfile.TemporaryDirectory() as workDir:
            content = golden_hashes(workDir)
        HASH_FILE.write_bytes((json.dumps(content, indent=2, sort_keys=True) + "\n").encode("utf-8"))
        print(f"Wrote {HASH_FILE}")
    elif len(sys.argv) == 2:
        raw, manifest, _ = make_golden(sys.argv[1])
        print(f"Golden PDFs: {raw}\nManifest: {manifest}")
    else:
        sys.exit(__doc__)
