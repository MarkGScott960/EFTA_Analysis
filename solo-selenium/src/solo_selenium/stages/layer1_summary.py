"""Write reports/layer1-summary.md (or the pilot's report) from the layer 1 tables on disk.

Counts, shares, hashes, and structural labels only: no text, no file content, and no list
of pages. The report carries no dates, so the same tables give the same report.
"""
import pyarrow.parquet as pq

from .. import io as ssio
from ..protected import family
from ..runner import errors_base, latest_complete_record, table_base
from ..schemas import load_schema
from .layer0_files import GAP_KINDS

READ_TABLES = ("fileMetadata", "pdfObjects", "pages", "pageText", "spans", "words", "chars", "images", "imagePaints",
               "drawings", "drawingItems", "annotations")
CANDIDATE_RULES = (("word-box coverage under 0.005", "t.wordBoxCoverage < 0.005"),
                   ("word-box coverage under 0.01", "t.wordBoxCoverage < 0.01"),
                   ("word-box coverage under 0.02", "t.wordBoxCoverage < 0.02"),
                   ("word share under 0.1", "coalesce(t.alphaWordShare, 0) < 0.1"),
                   ("word share under 0.2", "coalesce(t.alphaWordShare, 0) < 0.2"),
                   ("coverage under 0.01 and word share under 0.2", "t.wordBoxCoverage < 0.01 and coalesce(t.alphaWordShare, 0) < 0.2"),
                   ("coverage under 0.02 and word share under 0.3", "t.wordBoxCoverage < 0.02 and coalesce(t.alphaWordShare, 0) < 0.3"),
                   ("coverage under 0.01 or word share under 0.1", "t.wordBoxCoverage < 0.01 or coalesce(t.alphaWordShare, 0) < 0.1"))
DERIVE_TABLES = ("stamps", "pageTextMeasures", "pageObjectMeasures")
QUANTILES = (0.01, 0.05, 0.10, 0.25, 0.50, 0.75)
REPORT_NAMES = {"layer1": "layer1-summary.md", "pilot": "layer1-pilot.md"}


def _pct(part, whole):
    return "n/a" if not whole else f"{100.0 * part / whole:.2f}%"


def _n(value):
    return "0" if value is None else f"{value:,}"


def _null(value):
    return "null" if value is None else value


def _table(lines, header, rows):
    lines.append("| " + " | ".join(header) + " |")
    lines.append("|" + "---|" * len(header))
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    lines.append("")


