"""Objects pilot (phase 1 scoping): what do images, drawings, annotations, and the text layer
look like, and what does reading each of them cost?

Runs on the S-1 sample. Writes no table of its own; every result is a count or a
time, summed per data set in the run record, and reports/objects-pilot.md is built from
those sums. Image bytes are hashed without being decoded. Rendering and image decoding
are timed in memory, on the configured sets only, and nothing rendered is stored or shown.
"""
import collections
import hashlib
import time

from .. import io as ssio
from ..runner import Part, PartResult, Stage, latest_complete_record
from .word_pilot import ESTIMATE_STRATA, draw_sample

AREA_BUCKETS = ((0.001, "under0.1pct"), (0.01, "under1pct"), (0.1, "under10pct"), (0.5, "under50pct"), (9.9, "50pctOrMore"))
COUNT_BUCKETS = ((0, "0"), (1, "1"), (2, "2"), (5, "3to5"), (20, "6to20"), (100, "21to100"), (10**9, "over100"))
DPI_BUCKETS = ((50, "under50"), (72, "50to71"), (90, "72to89"), (100, "90to99"), (150, "100to149"), (200, "150to199"),
               (250, "200to249"), (290, "250to289"), (310, "290to309"), (10**9, "310orMore"))


def bucket(value, buckets):
    for limit, label in buckets:
        if value <= limit if buckets is COUNT_BUCKETS else value < limit:
            return label
    return buckets[-1][1]


def luminance(color):
    if not color:
        return None
    if len(color) == 1:
        return float(color[0])
    if len(color) == 3:
        return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
    if len(color) == 4:                       # CMYK
        return (1 - min(1.0, 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2] + color[3]))
    return None


def measure_page(pymupdf, doc, page, counts, doRender, renderDpi):
    """Add one page's counts and times to the counter."""
    clock = time.perf_counter
    pageArea = max(abs(page.rect.width * page.rect.height), 1.0)
    counts["pages"] += 1

    started = clock()
    text = page.get_text("text")
    counts["seconds.text"] += clock() - started
    counts["text.bytes"] += len(text.encode("utf-8"))

    started = clock()
    images = page.get_images(full=True)
    placements = []
    for image in images:
        try:
            placements.append((image, page.get_image_rects(image[0])))
        except Exception:
            placements.append((image, []))
    counts["seconds.imageList"] += clock() - started
    counts[f"images.perPage.{bucket(len(images), COUNT_BUCKETS)}"] += 1
    covered = 0.0
    for image, rects in placements:
        xref, _, width, height, bitsPerComponent, colorSpace = image[:6]
        counts["images.count"] += 1
        counts[f"images.filter.{image[8] or 'none'}"] += 1
        counts[f"images.colorSpace.{colorSpace or 'none'}.{bitsPerComponent}bit"] += 1
        if rects:
            rect = rects[0]
            covered = max(covered, abs(rect.width * rect.height) / pageArea)
            if rect.width > 0:
                dpi = width / (rect.width / 72.0)
                counts[f"images.dpi.{bucket(dpi, DPI_BUCKETS)}"] += 1
                counts["images.dpiSum"] += dpi
                counts["images.dpiCount"] += 1
            counts["images.pixelWidthSum"] += width
            counts["images.pixelHeightSum"] += height
            counts["images.placedWidthPointsSum"] += rect.width
            counts["pageWidthPointsSum"] += page.rect.width
        else:
            counts["images.noPlacementFound"] += 1
        started = clock()
        raw = doc.xref_stream_raw(xref) or b""
        hashlib.sha256(raw).digest()
        counts["seconds.imageHash"] += clock() - started
        counts["images.bytes"] += len(raw)
    counts[f"images.coverage.{'none' if not images else bucket(covered, AREA_BUCKETS)}"] += 1

    started = clock()
    drawings = page.get_drawings()
    counts["seconds.drawings"] += clock() - started
    counts[f"drawings.perPage.{bucket(len(drawings), COUNT_BUCKETS)}"] += 1
    for path in drawings:
        items = path.get("items") or []
        kinds = [item[0] for item in items]
        shape = "+".join(kinds[:3]) + ("+more" if len(kinds) > 3 else "")
        rect = path.get("rect")
        share = abs(rect.width * rect.height) / pageArea if rect is not None else 0.0
        fill = luminance(path.get("fill"))
        darkness = "noFill" if fill is None else ("darkFill" if fill < 0.25 else "lightFill")
        counts["drawings.count"] += 1
        counts[f"drawings.shape.{path.get('type') or 'none'}:{shape or 'empty'}"] += 1
        counts[f"drawings.area.{bucket(share, AREA_BUCKETS)}"] += 1
        counts[f"drawings.fill.{darkness}"] += 1
        if (darkness == "darkFill" and kinds == ["re"] and rect is not None
                and rect.width >= 20 and rect.height >= 6 and share < 0.5):
            counts["drawings.darkRectOfRedactionSize"] += 1

    started = clock()
    counts["annotations.count"] += sum(1 for _ in page.annots())
    counts["links.count"] += len(page.get_links())
    counts["seconds.annotations"] += clock() - started

    started = clock()
    for span in page.get_texttrace():
        mode = span.get("type")
        label = {0: "filled", 1: "stroked", 3: "invisible"}.get(mode, f"mode{mode}")
        counts[f"text.chars.{label}"] += len(span.get("chars") or ())
    counts["seconds.textTrace"] += clock() - started

    if doRender:
        counts["render.pages"] += 1
        for dpi in renderDpi:
            started = clock()
            pixmap = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
            counts[f"seconds.render{dpi}dpi"] += clock() - started
            counts[f"render.megapixels{dpi}dpi"] += pixmap.width * pixmap.height / 1e6
            del pixmap
        started = clock()
        for image, _ in placements[:1]:
            try:
                pixmap = pymupdf.Pixmap(doc, image[0])
                counts["render.decodedImages"] += 1
                counts["render.decodedMegapixels"] += pixmap.width * pixmap.height / 1e6
                counts["render.decodedBytes"] += len(pixmap.samples)       # forces the decode
                del pixmap
            except Exception:
                counts["render.decodeFailed"] += 1
        counts["seconds.imageDecode"] += clock() - started


