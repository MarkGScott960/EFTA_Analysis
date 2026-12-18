"""Layer 1, read stage: one pass over the PDFs, recording what each PDF itself offers.

Reads every readable PDF outside the test folders (included or not; `included` is applied
when the tables are queried) and writes, per part:

    fileMetadata   one row per file opened, with the SHA-256 of the bytes as read
    pdfObjects     one row per object of the PDF: its description, and its stream unless it is a picture
    pages          one row per page, as read
    pageText       the page's text, per text source
    spans          one row per text run: font, size, color, visibility
    words          one row per word, with its box, visibility, and font size
    chars          one row per character, with its box
    images         one row per image object a page refers to (hashed, never decoded)
    imagePaints    one row per time an image is painted, with the box it fills
    drawings       one row per vector drawing
    drawingItems   one row per segment of a drawing, with its points
    annotations    one row per annotation, form field, or link

Together these hold everything the PDF offers except the pixels of its images: with the image
streams from a copy of the DOJ file, the rows of pdfObjects are enough to write the PDF again.

Nothing here is a judgment. Thresholds, the stamp, and the protected-page list are
computed later from these tables by stages that open no PDF (layer1_derive, protected_pages).

Positions are whole numbers in hundredths of a PDF point on the page as displayed. The
reader reports text, drawings, paint boxes, and annotations on the page before rotation,
and links on the page as displayed; this stage puts all of them on the displayed page.

No page is rendered and no image is decoded. Nothing read here leaves data/.
"""
import collections
import hashlib
import itertools
import math
import re
import sys
import time

import pyarrow as pa

from .. import io as ssio
from ..ids import expected_efta_number
from ..register import register_hash, require_text_source
from ..runner import Part, PartResult, Stage, StageStop, latest_complete_record
from ..schemas import arrow_schema, load_schema

TEXT_SOURCE = "dojLayer"
READER = "pymupdf"
TEXTPAGE_FLAGS = 195            # pymupdf.TEXTFLAGS_WORDS in 1.28: ligatures and white space kept, clipped to the page
REGISTER_SETTINGS = f"textpageFlags={TEXTPAGE_FLAGS}"
CHAR_FILLED, CHAR_STROKED = 16, 32      # MuPDF character flags: the glyph is filled, is stroked
PAINT_ORDER_STEPS = 24
ITEM_KINDS_SHOWN = 8
ERROR_TEXT_LIMIT = 500
EOF_MARKER = b"%%EOF"
HEX_ID_RE = re.compile(r"<([0-9A-Fa-f]*)>")
READ_TABLES = ("fileMetadata", "pdfObjects", "pages", "pageText", "spans", "words", "chars", "images",
               "imagePaints", "drawings", "drawingItems", "annotations")
FLUSH_ROWS = {"words": 200_000, "chars": 200_000, "spans": 200_000, "pdfObjects": 5_000}
EOF_OFFSETS_KEPT = 50
BOX_TOLERANCE = 1               # hundredths of a point: boxes closer than this are the same box
LAYER1_KEYS = ("pagesPerPart", "storeWordFontSize", "storeChars", "storePdfObjects")
WITHHELD_KINDS = ("image", "embeddedFile", "internal")
USED_FILE_COLUMNS = ("dataSet", "fileId", "fileName", "sizeBytes", "sha256", "pageCount", "isPdf")

# One planned read: pages pageFrom..pageTo of a file. toEnd: also read any pages past pageTo
# (when the file has more pages than layer 0 lists). isFirst: this range starts the file, so it
# writes the fileMetadata row.
FileRange = collections.namedtuple(
    "FileRange", "fileName fileId sha256 sizeBytes pageCount pageFrom pageTo toEnd isFirst")


def hundredths(value):
    """A length in points as a whole number of hundredths, halves rounded up."""
    return int(math.floor(value * 100.0 + 0.5))


def thousandths(value):
    return int(math.floor(value * 1000.0 + 0.5))


def luminance_thousandths(color):
    """Brightness of a PDF color (gray, RGB, or CMYK) in thousandths; None when there is no color."""
    if not color:
        return None
    if len(color) == 1:
        value = float(color[0])
    elif len(color) == 3:
        value = 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
    elif len(color) == 4:
        value = 1.0 - min(1.0, 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2] + color[3])
    else:
        return None
    return thousandths(min(1.0, max(0.0, value)))


def hash_file(path, chunkBytes=1 << 20):
    """Return (sha256 hex, size in bytes, byte positions of the %%EOF markers) from one pass over the file."""
    digest = hashlib.sha256()
    size = 0
    offsets = []
    tail = b""
    keep = len(EOF_MARKER) - 1          # too short to hold a whole marker, so none is counted twice
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(chunkBytes)
            if not chunk:
                break
            window = tail + chunk
            start = size - len(tail)
            found = window.find(EOF_MARKER)
            while found != -1:
                offsets.append(start + found)
                found = window.find(EOF_MARKER, found + 1)
            digest.update(chunk)
            size += len(chunk)
            tail = window[-keep:]
    return digest.hexdigest(), size, offsets