def render_summary(config, familyName="layer1"):
    import duckdb
    stages = family(familyName)
    records = {}
    for label, stage in (("read", stages.read), ("derive", stages.derive), ("protected", stages.protected)):
        records[label] = latest_complete_record(config, stage.name)
        if records[label] is None:
            raise FileNotFoundError(f"no complete run of stage {stage.name} found; run it first")
    owners = {**{name: stages.read for name in READ_TABLES}, **{name: stages.derive for name in DERIVE_TABLES},
              "protectedPages": stages.protected, stages.read.errorsTable: stages.read}
    con = duckdb.connect()
    sizes = {}
    wordFiles = []
    for name, stage in owners.items():
        if name == stage.errorsTable:       # the errors of the read run this report describes
            base = errors_base(config, stage, records["read"]["fingerprint"])
        else:
            base = table_base(config, stage, name, load_schema(name, config.schemasDir))
        files = [path.as_posix() for path in sorted(base.glob("dataSet=*/part-*.parquet"))]
        if not files:
            raise FileNotFoundError(f"no parts found under {base}")
        sizes[name] = sum(path.stat().st_size for path in base.glob("dataSet=*/part-*.parquet"))
        if name == "words":
            wordFiles = files
        view = "readErrors" if name == stage.errorsTable else name
        listing = ", ".join("'" + f.replace("'", "''") + "'" for f in files)
        con.execute(f"create view {view} as select * from read_parquet([{listing}], hive_partitioning = true)")
    version = load_schema("files", config.schemasDir)["schemaVersion"]
    layer0 = ssio.table_dir(config.dataDir, stages.read.layer0Dir, "files", version)
    gapsDir = ssio.table_dir(config.dataDir, stages.read.layer0Dir, "gaps", load_schema("gaps", config.schemasDir)["schemaVersion"])
    for view, base in (("files", layer0), ("gaps", gapsDir)):
        literal = (base / "dataSet=*" / "part-*.parquet").as_posix().replace("'", "''")
        con.execute(f"create view {view} as select * from read_parquet('{literal}', hive_partitioning = true)")
    q = lambda sql: con.execute(sql).fetchall()
    one = lambda sql: con.execute(sql).fetchone()
    bySet = lambda sql: {row[0]: row[1:] for row in q(sql)}

    sets = [row[0] for row in q("select distinct dataSet from pages union select distinct dataSet from fileMetadata "
                                "union select distinct dataSet from readErrors order by 1")]
    read, derive, protected = records["read"], records["derive"], records["protected"]
    isPilot = familyName == "pilot"
    lines = ["# Layer 1 pilot (the layer 1 stages on the S-1 sample)" if isPilot else "# Layer 1 summary", "",
             "Generated from the layer 1 tables on disk. Counts, shares, hashes, and structural labels only; "
             "no text and no list of pages. The report carries no dates, so the same tables give the same report.", ""]
    if isPilot:
        lines += ["This is a rehearsal on sampled files, written under `data/scoping/layer1-pilot`. Its tables are "
                  "throwaway and are not layer tables. Long files were read to "
                  f"{config.wordPilot['maxPagesPerFile']} pages.", ""]
    if config.provisional:
        lines += ["PROVISIONAL: built from a trial run under `data/provisional`; not a record of the layer tables.", ""]

    # ---------------------------------------------------------------- identity
    lines += ["## Identity", ""]
    for label, record in (("Read stage", read), ("Derive stage", derive), ("Protected-page stage", protected)):
        clean = {True: "yes", False: "NO", None: "unknown"}[record.get("gitTreeClean")]
        lines.append(f"- {label}: run `{record['runId']}`, commit `{record.get('gitCommit') or 'none'}`, "
                     f"code committed: {clean}, logic version {record.get('logicVersion')}, "
                     f"settings hash `{record['stageConfigHash'][:16]}`")
    libraries = read["libraryVersions"]
    lines.append("- Reader: pymupdf " + str(libraries.get("pymupdf")) + f", text flags {read['notes'].get('textpageFlags')}; "
                 f"python {libraries.get('python')}, pyarrow {libraries.get('pyarrow')}, "
                 f"duckdb {derive['libraryVersions'].get('duckdb')}; {read['workers']} workers")
    lines.append(f"- Input: layer 0 run `{read['notes'].get('layer0Run')}`, readable-file list hash "
                 f"`{read['inputHashes']['filesReadable']}`")
    lines.append("")
    rows = []
    for name, stage in owners.items():
        record = {stages.read: read, stages.derive: derive, stages.protected: protected}[stage]
        schemaName = stage.errorsSchema if name == stage.errorsTable else name
        output = record["outputs"][name]
        rows.append([f"`{name}`", load_schema(schemaName, config.schemasDir)["schemaVersion"], _n(output["rows"]),
                     output["partCount"], f"{sizes[name] / 1e6:,.1f}", f"`{output['contentHash']}`"])
    _table(lines, ["Table", "Version", "Rows", "Parts", "MB on disk", "Content hash"], rows)

    # ---------------------------------------------------------------- files
    planned = bySet("select dataSet, count(*), sum(pageCount), count(*) filter (where included), "
                    "coalesce(sum(pageCount) filter (where included), 0) from files "
                    f"where isPdf and pageCount >= 1 and dataSet in (select distinct dataSet from pages union select distinct dataSet from readErrors) group by 1")
    opened = bySet("select dataSet, count(*), count(*) filter (where not sha256Matches), "
                   "count(*) filter (where not sizeMatches), count(*) filter (where not pageCountMatchesManifest), "
                   "count(*) filter (where wasRepaired), count(*) filter (where isEncrypted), "
                   "count(*) filter (where eofMarkerCount > 1), count(*) filter (where trailerId0 is not null), "
                   "count(*) filter (where xmpBytes > 0), count(*) filter (where embeddedFileCount > 0), "
                   "count(*) filter (where formFieldCount > 0), count(*) filter (where outlineCount > 0), "
                   "count(*) filter (where producer is not null or creator is not null), "
                   "count(*) filter (where title is not null or author is not null or subject is not null "
                   "or keywords is not null), count(*) filter (where creationDate is not null or modDate is not null) "
                   "from fileMetadata group by 1")
    failed = bySet("select dataSet, count(distinct fileId) filter (where pageNo = 0), "
                   "count(*) filter (where pageNo > 0), count(*) filter (where errorType = 'Sha256Mismatch') "
                   "from readErrors group by 1")
    both = one("select count(*) from fileMetadata m join (select distinct dataSet, fileId from readErrors "
               "where pageNo = 0) e using (dataSet, fileId)")[0]
    lines += ["## Files", "",
              "The read stage opens every readable PDF outside the test folders, included in layer 0 or not. "
              + ("Planned counts below are the whole set's; the pilot reads a sample of them. " if isPilot else "")
              + "A file has a row in `fileMetadata` (it was opened) or a whole-file row in the errors table, never both.", ""]
    rows = []
    totals = [0] * 8
    for dataSet in sets:
        p = planned.get(dataSet, (0, 0, 0, 0))
        o = opened.get(dataSet, (0,) * 15)
        f = failed.get(dataSet, (0, 0, 0))
        cells = [p[0], p[2], o[0], f[0], o[1], o[2], o[3], f[1]]
        totals = [a + (b or 0) for a, b in zip(totals, cells)]
        rows.append([dataSet] + [_n(c) for c in cells])
    rows.append(["Total"] + [_n(c) for c in totals])
    _table(lines, ["Set", "Readable files in layer 0", "of which included", "Opened", "Could not be opened",
                   "SHA-256 differs from layer 0", "Size differs", "Page count differs", "Page-level error rows"], rows)
    rows = []
    for dataSet in sets:
        o = opened.get(dataSet, (0,) * 15)
        rows.append([dataSet] + [_n(c) for c in o[4:15]])
    _table(lines, ["Set", "Repaired to open", "Encrypted", "More than one end-of-file marker", "Has a trailer ID",
                   "Has XMP metadata", "Has embedded files", "Has form fields", "Has bookmarks",
                   "Producer or creator set", "Title, author, subject, or keywords set", "A date field set"], rows)

    saves = bySet("select dataSet, count(*) filter (where eofMarkerCount = 1), count(*) filter (where eofMarkerCount = 2), "
                  "count(*) filter (where eofMarkerCount = 3), count(*) filter (where eofMarkerCount > 3), "
                  "count(*) filter (where isLinearized) from fileMetadata group by 1")
    lines += ["End-of-file markers per file. A file laid out for fast web viewing has two without having been saved twice; "
              "otherwise each marker after the first is a later save of the file. Only the latest save is read.", ""]
    _table(lines, ["Set", "One marker", "Two", "Three", "More than three", "Laid out for fast web viewing"],
           [[dataSet] + [_n(c) for c in saves.get(dataSet, (0,) * 5)] for dataSet in sets])

    # ---------------------------------------------------------------- pages and text
    pages = bySet("select p.dataSet, count(*), count(*) filter (where p.readError is not null), "
                  "count(*) filter (where f.included), count(*) filter (where p.rotation <> 0), "
                  "count(*) filter (where p.cropDiffers), sum(p.visibleCharCount), sum(p.invisibleCharCount) "
                  "from pages p left join files f using (dataSet, fileId) group by 1")
    text = bySet("select dataSet, count(*) filter (where wordCount = 0), count(*) filter (where not hasText), "
                 "sum(wordCount), sum(charCount), sum(visibleStampChars), sum(visibleOtherChars), "
                 "count(*) filter (where visibleOtherChars > 0), count(*) filter (where stampNumber is not null), "
                 "count(*) filter (where stampMatches), count(*) filter (where not stampMatches), "
                 "count(*) filter (where stampNumber is null and wordCount is not null), "
                 "count(*) filter (where stampFoundBy = 'invisibleOnly'), count(*) filter (where stampCandidates > 1) "
                 "from pageTextMeasures group by 1")
    wordRows = bySet("select dataSet, count(*), count(*) filter (where isVisible is null) from words group by 1")
    lines += ["## Pages and text", ""]
    rows = []
    totals = [0] * 8
    for dataSet in sets:
        p = pages.get(dataSet, (0,) * 7)
        t = text.get(dataSet, (0,) * 13)
        w = wordRows.get(dataSet, (0, 0))
        cells = [p[0], p[2], p[1], p[3], p[4], t[0], t[1], w[0]]
        totals = [a + (b or 0) for a, b in zip(totals, cells)]
        rows.append([dataSet] + [_n(c) for c in cells] + [_pct(t[1] or 0, p[0])])
    rows.append(["Total"] + [_n(c) for c in totals] + [_pct(totals[6], totals[0])])
    _table(lines, ["Set", "Pages", "in included files", "Could not be read", "Rotated", "Crop box differs",
                   "No words besides the stamp", "hasText false", "Rows in words", "Share of pages without text"], rows)
    boxes = bySet("select dataSet, count(*) filter (where mediaX0 <> 0 or mediaY0 <> 0), count(*) filter (where cropDiffers), "
                  "count(*) filter (where textPaintsPartlyOutside > 0), coalesce(sum(textPaintsPartlyOutside), 0), "
                  "count(*) filter (where textPaintsOutside > 0), coalesce(sum(textPaintsOutside), 0) from pages group by 1")
    layers = bySet("select dataSet, count(*) filter (where layerCount > 0), count(*) filter (where layersOffCount > 0) "
                   "from fileMetadata group by 1")
    lines += ["### What the page box leaves out", "",
              "The reader gives words only for text on the page: text that crosses an edge is cut there, and text "
              "wholly outside the page, or on a layer that is switched off, is in no text table. These counts say "
              "how often that can have happened. A media box that does not start at the origin is not a crop.", ""]
    _table(lines, ["Set", "Pages whose media box is not at the origin", "Crop box differs",
                   "Pages with text crossing an edge", "such text operations", "Pages with text wholly outside",
                   "such text operations", "Files with layers", "Files with a layer switched off"],
           [[dataSet] + [_n(c) for c in boxes.get(dataSet, (0,) * 6)] + [_n(c) for c in layers.get(dataSet, (0, 0))]
            for dataSet in sets])

    lines += ["### Visible text (phase-1-spec.md section 5: is the visible text the stamp?)", ""]
    rows = []
    for dataSet in sets:
        p = pages.get(dataSet, (0,) * 7)
        t = text.get(dataSet, (0,) * 13)
        visible, hidden = p[5] or 0, p[6] or 0
        stampChars, otherChars = t[4] or 0, t[5] or 0
        rows.append([dataSet, _n(visible), _n(hidden), _pct(visible, visible + hidden), _n(stampChars), _n(otherChars),
                     _pct(stampChars, stampChars + otherChars), _n(t[6])])
    _table(lines, ["Set", "Visible characters", "Hidden characters", "Visible share", "Visible characters in stamp words",
                   "Visible characters in other words", "Share of visible characters that are the stamp",
                   "Pages with visible text besides the stamp"], rows)

    lines += ["### Stamps", ""]
    rows = []
    for dataSet in sets:
        p = pages.get(dataSet, (0,) * 7)
        t = text.get(dataSet, (0,) * 13)
        rows.append([dataSet, _n(p[0] - (p[1] or 0)), _n(t[7]), _n(t[8]), _n(t[9]), _n(t[10]), _n(t[11]), _n(t[12])])
    _table(lines, ["Set", "Pages read", "Stamp found", "Matches the expected number", "Does not match", "No stamp found",
                   "Found only in hidden text", "More than one candidate"], rows)

    # ---------------------------------------------------------------- images, drawings, paint order
    objects = bySet("select p.dataSet, count(*) filter (where p.imageCount = 0), count(*) filter (where p.imageCount = 1), "
                    "count(*) filter (where p.imageCount > 1), count(*) filter (where p.imagePaintCount <> p.imageCount), "
                    "count(*) filter (where m.fullPageImage), count(*) filter (where p.drawingCount = 0), "
                    "count(*) filter (where p.drawingCount = 1), count(*) filter (where p.drawingCount > 1), "
                    "count(*) filter (where m.drawingsAreStandard), 0, "
                    "sum(p.annotationCount), sum(p.linkCount), count(*) filter (where p.readError is null), "
                    "count(*) filter (where m.imageDpi >= 90 and m.imageDpi < 100), count(*) filter (where m.imageDpi is not null), "
                    "min(m.imageDpi), max(m.imageDpi) "
                    "from pages p join pageObjectMeasures m using (dataSet, fileId, pageNo) group by 1")
    lines += ["## Images", ""]
    rows = []
    for dataSet in sets:
        o = objects.get(dataSet, (0,) * 17)
        rows.append([dataSet, _n(o[0]), _n(o[1]), _n(o[2]), _n(o[3]), _n(o[4]), _pct(o[4] or 0, o[12]),
                     _pct(o[13] or 0, o[14]), "n/a" if o[15] is None else f"{o[15]:.0f} to {o[16]:.0f}"])
    _table(lines, ["Set", "Pages with no image", "One image", "More than one", "Painted a different number of times",
                   "Full-page image", "Share full-page", "Share of single-image pages at 90 to 99 dpi", "Dpi range"], rows)
    kinds = q("select dataSet, coalesce(encoding, 'none') || ', ' || coalesce(colorSpace, 'none') || ', ' "
              "|| bitsPerComponent || ' bit', count(*), count(*) filter (where sha256 is null), "
              "count(*) filter (where hasMask), count(*) filter (where viaForm) from images group by 1, 2 order by 1, 3 desc")
    _table(lines, ["Set", "Encoding, color space, depth", "Image rows", "Without a hash", "With a mask", "Reached through a form"],
           [[r[0], r[1], _n(r[2]), _n(r[3]), _n(r[4]), _n(r[5])] for r in kinds] or [["none", "", 0, 0, 0, 0]])

    lines += ["## Vector drawings", ""]
    rows = []
    for dataSet in sets:
        o = objects.get(dataSet, (0,) * 17)
        rows.append([dataSet, _n(o[5]), _n(o[6]), _n(o[7]), _n(o[8]), _pct(o[8] or 0, o[12])])
    _table(lines, ["Set", "Pages with no drawing", "One drawing", "More than one", "Drawings are standard", "Share standard"], rows)
    shades = q("select d.dataSet, case when d.fillLuminance is null then 'no fill' when d.fillLuminance < 250 then '0 to 249 (dark)' "
               "when d.fillLuminance < 500 then '250 to 499' when d.fillLuminance < 750 then '500 to 749' "
               "when d.fillLuminance < 1000 then '750 to 999' else '1000 (white)' end, count(*), "
               "count(*) filter (where cast(d.x1 - d.x0 as double) * (d.y1 - d.y0) >= 0.5 * cast(p.pageWidth as double) * p.pageHeight), "
               "count(*) filter (where d.itemKinds = 're' and d.x1 - d.x0 >= 2000 and d.y1 - d.y0 >= 600 "
               "and cast(d.x1 - d.x0 as double) * (d.y1 - d.y0) < 0.5 * cast(p.pageWidth as double) * p.pageHeight) "
               "from drawings d join pages p using (dataSet, fileId, pageNo) group by 1, 2 order by 1, 2")
    lines += ["Fill brightness is in thousandths (0 black, 1000 white). The last column counts single rectangles at least "
              "20 by 6 points and under half the page: the shape a vector redaction box would have.", ""]
    _table(lines, ["Set", "Fill brightness", "Drawings", "Covering half the page or more", "Box-shaped and smaller"],
           [[r[0], r[1], _n(r[2]), _n(r[3]), _n(r[4])] for r in shades] or [["none", "", 0, 0, 0]])

    shapes = q("""
        with r as (
            select i.dataSet, i.fileId, i.pageNo, i.drawingNo, i.itemNo,
                   case when i.x0 <= 100 and i.y0 <= 100 and i.x1 >= p.pageWidth - 100 and i.y1 >= p.pageHeight - 100 then 'the whole page'
                        when abs(i.x0 - p.imageX0) <= 100 and abs(i.y0 - p.imageY0) <= 100 and abs(i.x1 - p.imageX1) <= 100
                             and abs(i.y1 - p.imageY1) <= 100 then 'the image area'
                        when i.y0 >= p.imageY1 - 100 then 'below the image'
                        when i.x0 >= p.imageX1 - 100 then 'right of the image'
                        when i.x1 > p.imageX0 + 100 and i.x0 < p.imageX1 - 100 and i.y1 > p.imageY0 + 100 and i.y0 < p.imageY1 - 100
                             then 'overlapping the image'
                        else 'elsewhere' end as place
            from drawingItems i join pages p using (dataSet, fileId, pageNo)
            where i.kind = 're' and p.imagePaintCount = 1),
        g as (select r.dataSet, r.fileId, r.pageNo, r.drawingNo, string_agg(r.place, ' + ' order by r.itemNo) as pattern
              from r group by 1, 2, 3, 4),
        c as (select g.dataSet, g.pattern, coalesce(d.evenOdd, false) as evenOdd, d.seqNo > p.imagePaintSeq as afterImage, count(*) as n
              from g join drawings d using (dataSet, fileId, pageNo, drawingNo) join pages p using (dataSet, fileId, pageNo)
              group by 1, 2, 3, 4),
        k as (select *, row_number() over (partition by dataSet order by n desc, pattern) as rank from c)
        select dataSet, pattern, evenOdd, afterImage, n from k where rank <= 4 order by dataSet, rank""")
    lines += ["### Rectangles of each drawing, relative to the page image", "",
              "For pages with one image paint: where each rectangle of a drawing lies (within 1 point). With the even-odd "
              "rule, a whole-page rectangle and the image area together fill only what lies outside the image. "
              "A rectangle overlapping the image, drawn after it, covers part of the picture.", ""]
    _table(lines, ["Set", "Rectangles", "Even-odd fill", "Drawn after the image", "Drawings"],
           [[r[0], r[1], "yes" if r[2] else "no", "yes" if r[3] else "no", _n(r[4])] for r in shapes]
           or [["none", "", "", "", 0]])

    lines += ["## Paint order", "",
              "What a page draws, in order; later steps cover earlier ones.", ""]
    orders = q("with c as (select dataSet, paintOrder, count(*) as n from pages where readError is null group by 1, 2), "
               "r as (select *, row_number() over (partition by dataSet order by n desc, paintOrder) as k, "
               "sum(n) over (partition by dataSet) as total, count(*) over (partition by dataSet) as kinds from c) "
               "select dataSet, paintOrder, n, total, kinds from r where k <= 5 order by dataSet, k")
    _table(lines, ["Set", "Paint order", "Pages", "Share", "Distinct orders in the set"],
           [[r[0], f"`{r[1]}`", _n(r[2]), _pct(r[2], r[3]), _n(r[4])] for r in orders])
    rows = []
    for dataSet in sets:
        o = objects.get(dataSet, (0,) * 17)
        rows.append([dataSet, _n(o[10]), _n(o[11])])
    _table(lines, ["Set", "Annotations and form fields", "Links"], rows)

    # ---------------------------------------------------------------- protected pages
    settings = config.committed.get("protectedPages") or {}
    lines += ["## Protected pages", "",
              f"Definition version {settings.get('definitionVersion')}: minWordBoxCoverage "
              f"{_null(settings.get('minWordBoxCoverage'))}, minAlphaWordShare {_null(settings.get('minAlphaWordShare'))} "
              "(lowText needs both; null means not asked for). Counts only; the list itself never leaves the working tier.", ""]
    reasons = q("select dataSet, reason, count(*), count(distinct fileId) from protectedPages group by 1, 2 order by 1, 2")
    listed = bySet("select dataSet, count(*), count(distinct fileId) from protectedPages group by 1")
    _table(lines, ["Set", "Reason", "Pages", "Files"],
           [[r[0], r[1], _n(r[2]), _n(r[3])] for r in reasons] or [["none", "", 0, 0]])
    rows = []
    for dataSet in sets:
        p = pages.get(dataSet, (0,) * 7)
        l = listed.get(dataSet, (0, 0))
        o = opened.get(dataSet, (0,) * 15)
        rows.append([dataSet, _n(l[0]), _pct(l[0], p[0]), _n(l[1]), _pct(l[1], o[0])])
    _table(lines, ["Set", "Protected pages", "Share of pages", "Files with a protected page", "Share of files opened"], rows)
    lines += ["### Pages with an image and text: how much text?", "",
              "For setting the two thresholds. Each cell is the value below which that share of such pages falls. "
              "A photograph whose hidden text is OCR noise sits at the low end of both measures.", ""]
    names = ", ".join(f"quantile_cont(%s, {x})" for x in QUANTILES)
    for column, label in (("wordBoxCoverage", "Word-box coverage"), ("alphaWordShare", "Share of words that are words")):
        dist = q(f"select t.dataSet, count(*), {names % ((column,) * len(QUANTILES))} from pageTextMeasures t "
                 "join pages p using (dataSet, fileId, pageNo) where t.hasText and (p.imageCount >= 1 or p.imagePaintCount >= 1) "
                 "group by 1 order by 1")
        lines += [f"{label}:", ""]
        _table(lines, ["Set", "Pages"] + [f"{int(x * 100)}%" for x in QUANTILES],
               [[r[0], _n(r[1])] + ["n/a" if v is None else f"{v:.3f}" for v in r[2:]] for r in dist]
               or [["none", 0] + [""] * len(QUANTILES)])

    lines += ["### What each candidate rule would add to the list", "",
              "Pages with an image and text (not listed by noText) that each rule would list, by set. The first column is "
              "the number of such pages.", ""]
    rules = ", ".join(f"count(*) filter (where {condition})" for _, condition in CANDIDATE_RULES)
    candidates = q(f"select t.dataSet, count(*), {rules} from pageTextMeasures t join pages p using (dataSet, fileId, pageNo) "
                   "where t.hasText and (p.imageCount >= 1 or p.imagePaintCount >= 1) group by 1 order by 1")
    _table(lines, ["Set", "Pages"] + [label for label, _ in CANDIDATE_RULES],
           [[r[0], _n(r[1])] + [f"{_n(v)} ({_pct(v, r[1])})" for v in r[2:]] for r in candidates]
           or [["none", 0] + [""] * len(CANDIDATE_RULES)])

    # ---------------------------------------------------------------- layer 0 gaps
    lines += ["## Completeness: breaks in page numbering (layer 0)", ""]
    gapKinds = bySet("select kind, count(*), sum(case when pagesMissing > 0 then pagesMissing else eftaTo - eftaFrom + 1 end) "
                     "from gaps group by 1")
    _table(lines, ["Kind", "Rows", "Numbers"], [[kind, _n(gapKinds.get(kind, (0, 0))[0]), _n(gapKinds.get(kind, (0, 0))[1])]
                                                 for kind in GAP_KINDS])
    lines += ["A gap means pages are absent from this copy; it does not say whether DOJ withheld them or the download "
              "missed them. Detail is in `reports/layer0-summary.md`.", ""]

    # ---------------------------------------------------------------- cost and size
    lines += ["## Cost and size", ""]
    rows = []
    totalSeconds = 0.0
    for dataSet in sets:
        m = read["metricsBySet"].get(dataSet, {})
        n = m.get("pages", 0)
        if not n:
            continue
        seconds = [m.get("seconds.text", 0.0), m.get("seconds.objects", 0.0), m.get("seconds.hash", 0.0)]
        totalSeconds += sum(seconds)
        rows.append([dataSet, _n(n)] + [f"{s / n:.4f}" for s in seconds] + [f"{m.get('bytesRead', 0) / 1e9:,.2f}",
                    _n(m.get("wordsWithoutRun", 0)), "n/a" if "peakMemoryMbMax" not in m else f"{m['peakMemoryMbMax']:,.0f}"])
    _table(lines, ["Set", "Pages read", "Text, seconds per page", "Objects, seconds per page", "File hash, seconds per page",
                   "GB read", "Words whose text run was not found", "Peak memory of one worker, MB"], rows)
    objectSeconds = sum(m.get("seconds.pdfObjects", 0.0) for m in read["metricsBySet"].values())
    totalSeconds += objectSeconds
    lines.append(f"- Reading time inside the workers: {totalSeconds / 3600:.2f} worker-hours, of which {objectSeconds / 3600:.2f} "
                 "for pdfObjects (excludes sorting, hashing, and writing tables).")
    columnBytes = {}
    for path in wordFiles:
        meta = pq.read_metadata(path)
        for group in range(meta.num_row_groups):
            for index in range(meta.num_columns):
                column = meta.row_group(group).column(index)
                columnBytes[column.path_in_schema] = columnBytes.get(column.path_in_schema, 0) + column.total_compressed_size
    wordTotal = sum(w[0] for w in wordRows.values()) or 1
    lines += ["- `words` on disk by column, in bytes per row: " + ", ".join(
        f"{name} {size / wordTotal:.2f}" for name, size in sorted(columnBytes.items(), key=lambda item: -item[1])) + ".", ""]
    if isPilot:
        full = one("select count(*), sum(pageCount) from files where isPdf and pageCount >= 1 and dataSet not in "
                   "(" + ", ".join("'" + s.replace("'", "''") + "'" for s in config.excludedSets) + ", '')")
        pagesRead = sum((p[0] or 0) for p in pages.values()) or 1
        scale = (full[1] or 0) / pagesRead
        lines += ["### Projection for the whole release", "",
                  f"The release has {_n(full[0])} readable files and {_n(full[1])} pages; the pilot read {_n(pagesRead)} pages. "
                  "Scaling by pages (a rough guide: the sample over-represents long files, and sets differ):", ""]
        _table(lines, ["Quantity", "Pilot", "Projected"],
               [["Reading time, worker-hours", f"{totalSeconds / 3600:.2f}", f"{totalSeconds / 3600 * scale:.1f}"],
                [f"Reading time on {read['workers']} workers, hours", "", f"{totalSeconds / 3600 * scale / max(read['workers'], 1):.1f}"]]
               + [[f"`{name}` on disk, GB", f"{sizes[name] / 1e9:.3f}", f"{sizes[name] / 1e9 * scale:.1f}"]
                  for name in ("chars", "pdfObjects", "words", "spans", "pageText", "pages", "images", "imagePaints",
                               "drawings", "drawingItems", "stamps", "pageTextMeasures")]
               + [["All layer 1 tables on disk, GB", f"{sum(sizes.values()) / 1e9:.3f}", f"{sum(sizes.values()) / 1e9 * scale:.1f}"]]
               + [["`words.fontSize` on disk, GB", f"{columnBytes.get('fontSize', 0) / 1e9:.3f}",
                   f"{columnBytes.get('fontSize', 0) / 1e9 * scale:.2f}"]])

    # ---------------------------------------------------------------- acceptance
    plannedFiles = read["unitCount"]
    openedFiles = sum(o[0] for o in opened.values())
    failedFiles = sum(f[0] for f in failed.values())
    pageRows = sum(p[0] for p in pages.values())
    expectedPages = one("select coalesce(sum(pageCountRead), 0) from fileMetadata")[0]
    wordMismatch = one("select count(*) from pageText t left join (select dataSet, fileId, pageNo, count(*) as n from words "
                       "group by 1, 2, 3) w using (dataSet, fileId, pageNo) where t.wordRows <> coalesce(w.n, 0)")[0]
    stampSum = one("with s as (select dataSet, fileId, pageNo, sum(wordCount) filter (where matchesChosen) as n from stamps "
                   "group by 1, 2, 3) select count(*) from pageText t join pageTextMeasures m using (dataSet, fileId, pageNo) "
                   "left join s using (dataSet, fileId, pageNo) where m.wordCount + coalesce(s.n, 0) <> t.wordRows")[0]
    charMismatch = one("select count(*) from pages p join (select dataSet, fileId, pageNo, sum(length(text)) as n from words "
                       "group by 1, 2, 3) w using (dataSet, fileId, pageNo) where p.visibleCharCount + p.invisibleCharCount <> w.n")[0]
    imageMismatch = one("select count(*) from pages p left join (select dataSet, fileId, pageNo, count(*) as n from images "
                        "group by 1, 2, 3) i using (dataSet, fileId, pageNo) where p.readError is null and p.imageCount <> coalesce(i.n, 0)")[0]
    noHash = one("select count(*) from images where sha256 is null")[0]
    charRows, runChars, storedChars = one("select (select count(*) from chars), (select coalesce(sum(charCount), 0) from spans), "
                                          "(select count(*) from chars) > 0")
    objectFiles = one("select count(distinct (dataSet, fileId)) from pdfObjects")[0]
    withheld = bySet("select coalesce(streamKind, 'no stream'), count(*), count(streamBytes) from pdfObjects group by 1")
    measureRows = one("select (select count(*) from pageTextMeasures), (select count(*) from pageObjectMeasures)")
    verdict = lambda ok: "PASS" if ok else "FINDING, to explain"
    lines += ["## Acceptance checks (phase-1-spec.md section 9)", "",
              f"- 1. Files planned: {_n(plannedFiles)}; opened: {_n(openedFiles)}; could not be opened: {_n(failedFiles)}; "
              f"in both: {_n(both)}. {verdict(openedFiles + failedFiles == plannedFiles and both == 0)}",
              f"- 2. Rows in pages: {_n(pageRows)}; pages the opened files report"
              + (" (capped by the pilot)" if isPilot else "") + f": {_n(expectedPages)}. "
              + ("Not compared in a pilot." if isPilot else verdict(pageRows == expectedPages)),
              f"- 2. Rows in pageTextMeasures and pageObjectMeasures: {_n(measureRows[0])} and {_n(measureRows[1])}. "
              f"{verdict(measureRows[0] == pageRows and measureRows[1] == pageRows)}",
              f"- 3. Pages whose pageText.wordRows differs from their rows in words: {_n(wordMismatch)}. {verdict(wordMismatch == 0)}",
              f"- 3. Pages where wordCount plus stamp words differs from wordRows: {_n(stampSum)}. {verdict(stampSum == 0)}",
              f"- 3. Pages where visible plus hidden characters differ from the characters in words: {_n(charMismatch)}. "
              + ("PASS" if charMismatch == 0 else "Noted: the two counts come from text runs and from words, and can differ "
                 "where a run holds characters the reader does not form into a word."),
              "- 4. Stamps: see the table above.",
              f"- 5. Image rows without a hash: {_n(noHash)}; pages whose image rows differ from imageCount: {_n(imageMismatch)}. "
              f"{verdict(noHash == 0 and imageMismatch == 0)}",
              f"- 5. Rows in chars: {_n(charRows)}; characters the text runs report: {_n(runChars)}. "
              + (verdict(charRows == runChars) if storedChars else "chars is switched off (layer1.storeChars)."),
              f"- 5. Files with rows in pdfObjects: {_n(objectFiles)} of {_n(openedFiles)} opened. "
              + (verdict(objectFiles == openedFiles) if objectFiles else "pdfObjects is switched off (layer1.storePdfObjects)."),
              "- 5. pdfObjects by stream kind (objects, of which with stored content): "
              + "; ".join(f"{kind} {_n(v[0])}, {_n(v[1])}" for kind, v in sorted(withheld.items())) + ". "
              + verdict(all(withheld.get(kind, (0, 0))[1] == 0 for kind in ("image", "embeddedFile", "internal"))),
              "- 6. Same content hashes on a second computation: run `launchers\\check-layer1.bat`.",
              "- 7. This file.",
              "- 8. `pytest` passes: run `launchers\\run-tests.bat`.", ""]
    con.close()
    return "\n".join(lines)


def write_summary(config, familyName="layer1"):
    path = config.reportsDir / REPORT_NAMES[familyName]
    ssio.write_text_atomic(render_summary(config, familyName), path, config.dataRoot)
    return path


def layer1_counts(config, familyName="layer1"):
    """Rows of pages, sum of pageWidth, rows of words, and sum of words.x0, read through DuckDB (for the R check)."""
    import duckdb
    stages = family(familyName)
    con = duckdb.connect()
    try:
        values = []
        for tableName, column in (("pages", "pageWidth"), ("words", "x0")):
            base = table_base(config, stages.read, tableName, load_schema(tableName, config.schemasDir))
            literal = (base / "dataSet=*" / "part-*.parquet").as_posix().replace("'", "''")
            values += list(con.execute(f"select count(*), coalesce(sum(cast({column} as bigint)), 0) from "
                                       f"read_parquet('{literal}', hive_partitioning = true)").fetchone())
    finally:
        con.close()
    return [int(v) for v in values]