class ObjectsPilot(Stage):
    name = "objectsPilot"
    layerDir = "scoping/objects-pilot"
    tables = ()
    parallel = True
    needsDataRoot = True
    configKeys = ("excludedSets", "seed", "filesPerPart", "maxPagesPerFile", "wordPilot", "objectsPilot")

    def input_hashes(self, config):
        return {"manifest": ssio.sha256_file(config.manifestPath)}

    def plan(self, config):
        sample, _ = draw_sample(config.manifestPath, config.excludedSets, config.wordPilot, config.seed)
        bySet = collections.defaultdict(list)
        for dataSet, fileName, _, stratum in sample:
            bySet[dataSet].append((fileName, stratum))
        parts = []
        for dataSet in sorted(bySet):
            files = bySet[dataSet]
            for partNo, start in enumerate(range(0, len(files), config.filesPerPart)):
                chunk = tuple(files[start:start + config.filesPerPart])
                parts.append(Part(dataSet=dataSet, partNo=partNo, unitCount=len(chunk), payload=chunk))
        return parts

    def process(self, config, part):
        import pymupdf
        settings = config.committed["objectsPilot"]
        maxPages = settings["maxPagesPerFile"]
        renderHere = int(part.dataSet.rsplit("_", 1)[1]) in settings["renderSets"]
        errors = []
        metrics = collections.Counter()
        for fileName, stratum in part.payload:
            counts = collections.Counter()
            try:
                with pymupdf.open(config.dataRoot / part.dataSet / fileName) as doc:
                    for index in range(min(doc.page_count, maxPages)):
                        measure_page(pymupdf, doc, doc[index], counts,
                                     renderHere and index < settings["renderPagesPerFile"], settings["renderDpi"])
            except Exception as exc:        # one bad file must not stop the run
                errors.append({"fileName": fileName, "errorType": type(exc).__name__, "errorText": str(exc)})
                continue
            counts["files"] += 1
            group = "estimate" if stratum in ESTIMATE_STRATA else "other"
            for name, value in counts.items():
                metrics[f"all|{name}"] += value
                metrics[f"{group}|{name}"] += value
        return PartResult(tables={}, errors=errors, metrics=dict(metrics))