def peak_memory_mb():
    """Peak memory of this process in megabytes, or None where it cannot be read."""
    try:
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            class Counters(ctypes.Structure):
                _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD),
                            ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                            ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
            kernel32 = ctypes.WinDLL("kernel32")
            psapi = ctypes.WinDLL("psapi")
            kernel32.GetCurrentProcess.restype = wintypes.HANDLE
            psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD]
            psapi.GetProcessMemoryInfo.restype = wintypes.BOOL
            counters = Counters()
            counters.cb = ctypes.sizeof(Counters)
            if not psapi.GetProcessMemoryInfo(kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
                return None
            return counters.PeakWorkingSetSize / 1e6
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / 1e6 if sys.platform == "darwin" else peak / 1e3
    except Exception:
        return None


def make_boxer(page):
    """Return f(x0, y0, x1, y1) -> box in hundredths on the displayed page, from a box before rotation."""
    if page.rotation == 0:
        return lambda x0, y0, x1, y1: (hundredths(x0), hundredths(y0), hundredths(x1), hundredths(y1))
    a, b, c, d, e, f = tuple(page.rotation_matrix)

    def boxer(x0, y0, x1, y1):
        xa, ya = a * x0 + c * y0 + e, b * x0 + d * y0 + f
        xb, yb = a * x1 + c * y1 + e, b * x1 + d * y1 + f
        return (hundredths(min(xa, xb)), hundredths(min(ya, yb)), hundredths(max(xa, xb)), hundredths(max(ya, yb)))
    return boxer


def make_pointer(page):
    """Return (point, vector): a point before rotation -> hundredths on the displayed page, and the
    same for a direction (thousandths, no shift)."""
    if page.rotation == 0:
        return (lambda x, y: (hundredths(x), hundredths(y))), (lambda x, y: (thousandths(x), thousandths(y)))
    a, b, c, d, e, f = tuple(page.rotation_matrix)
    return ((lambda x, y: (hundredths(a * x + c * y + e), hundredths(b * x + d * y + f))),
            (lambda x, y: (thousandths(a * x + c * y), thousandths(b * x + d * y))))


def rgb_int(color):
    """A PDF color as red * 65536 + green * 256 + blue; None when there is no color or it is not RGB or gray."""
    if not color:
        return None
    if len(color) == 1:
        color = (color[0],) * 3
    if len(color) != 3:
        return None
    r, g, b = (min(255, max(0, int(math.floor(v * 255.0 + 0.5)))) for v in color)
    return r * 65536 + g * 256 + b


def span_is_visible(span):
    return bool(span.get("char_flags", 0) & (CHAR_FILLED | CHAR_STROKED)) and span.get("alpha", 255) > 0


def paint_summary(log):
    """(paintOpCount, paintOrder, image paints as [(seq, kind, bbox)]) from the reader's paint log."""
    kinds = [entry[0] for entry in log]
    runs = [kind for kind, _ in itertools.groupby(kinds)]
    order = ">".join(runs[:PAINT_ORDER_STEPS]) + (">more" if len(runs) > PAINT_ORDER_STEPS else "")
    paints = [(seq, entry[0], entry[1]) for seq, entry in enumerate(log)
              if not entry[0].startswith("clip") and ("image" in entry[0] or "imgmask" in entry[0])]
    return len(kinds), order, paints


def text_paints_outside(log, width, height):
    """(partly outside, fully outside): text paint operations whose box leaves the page.

    The reader gives words only for text on the page: a word past the edge is cut and text
    off the page is left out. The paint log still lists every text operation with its box, on
    the page before rotation, so these two counts say whether anything was cut or left out.
    """
    partly = fully = 0
    slack = BOX_TOLERANCE / 100.0
    for entry in log:
        kind, (x0, y0, x1, y1) = entry[0], entry[1]
        if "text" not in kind or kind.startswith("clip") or x1 <= x0 or y1 <= y0:
            continue
        if x1 <= 0 or y1 <= 0 or x0 >= width or y0 >= height:
            fully += 1
        elif x0 < -slack or y0 < -slack or x1 > width + slack or y1 > height + slack:
            partly += 1
    return partly, fully


def crop_columns(media, crop):
    """The crop box against the media box, both as the reader gives them before rotation.

    The reader gives the crop box with y measured down from the top of the media box and x in the
    PDF's own units, so the offset of its top left corner is (crop.x0 - media.x0, crop.y0).
    """
    offsetX, offsetY = hundredths(crop.x0 - media.x0), hundredths(crop.y0)
    cropWidth, cropHeight = hundredths(crop.width), hundredths(crop.height)
    differs = (abs(cropWidth - hundredths(media.width)) > BOX_TOLERANCE
               or abs(cropHeight - hundredths(media.height)) > BOX_TOLERANCE
               or abs(offsetX) > BOX_TOLERANCE or abs(offsetY) > BOX_TOLERANCE)
    return {"mediaX0": hundredths(media.x0), "mediaY0": hundredths(media.y0), "cropOffsetX": offsetX,
            "cropOffsetY": offsetY, "cropWidth": cropWidth, "cropHeight": cropHeight, "cropDiffers": differs}


def blank_to_none(value):
    value = value if isinstance(value, str) else None
    return value if value and value.strip() else None


def _safe(function, convert=lambda value: value):
    try:
        return convert(function())
    except Exception:
        return None


def pdf_object_rows(doc, fileId):
    """One row per object of the PDF in its latest saved state (xref 0 is the trailer).

    A stream is stored decompressed unless it is a picture, an embedded file, or the PDF's own
    packing; those rows carry length and hash only, and their content is never decompressed here.
    """
    rows = []

    def row(xref, text, kind=None, content=None, raw=None):
        rows.append({"fileId": fileId, "xref": xref, "objectText": text, "streamKind": kind,
                     "streamBytes": content, "streamLength": None if content is None else len(content),
                     "rawLength": None if raw is None else len(raw),
                     "rawSha256": None if raw is None else hashlib.sha256(raw).hexdigest()})

    row(0, _safe(lambda: doc.pdf_trailer(compressed=True)))
    for xref in range(1, doc.xref_length()):
        try:
            text = doc.xref_object(xref, compressed=True)
            if not doc.xref_is_stream(xref):
                row(xref, text)
                continue
            key = lambda name: doc.xref_get_key(xref, name)
            objectType, subtype = key("Type")[1], key("Subtype")[1]
            raw = doc.xref_stream_raw(xref) or b""
            if subtype == "/Image" or (key("Width")[0] != "null" and key("Height")[0] != "null"):
                row(xref, text, "image", None, raw)
            elif objectType == "/EmbeddedFile":
                row(xref, text, "embeddedFile", None, raw)
            elif objectType in ("/ObjStm", "/XRef"):
                row(xref, text, "internal", None, raw)
            else:
                try:
                    row(xref, text, "stored", doc.xref_stream(xref) or b"", raw)
                except Exception:
                    row(xref, text, "raw", raw, raw)
        except Exception:
            row(xref, None)
    return rows


def file_metadata_row(doc, item, sha256Read, sizeRead, offsets):
    meta = doc.metadata or {}
    pageCount = doc.page_count
    idText = _safe(lambda: doc.xref_get_key(-1, "ID")[1]) or ""
    ids = [value.lower() for value in HEX_ID_RE.findall(idText)]

    def xmp_bytes():
        xref = doc.xref_xml_metadata()
        return len(doc.xref_stream(xref) or b"") if xref > 0 else 0

    def form_fields():
        value = doc.is_form_pdf
        return int(value) if value else 0

    def layers():
        found = doc.get_ocgs() or {}
        return len(found), sum(1 for layer in found.values() if not layer.get("on", True))

    layerCounts = _safe(layers) or (None, None)
    return {
        "layerCount": layerCounts[0], "layersOffCount": layerCounts[1],
        "fileId": item.fileId, "sha256Read": sha256Read, "sha256Matches": sha256Read == item.sha256,
        "sizeBytesRead": sizeRead, "sizeMatches": sizeRead == item.sizeBytes,
        "pageCountRead": pageCount, "pageCountMatchesManifest": pageCount == item.pageCount,
        "eofMarkerCount": len(offsets), "eofOffsets": ",".join(str(o) for o in offsets[:EOF_OFFSETS_KEPT]),
        "pdfVersion": blank_to_none(meta.get("format")),
        "producer": blank_to_none(meta.get("producer")), "creator": blank_to_none(meta.get("creator")),
        "title": blank_to_none(meta.get("title")), "author": blank_to_none(meta.get("author")),
        "subject": blank_to_none(meta.get("subject")), "keywords": blank_to_none(meta.get("keywords")),
        "creationDate": blank_to_none(meta.get("creationDate")), "modDate": blank_to_none(meta.get("modDate")),
        "isEncrypted": bool(doc.is_encrypted) or meta.get("encryption") is not None,
        "wasRepaired": bool(doc.is_repaired),
        "trailerId0": ids[0] if len(ids) >= 2 else None, "trailerId1": ids[1] if len(ids) >= 2 else None,
        "xmpBytes": _safe(xmp_bytes), "embeddedFileCount": _safe(doc.embfile_count, int),
        "outlineCount": _safe(lambda: len(doc.get_toc(simple=True))), "formFieldCount": _safe(form_fields),
        "xrefLength": _safe(doc.xref_length, int), "isLinearized": _safe(lambda: doc.is_fast_webaccess, bool),
    }


def read_page(doc, fileId, pageNo, imageCache, settings, clock=time.perf_counter):
    """Read one page. Returns ({table: [row dict, ...] or {column: list}}, counts). Raises on a page that cannot be read."""
    counts = collections.Counter()
    page = doc[pageNo - 1]
    boxer = make_boxer(page)
    pointer, vector = make_pointer(page)
    rect = page.rect
    media = page.mediabox
    storeFontSize, storeChars = settings["storeWordFontSize"], settings["storeChars"]

    started = clock()
    textpage = page.get_textpage(flags=TEXTPAGE_FLAGS)
    words = textpage.extractWORDS()
    blocks = textpage.extractRAWDICT().get("blocks", [])
    text = textpage.extractText()
    del textpage
    visibleChars = invisibleChars = 0
    spanRows = []
    charColumns = {name: [] for name in ("fileId", "pageNo", "blockNo", "lineNo", "spanNo", "charNo", "c", "x0", "y0",
                                         "x1", "y1", "originX", "originY", "isSynthetic")}
    runs = {}               # (blockNo, lineNo) -> [(spanNo, bbox, isVisible, size), ...]
    for blockNo, block in enumerate(blocks):
        for lineNo, line in enumerate(block.get("lines", ())):
            dirX, dirY = vector(*line.get("dir", (1.0, 0.0)))
            lineRuns = runs[(blockNo, lineNo)] = []
            for spanNo, span in enumerate(line.get("spans", ())):
                chars = span.get("chars", ())
                spanText = "".join(char["c"] for char in chars)
                visible = span_is_visible(span)
                solid = len("".join(spanText.split()))
                if visible:
                    visibleChars += solid
                else:
                    invisibleChars += solid
                x0, y0, x1, y1 = boxer(*span["bbox"])
                originX, originY = pointer(*span["origin"])
                spanRows.append({
                    "fileId": fileId, "pageNo": pageNo, "blockNo": blockNo, "lineNo": lineNo, "spanNo": spanNo,
                    "text": spanText, "charCount": len(chars), "x0": x0, "y0": y0, "x1": x1, "y1": y1,
                    "originX": originX, "originY": originY, "fontName": span.get("font") or None,
                    "fontSize": hundredths(span["size"]), "fontFlags": span.get("flags"),
                    "charFlags": span.get("char_flags"), "color": span.get("color"), "alpha": span.get("alpha"),
                    "ascender": thousandths(span.get("ascender", 0.0)), "descender": thousandths(span.get("descender", 0.0)),
                    "dirX": dirX, "dirY": dirY, "writingMode": line.get("wmode"), "isVisible": visible})
                lineRuns.append((spanNo, span["bbox"], visible, span["size"]))
                if storeChars:
                    for charNo, char in enumerate(chars):
                        cx0, cy0, cx1, cy1 = boxer(*char["bbox"])
                        ox, oy = pointer(*char["origin"])
                        charColumns["fileId"].append(fileId)
                        charColumns["pageNo"].append(pageNo)
                        charColumns["blockNo"].append(blockNo)
                        charColumns["lineNo"].append(lineNo)
                        charColumns["spanNo"].append(spanNo)
                        charColumns["charNo"].append(charNo)
                        charColumns["c"].append(char["c"])
                        charColumns["x0"].append(cx0)
                        charColumns["y0"].append(cy0)
                        charColumns["x1"].append(cx1)
                        charColumns["y1"].append(cy1)
                        charColumns["originX"].append(ox)
                        charColumns["originY"].append(oy)
                        charColumns["isSynthetic"].append(char.get("synthetic"))
    counts["chars"] += len(charColumns["c"])
    wordRows = []
    for x0, y0, x1, y1, wordText, blockNo, lineNo, wordNo in words:
        lineRuns = runs.get((blockNo, lineNo), ())
        run = None
        if len(lineRuns) == 1:
            run = lineRuns[0]
        elif lineRuns:
            cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
            for candidate in lineRuns:
                sx0, sy0, sx1, sy1 = candidate[1]
                if sx0 <= cx <= sx1 and sy0 <= cy <= sy1:
                    run = candidate
                    break
        if run is None:
            counts["wordsWithoutRun"] += 1
        bx0, by0, bx1, by1 = boxer(x0, y0, x1, y1)
        wordRows.append({
            "fileId": fileId, "pageNo": pageNo, "blockNo": blockNo, "lineNo": lineNo, "wordNo": wordNo,
            "text": wordText, "x0": bx0, "y0": by0, "x1": bx1, "y1": by1,
            "spanNo": None if run is None else run[0], "isVisible": None if run is None else run[2],
            "fontSize": None if (run is None or not storeFontSize) else hundredths(run[3])})
    counts["seconds.text"] += clock() - started

    started = clock()
    paintLog = page.get_bboxlog()
    paintOpCount, paintOrder, imagePaints = paint_summary(paintLog)
    largest = None
    paintRows = []
    for paintNo, (seq, kind, bbox) in enumerate(imagePaints, start=1):
        area = abs((bbox[2] - bbox[0]) * (bbox[3] - bbox[1]))
        if largest is None or area > largest[0]:
            largest = (area, seq, bbox)
        x0, y0, x1, y1 = boxer(*bbox)
        paintRows.append({"fileId": fileId, "pageNo": pageNo, "paintNo": paintNo, "seqNo": seq, "kind": kind,
                          "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    imageBox = boxer(*largest[2]) if largest else (None, None, None, None)

    imageRows = []
    for imageNo, item in enumerate(sorted(page.get_images(full=True), key=lambda it: (it[0], it[7], it[9])), start=1):
        xref, smask, width, height, bitsPerComponent, colorSpace, _, name, encoding, referencer = item[:10]
        if xref not in imageCache:
            raw = doc.xref_stream_raw(xref) or b""          # the stored bytes, still compressed; not decoded
            imageCache[xref] = (hashlib.sha256(raw).hexdigest(), len(raw))
            counts["imageBytesHashed"] += len(raw)
        digest, storedBytes = imageCache[xref]
        imageRows.append({
            "fileId": fileId, "pageNo": pageNo, "imageNo": imageNo, "xref": xref, "name": name,
            "widthPx": width, "heightPx": height, "bitsPerComponent": bitsPerComponent,
            "colorSpace": colorSpace or None, "encoding": encoding or None, "hasMask": smask > 0,
            "viaForm": referencer > 0, "storedBytes": storedBytes, "sha256": digest})

    drawingRows, itemRows = [], []
    for drawingNo, path in enumerate(page.get_drawings(), start=1):
        items = path.get("items") or ()
        kinds = [item[0] for item in items]
        box = path.get("rect")
        x0, y0, x1, y1 = boxer(box.x0, box.y0, box.x1, box.y1) if box is not None else (None, None, None, None)
        fill = luminance_thousandths(path.get("fill"))
        opacity, strokeOpacity, width = path.get("fill_opacity"), path.get("stroke_opacity"), path.get("width")
        drawingRows.append({
            "fileId": fileId, "pageNo": pageNo, "drawingNo": drawingNo, "seqNo": path.get("seqno"),
            "pathType": path.get("type") or None, "itemCount": len(kinds),
            "itemKinds": "+".join(kinds[:ITEM_KINDS_SHOWN]) + ("+more" if len(kinds) > ITEM_KINDS_SHOWN else ""),
            "x0": x0, "y0": y0, "x1": x1, "y1": y1, "fillLuminance": fill,
            "fillOpacity": thousandths(opacity) if (fill is not None and opacity is not None) else None,
            "strokeLuminance": luminance_thousandths(path.get("color")),
            "fillRgb": rgb_int(path.get("fill")), "strokeRgb": rgb_int(path.get("color")),
            "strokeOpacity": None if strokeOpacity is None else thousandths(strokeOpacity),
            "lineWidth": None if width is None else hundredths(width),
            "evenOdd": path.get("even_odd"), "closePath": path.get("closePath")})
        for itemNo, item in enumerate(items, start=1):
            kind = item[0]
            points = [None] * 8
            orientation = None
            if kind == "re":
                points[0:4] = boxer(item[1].x0, item[1].y0, item[1].x1, item[1].y1)
                orientation = int(item[2]) if len(item) > 2 else None
            elif kind == "qu":
                quad = item[1]
                for index, corner in enumerate((quad.ul, quad.ur, quad.ll, quad.lr)):
                    points[2 * index:2 * index + 2] = pointer(corner.x, corner.y)
            else:                                           # l: two points; c: four points
                for index, point in enumerate(item[1:5]):
                    points[2 * index:2 * index + 2] = pointer(point.x, point.y)
            itemRows.append({"fileId": fileId, "pageNo": pageNo, "drawingNo": drawingNo, "itemNo": itemNo,
                             "kind": kind, "orientation": orientation,
                             "x0": points[0], "y0": points[1], "x1": points[2], "y1": points[3],
                             "x2": points[4], "y2": points[5], "x3": points[6], "y3": points[7]})

    annotationRows = []
    marks = [(annot.type[1], boxer(annot.rect.x0, annot.rect.y0, annot.rect.x1, annot.rect.y1))
             for annot in page.annots()]
    marks += [("widget", boxer(widget.rect.x0, widget.rect.y0, widget.rect.x1, widget.rect.y1))
              for widget in page.widgets()]
    annotationCount = len(marks)
    links = page.get_links()
    for link in links:                                      # link boxes are already on the displayed page
        box = link["from"]
        marks.append(("link", (hundredths(box.x0), hundredths(box.y0), hundredths(box.x1), hundredths(box.y1))))
    for annotationNo, (kind, (x0, y0, x1, y1)) in enumerate(marks, start=1):
        annotationRows.append({"fileId": fileId, "pageNo": pageNo, "annotationNo": annotationNo, "kind": kind,
                               "x0": x0, "y0": y0, "x1": x1, "y1": y1})
    content = page.read_contents() or b""
    crop = page.cropbox
    textPartlyOutside, textOutside = text_paints_outside(paintLog, crop.width, crop.height)
    counts["seconds.objects"] += clock() - started

    pageRow = {
        "fileId": fileId, "pageNo": pageNo, "eftaExpected": expected_efta_number(fileId, pageNo),
        "pageWidth": hundredths(rect.width), "pageHeight": hundredths(rect.height), "rotation": int(page.rotation),
        "mediaWidth": hundredths(media.width), "mediaHeight": hundredths(media.height),
        **crop_columns(media, crop),
        "textPaintsPartlyOutside": textPartlyOutside, "textPaintsOutside": textOutside,
        "contentLength": len(content), "contentSha256": hashlib.sha256(content).hexdigest(),
        "visibleCharCount": visibleChars, "invisibleCharCount": invisibleChars,
        "imageCount": len(imageRows), "imagePaintCount": len(imagePaints),
        "imagePaintSeq": largest[1] if largest else None,
        "imageX0": imageBox[0], "imageY0": imageBox[1], "imageX1": imageBox[2], "imageY1": imageBox[3],
        "drawingCount": len(drawingRows), "annotationCount": annotationCount, "linkCount": len(links),
        "paintOpCount": paintOpCount, "paintOrder": paintOrder, "readError": None}
    textRow = {"fileId": fileId, "pageNo": pageNo, "text": text, "wordRows": len(wordRows)}
    counts["words"] += len(wordRows)
    return ({"pages": [pageRow], "pageText": [textRow], "spans": spanRows, "words": wordRows, "chars": charColumns,
             "images": imageRows, "imagePaints": paintRows, "drawings": drawingRows, "drawingItems": itemRows,
             "annotations": annotationRows}, counts)


def failed_page_row(fileId, pageNo, errorType):
    row = {name: None for name in (
        "pageWidth", "pageHeight", "rotation", "mediaWidth", "mediaHeight", "mediaX0", "mediaY0", "cropOffsetX",
        "cropOffsetY", "cropWidth", "cropHeight", "cropDiffers", "textPaintsPartlyOutside", "textPaintsOutside",
        "contentLength",
        "contentSha256", "visibleCharCount",
        "invisibleCharCount", "imageCount", "imagePaintCount", "imagePaintSeq", "imageX0", "imageY0", "imageX1",
        "imageY1", "drawingCount", "annotationCount", "linkCount", "paintOpCount", "paintOrder")}
    row.update(fileId=fileId, pageNo=pageNo, eftaExpected=expected_efta_number(fileId, pageNo), readError=errorType)
    return row


class TableBuffer:
    """Collects one table's values by column and turns them into Arrow in chunks, to keep memory flat."""

    def __init__(self, schema, flushRows=None):
        self.target = arrow_schema(schema)
        self.names = self.target.names
        self.columns = {name: [] for name in self.names}
        self.chunks = []
        self.flushRows = flushRows

    def _maybe_flush(self):
        if self.flushRows and len(self.columns[self.names[0]]) >= self.flushRows:
            self.flush()

    def extend(self, rows):
        """Add row dicts (every schema column present), or one dict of equal-length column lists."""
        if isinstance(rows, dict):
            if set(rows) != set(self.names):
                raise KeyError(f"columns differ from the schema: {sorted(set(rows) ^ set(self.names))}")
            for name in self.names:
                self.columns[name].extend(rows[name])
        else:
            for row in rows:
                for name in self.names:
                    self.columns[name].append(row[name])
        self._maybe_flush()

    def flush(self):
        if not self.columns[self.names[0]]:
            return
        arrays = []
        for field in self.target:
            values = self.columns[field.name]
            try:
                arrays.append(pa.array(values, type=field.type))
            except (UnicodeError, pa.ArrowInvalid, pa.ArrowTypeError):
                if not pa.types.is_string(field.type):
                    raise
                # Text that is not valid Unicode (a lone surrogate): keep what can be kept.
                repaired = [None if v is None else v.encode("utf-8", "replace").decode("utf-8") for v in values]
                arrays.append(pa.array(repaired, type=field.type))
        self.chunks.append(pa.Table.from_arrays(arrays, schema=self.target))
        self.columns = {name: [] for name in self.names}

    def table(self):
        self.flush()
        if not self.chunks:
            return self.target.empty_table()
        chunks, self.chunks = self.chunks, []
        return pa.concat_tables(chunks)


def build_parts(filesBySet, pagesPerPart):
    """Plan the parts: files in fileId order within a set, a part closing at pagesPerPart pages.

    A file longer than pagesPerPart is cut into page ranges that span parts. The plan depends
    only on the file list and pagesPerPart, so it is the same on every run.
    """
    parts = []
    for dataSet in sorted(filesBySet):
        current, pages = [], 0

        def close():
            nonlocal current, pages
            if current:
                parts.append(Part(dataSet=dataSet, partNo=sum(1 for p in parts if p.dataSet == dataSet),
                                  unitCount=sum(1 for item in current if item.isFirst), payload=tuple(current)))
            current, pages = [], 0

        for row in filesBySet[dataSet]:
            pageCount = row["pageCount"]
            planned = row.get("pagesPlanned", pageCount)        # a pilot may cap the pages read
            capped = planned < pageCount
            if planned <= pagesPerPart:
                if pages and pages + planned > pagesPerPart:
                    close()
                current.append(FileRange(row["fileName"], row["fileId"], row["sha256"], row["sizeBytes"], pageCount,
                                         1, planned, not capped, True))
                pages += planned
                continue
            start = 1
            while start <= planned:
                if pages >= pagesPerPart:
                    close()
                end = min(planned, start + (pagesPerPart - pages) - 1)
                current.append(FileRange(row["fileName"], row["fileId"], row["sha256"], row["sizeBytes"], pageCount,
                                         start, end, end == planned and not capped, start == 1))
                pages += end - start + 1
                start = end + 1
        close()
    return parts


def layer1_settings(config):
    settings = config.committed.get("layer1")
    if (not isinstance(settings, dict) or set(settings) != set(LAYER1_KEYS)
            or isinstance(settings["pagesPerPart"], bool) or not isinstance(settings["pagesPerPart"], int)
            or settings["pagesPerPart"] < 1
            or not all(isinstance(settings[key], bool) for key in LAYER1_KEYS[1:])):
        raise StageStop("config.yaml: 'layer1' needs pagesPerPart (a whole number, at least 1) and "
                        "storeWordFontSize, storeChars, storePdfObjects (each true or false).")
    return settings


class Layer1Read(Stage):
    name = "layer1Read"
    layerDir = "layer1"
    tables = READ_TABLES
    parallel = True
    needsDataRoot = True
    configKeys = ("excludedSets", "layer1")
    logicVersion = 2            # 2: crop box compared from its own corner; page boxes, text outside the page, layers
    fingerprintLibraries = (READER,)
    requiresCleanTree = True
    errorsSchema = "readErrors"
    textSource = TEXT_SOURCE
    layer0Dir = "layer0"
    layer0Stage = "layer0Files"

    def __init__(self):
        self._files = None
        self.notes = {}

    # ---- input: layer 0
    def files(self, config):
        """Every readable PDF outside the test folders, as {dataSet: [row dict, ...]} in fileId order."""
        if self._files is None:
            record = latest_complete_record(config, self.layer0Stage)
            version = load_schema("files", config.schemasDir)["schemaVersion"]
            base = ssio.table_dir(config.dataDir, self.layer0Dir, "files", version)
            if record is None or not ssio.part_files(base):
                raise StageStop(f"Layer 0 is not built under {config.dataDir}. Run layer 0 first "
                                "(launchers\\run-layer0.bat); nothing was written.")
            table = ssio.read_table_dir(base, columns=list(USED_FILE_COLUMNS)).sort_by(
                [("dataSet", "ascending"), ("fileId", "ascending")])
            excluded = set(config.excludedSets)
            rows = [row for row in table.to_pylist()
                    if row["dataSet"] not in excluded and row["isPdf"] and (row["pageCount"] or 0) >= 1]
            used = pa.Table.from_pylist(rows, schema=table.schema) if rows else table.slice(0, 0)
            self._files = (self.select_files(config, rows), ssio.content_hash(used, ["dataSet", "fileId"]),
                           record["runId"])
        return self._files

    def select_files(self, config, rows):
        bySet = collections.defaultdict(list)
        for row in rows:
            bySet[row["dataSet"]].append(row)
        return dict(bySet)

    def before_run(self, config):
        layer1_settings(config)
        require_text_source(config, self.textSource, READER, REGISTER_SETTINGS)
        self.files(config)

    def input_hashes(self, config):
        _, filesHash, layer0Run = self.files(config)
        self.notes = {"layer0Run": layer0Run, "reader": READER, "textpageFlags": TEXTPAGE_FLAGS,
                      "filesColumnsUsed": list(USED_FILE_COLUMNS)}
        return {"filesReadable": filesHash, "textSources": register_hash(config)}

    def plan(self, config):
        filesBySet, _, _ = self.files(config)
        return build_parts(filesBySet, layer1_settings(config)["pagesPerPart"])

    def max_error_rate(self, config):
        rate = config.committed.get("layer1MaxErrorRate")
        return config.maxErrorRate if rate is None else float(rate)

    def errors_columns(self, errors):
        rows = sorted({(e["fileId"], e["pageNo"], e["errorType"]): e for e in errors}.values(),
                      key=lambda e: (e["fileId"], e["pageNo"], e["errorType"]))
        return {"fileId": [e["fileId"] for e in rows], "pageNo": [e["pageNo"] for e in rows],
                "errorType": [e["errorType"] for e in rows], "fileName": [e["fileName"] for e in rows],
                "errorText": [" ".join(str(e["errorText"]).split())[:ERROR_TEXT_LIMIT] for e in rows]}

    # ---- one part
    def process(self, config, part):
        import pymupdf
        pymupdf.TOOLS.mupdf_display_errors(False)       # damaged files are recorded in tables, not printed
        pymupdf.TOOLS.mupdf_display_warnings(False)
        settings = layer1_settings(config)
        buffers = {name: TableBuffer(load_schema(name, config.schemasDir), FLUSH_ROWS.get(name))
                   for name in self.tables}
        errors = []
        metrics = collections.Counter()
        clock = time.perf_counter

        def fail(item, pageNo, exc, errorType=None):
            errors.append({"fileId": item.fileId, "pageNo": pageNo, "fileName": item.fileName,
                           "errorType": errorType or type(exc).__name__, "errorText": str(exc)})

        for item in part.payload:
            path = config.dataRoot / part.dataSet / item.fileName
            startPage = 0 if item.isFirst else item.pageFrom
            try:
                started = clock()
                sha256Read, sizeRead, offsets = hash_file(path)
                metrics["seconds.hash"] += clock() - started
                metrics["bytesRead"] += sizeRead
                doc = pymupdf.open(path)
            except Exception as exc:            # one bad file must not stop the run
                fail(item, startPage, exc)
                metrics["filesFailed" if item.isFirst else "rangesFailed"] += 1
                continue
            try:
                if doc.needs_pass:
                    raise PermissionError("the file needs a password")
                pageCountRead = doc.page_count
                metadata = file_metadata_row(doc, item, sha256Read, sizeRead, offsets) if item.isFirst else None
            except Exception as exc:
                doc.close()
                fail(item, startPage, exc, "PasswordRequired" if isinstance(exc, PermissionError) else None)
                metrics["filesFailed" if item.isFirst else "rangesFailed"] += 1
                continue
            if item.isFirst:
                buffers["fileMetadata"].extend([metadata])
                if settings["storePdfObjects"]:
                    started = clock()
                    objects = pdf_object_rows(doc, item.fileId)
                    buffers["pdfObjects"].extend(objects)
                    metrics["seconds.pdfObjects"] += clock() - started
                    metrics["pdfObjects"] += len(objects)
                    metrics["pdfObjectBytesStored"] += sum(o["streamLength"] or 0 for o in objects)
                metrics["files"] += 1
                metrics["sha256Mismatches"] += 0 if metadata["sha256Matches"] else 1
            elif sha256Read != item.sha256:
                fail(item, item.pageFrom, "the bytes read do not match sha256 in layer 0", "Sha256Mismatch")
            imageCache = {}
            lastPage = pageCountRead if item.toEnd else min(item.pageTo, pageCountRead)
            try:
                for pageNo in range(item.pageFrom, lastPage + 1):
                    try:
                        rows, counts = read_page(doc, item.fileId, pageNo, imageCache, settings)
                    except Exception as exc:    # one bad page must not lose the file
                        fail(item, pageNo, exc)
                        buffers["pages"].extend([failed_page_row(item.fileId, pageNo, type(exc).__name__)])
                        metrics["pagesFailed"] += 1
                        continue
                    for name, tableRows in rows.items():
                        buffers[name].extend(tableRows)
                    metrics.update(counts)
                    metrics["pages"] += 1
            finally:
                doc.close()
        tables = {name: buffer.table() for name, buffer in buffers.items()}
        peak = peak_memory_mb()
        if peak is not None:
            metrics["peakMemoryMbMax"] = round(peak, 1)
        return PartResult(tables=tables, errors=errors, metrics=dict(metrics))