def _top(counter, prefix, limit=8):
    items = sorted(((name[len(prefix):], value) for name, value in counter.items() if name.startswith(prefix)),
                   key=lambda item: -item[1])
    total = sum(value for _, value in items) or 1
    return ", ".join(f"{name} {100 * value / total:.1f}%" for name, value in items[:limit]) or "none"


def render_report(config):
    record = latest_complete_record(config, ObjectsPilot.name)
    if record is None:
        raise FileNotFoundError("no complete objects-pilot run found; run launchers\\run-objects-pilot.bat first")
    settings = config.committed["objectsPilot"]
    _, populations = draw_sample(config.manifestPath, config.excludedSets, config.wordPilot, config.seed)
    bySet = {}
    for dataSet, metrics in record["metricsBySet"].items():
        bySet[dataSet] = {group: collections.Counter({k.split("|", 1)[1]: v for k, v in metrics.items()
                                                      if k.startswith(group + "|")})
                          for group in ("all", "estimate")}
    sets = sorted(populations)
    workers = record["workers"]
    lines = ["# Objects pilot (phase 1 scoping)", "",
             f"Run `{record['runId']}`, started {record['startedAt']}, {workers} workers. Libraries: "
             + ", ".join(f"{k} {v}" for k, v in sorted(record["libraryVersions"].items())) + ".", "",
             f"Sample: the S-1 sample, {record['unitCount']:,} files; failed: {record['errorCount']:,}. Long files were "
             f"read to {settings['maxPagesPerFile']} pages. Counts and times only; no table was written. Image bytes were "
             "hashed without decoding. Rendering and image decoding were timed in memory on sets "
             f"{', '.join(str(s) for s in settings['renderSets'])} only, first {settings['renderPagesPerFile']} pages of "
             "each file, and nothing rendered was stored or shown.", "",
             "Rates per page use the files drawn at random (or all files, in small sets). Shares in the "
             "tables use every page read.", ""]

    def table(title, header, rowFor):
        lines.extend([f"## {title}", "", "| Set | " + " | ".join(header) + " |", "|---|" + "---|" * len(header)])
        for dataSet in sets:
            if dataSet in bySet and bySet[dataSet]["all"]["pages"]:
                lines.append(f"| {dataSet} | " + " | ".join(rowFor(bySet[dataSet]["all"], bySet[dataSet]["estimate"])) + " |")
        lines.append("")

    share = lambda counter, name, base: f"{100 * counter[name] / (counter[base] or 1):.1f}%"
    table("Images", ["Pages read", "Images per page", "Pages with no image", "Pages with one image",
                     "Largest image covers half the page or more", "Encodings", "Color and depth",
                     "Mean pixels, width x height", "Mean placed width / page width, points", "Mean dpi", "Resolution"],
          lambda a, e: [f"{a['pages']:,}", f"{a['images.count'] / a['pages']:.2f}", share(a, "images.perPage.0", "pages"),
                        share(a, "images.perPage.1", "pages"), share(a, "images.coverage.50pctOrMore", "pages"),
                        _top(a, "images.filter."), _top(a, "images.colorSpace.", 4),
                        f"{a['images.pixelWidthSum'] / (a['images.dpiCount'] or 1):,.0f} x "
                        f"{a['images.pixelHeightSum'] / (a['images.dpiCount'] or 1):,.0f}",
                        f"{a['images.placedWidthPointsSum'] / (a['images.dpiCount'] or 1):,.0f} / "
                        f"{a['pageWidthPointsSum'] / (a['images.dpiCount'] or 1):,.0f}",
                        f"{a['images.dpiSum'] / (a['images.dpiCount'] or 1):,.0f}", _top(a, "images.dpi.")])
    table("Vector drawings", ["Drawings per page", "Pages with none", "Pages with over 20", "Shapes (path type:items)",
                              "Size as share of page", "Fill", "Dark filled rectangles of redaction size"],
          lambda a, e: [f"{a['drawings.count'] / a['pages']:.2f}", share(a, "drawings.perPage.0", "pages"),
                        f"{100 * (a['drawings.perPage.21to100'] + a['drawings.perPage.over100']) / a['pages']:.1f}%",
                        _top(a, "drawings.shape.", 6), _top(a, "drawings.area."), _top(a, "drawings.fill."),
                        f"{a['drawings.darkRectOfRedactionSize']:,}"])
    table("Annotations, links, and the text layer", ["Annotations", "Links", "Characters by render mode", "Page text, bytes per page"],
          lambda a, e: [f"{a['annotations.count']:,}", f"{a['links.count']:,}", _top(a, "text.chars."),
                        f"{a['text.bytes'] / a['pages']:,.0f}"])

    operations = [("text", "Page text"), ("imageList", "List images"), ("imageHash", "Hash image bytes"),
                  ("drawings", "Read drawings"), ("annotations", "Annotations and links"), ("textTrace", "Text render modes")]
    lines.extend(["## Cost: seconds per page, one worker", "",
                  "| Set | " + " | ".join(label for _, label in operations) + " | Image MB per page |",
                  "|---|" + "---|" * (len(operations) + 1)])
    totals = collections.Counter()
    for dataSet in sets:
        estimate = bySet.get(dataSet, {}).get("estimate")
        if not estimate or not estimate["pages"]:
            continue
        pagesInSet = populations[dataSet][1]
        cells = []
        for key, _ in operations:
            rate = estimate[f"seconds.{key}"] / estimate["pages"]
            totals[key] += rate * pagesInSet / 3600
            cells.append(f"{rate:.4f}")
        megabytes = estimate["images.bytes"] / estimate["pages"] / 1e6
        totals["imageGigabytes"] += megabytes * pagesInSet / 1e3
        totals["textGigabytes"] += estimate["text.bytes"] / estimate["pages"] * pagesInSet / 1e9
        totals["imageRows"] += estimate["images.count"] / estimate["pages"] * pagesInSet
        totals["drawingRows"] += estimate["drawings.count"] / estimate["pages"] * pagesInSet
        lines.append(f"| {dataSet} | " + " | ".join(cells) + f" | {megabytes:.3f} |")
    lines.extend(["", "## Projection for the whole release", "",
                  "| Operation | Worker-hours | Hours on " + str(workers) + " workers |", "|---|---|---|"])
    for key, label in operations:
        lines.append(f"| {label} | {totals[key]:.2f} | {totals[key] / workers:.2f} |")
    lines.extend(["",
                  f"- Projected rows: `images` about {totals['imageRows'] / 1e6:.2f} million; drawings about "
                  f"{totals['drawingRows'] / 1e6:.2f} million if every drawing were stored.",
                  f"- Image bytes to read for hashing: about {totals['imageGigabytes']:,.0f} GB.",
                  f"- Page text, uncompressed: about {totals['textGigabytes']:.2f} GB.", ""])

    lines.extend(["## Rendering and decoding (in memory)", "",
                  "| Set | Pages timed | " + " | ".join(f"Render at {dpi} dpi, seconds per page | Megapixels per page at {dpi} dpi"
                                                         for dpi in settings["renderDpi"])
                  + " | Decode the page's first embedded image, seconds per page | Megapixels decoded per page |",
                  "|---|---|" + "---|---|" * len(settings["renderDpi"]) + "---|---|"])
    for dataSet in sets:
        counter = bySet.get(dataSet, {}).get("all")
        if not counter or not counter["render.pages"]:
            continue
        pages = counter["render.pages"]
        cells = []
        for dpi in settings["renderDpi"]:
            cells += [f"{counter[f'seconds.render{dpi}dpi'] / pages:.4f}", f"{counter[f'render.megapixels{dpi}dpi'] / pages:.2f}"]
        lines.append(f"| {dataSet} | {pages:,} | " + " | ".join(cells) + f" | {counter['seconds.imageDecode'] / pages:.4f} | "
                     f"{counter['render.decodedMegapixels'] / pages:.2f} |")
    lines.extend(["", "Limits: the large sets are sampled; pages beyond the cap of a long file were not read; times "
                  "are for this machine and exclude writing tables.", ""])
    return "\n".join(lines)


def write_report(config):
    path = config.reportsDir / "objects-pilot.md"
    ssio.write_text_atomic(render_report(config), path, config.dataRoot)
    return path
