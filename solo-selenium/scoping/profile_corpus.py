#!/usr/bin/env python3
"""
profile_corpus.py  --  scoping step S-1: profile a sample of the raw release (READ-ONLY on the data).

Purpose: answer the scope questions that cannot be settled on paper.
  - What is a document? Pages per file, where email headers start inside files, what follows
    a file that lists attachments.
  - What does a page offer? Text layer, Bates stamp, images, annotations, vector drawings.
  - Which labels (From:, Caller:, ...) exist, so non-email channels can be discovered.
  - How are dates written (time zone present or not)?
  - How long will a full run take, and how big is a word-level store?

Privacy: the outputs hold counts, flags, label words, and software names only.
No page text, addresses, subjects, or header values are written anywhere.
One caveat: the label inventory records short phrases that precede a colon at the start
of a line. In a chat or transcript format a speaker's name can be such a phrase, so the
outputs are treated as personal data and stay in the git-ignored data/ folder.

It never writes inside the data root. Outputs go to solo-selenium/data/scoping/ (git-ignored).

Requires: Python 3.9+ and PyMuPDF  (python -m pip install pymupdf)

Usage (Windows PowerShell, from this folder):
  python profile_corpus.py
  python profile_corpus.py --perSet 500 --runs 30      # smaller, faster
  python profile_corpus.py --limit 200                 # smoke test
"""
import argparse
import collections
import csv
import os
import random
import re
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_ROOT = r"C:\Users\markg\DOJ_Emails\Downloads"
DEFAULT_MANIFEST = os.path.join(HERE, "..", "..", "audit-log", "outputs", "manifest.csv")
DEFAULT_OUT_DIR = os.path.join(HERE, "..", "data", "scoping")
EXCLUDED_SETS = ("Data_Set_00",)
MAX_PAGES_READ = 300          # long files: read only the first N pages
DRAWING_PAGES = 3             # vector-drawing check on the first N pages only
LONG_FILE_PAGES = 20
MIN_FILES_FOR_LABEL = 5       # a label is reported only if it appears in this many sampled files
TOP_LINES = 15                # a header starting within this many non-blank lines is "top of page"

FILE_COLUMNS = [
    "dataSet", "fileName", "stratum", "runId", "runPos", "pages", "pagesRead", "seconds", "error",
    "producer", "creator", "creationDate", "hasTitle", "hasAuthor",
    "pageWidth", "pageHeight", "distinctPageSizes", "rotatedPages",
    "charsTotal", "wordsTotal", "alphaWordShare", "pagesNoText",
    "pagesExpectedBates", "pagesAnyBates",
    "imagesTotal", "pagesFullImage", "pagesNoImage",
    "annotsTotal", "annotTypes", "linksTotal",
    "drawingsChecked", "darkRectsChecked", "invisibleTextShareP1",
    "headerBlocks", "headersTopOfPage", "headersMidPage", "firstHeaderPage",
    "pagesWithHeaderStart", "headersSameLine", "headersSplitLine",
    "attachmentLabels", "dateRfcOffset", "dateTzAbbrev", "dateNoTz", "dateBlank",
]
PAGE_COLUMNS = ["dataSet", "fileName", "pageNum", "chars", "words", "images", "fullImage",
                "expectedBates", "headerStarts", "headerAtTop"]

BATES_RE = re.compile(r"EFTA\s?(\d{8})")
HEADER_LABEL_RE = re.compile(r"^\s*(From|To|Sent|Date|Subject|Cc|Bcc)\s*:\s*(.*)$", re.I)
ATTACH_RE = re.compile(r"^\s*Attachments?\s*:\s*(.*)$", re.I)
ANY_LABEL_RE = re.compile(r"^\s*([A-Za-z][A-Za-z /#\-]{1,24}?)\s*:(\s|$)")
EXT_RE = re.compile(r"\.([A-Za-z0-9]{2,5})\b")
TZ_OFFSET_RE = re.compile(r"[+-]\d{4}\b")
TZ_ABBREV_RE = re.compile(r"\b(GMT|UTC|EST|EDT|CST|CDT|MST|MDT|PST|PDT|BST|CET|CEST)\b")
WORD_RE = re.compile(r"^[A-Za-z]{2,15}$")


def load_pymupdf():
    try:
        import pymupdf
    except ImportError:
        import fitz as pymupdf
    return pymupdf


def find_headers(lines):
    """Approximate email header blocks on one page.

    A block is a From: label followed within 8 lines by To:, Sent:, Date:, or Subject:.
    Returns a list of (nonBlankLineIndex, sameLineLayout, dateValue).
    This is a profiling heuristic, not the production parser.
    """
    found = []
    nonBlankIndex = -1
    count = len(lines)
    for index, line in enumerate(lines):
        if line.strip():
            nonBlankIndex += 1
        match = HEADER_LABEL_RE.match(line)
        if not match or match.group(1).lower() != "from":
            continue
        sameLine = bool(match.group(2).strip())
        partner = False
        dateValue = None
        for offset in range(1, 9):
            if index + offset >= count:
                break
            nextMatch = HEADER_LABEL_RE.match(lines[index + offset])
            if not nextMatch:
                continue
            name = nextMatch.group(1).lower()
            if name == "from":
                break
            partner = True
            if name in ("sent", "date") and dateValue is None:
                dateValue = nextMatch.group(2).strip()
                if not dateValue and index + offset + 1 < count:
                    dateValue = lines[index + offset + 1].strip()
        if partner:
            found.append((nonBlankIndex, sameLine, dateValue))
    return found


def classify_date(value):
    if not value:
        return "dateBlank"
    if TZ_OFFSET_RE.search(value):
        return "dateRfcOffset"
    if TZ_ABBREV_RE.search(value):
        return "dateTzAbbrev"
    return "dateNoTz"


def profile_file(task):
    """Return (fileRow, pageRows, labelSet, extCounter). Never raises."""
    dataRoot, dataSet, fileName, pages, stratum, runId, runPos = task
    row = {name: "" for name in FILE_COLUMNS}
    row.update(dataSet=dataSet, fileName=fileName, stratum=stratum, runId=runId, runPos=runPos,
               pages=pages)
    pageRows = []
    labels = set()
    exts = collections.Counter()
    started = time.time()
    try:
        pymupdf = load_pymupdf()
        try:
            eftaStart = int(re.search(r"(\d{8})", fileName).group(1))
        except Exception:
            eftaStart = None
        doc = pymupdf.open(os.path.join(dataRoot, dataSet, fileName))
        try:
            meta = doc.metadata or {}
            row["producer"] = (meta.get("producer") or "")[:60]
            row["creator"] = (meta.get("creator") or "")[:60]
            row["creationDate"] = (meta.get("creationDate") or "")[:25]
            row["hasTitle"] = int(bool((meta.get("title") or "").strip()))
            row["hasAuthor"] = int(bool((meta.get("author") or "").strip()))
            counts = collections.Counter()
            sizes = set()
            annotTypes = collections.Counter()
            alphaWords = 0
            firstHeaderPage = 0
            pagesRead = min(len(doc), MAX_PAGES_READ)
            for pageIndex in range(pagesRead):
                page = doc[pageIndex]
                rect = page.rect
                sizes.add((round(rect.width), round(rect.height)))
                if pageIndex == 0:
                    row["pageWidth"] = round(rect.width)
                    row["pageHeight"] = round(rect.height)
                if page.rotation:
                    counts["rotatedPages"] += 1
                text = page.get_text("text") or ""
                lines = text.splitlines()
                words = text.split()
                batesNumbers = [int(found) for found in BATES_RE.findall(text)]
                expected = int(eftaStart is not None and (eftaStart + pageIndex) in batesNumbers)
                bodyChars = len(BATES_RE.sub("", text).strip())
                counts["charsTotal"] += len(text)
                counts["wordsTotal"] += len(words)
                alphaWords += sum(1 for word in words if WORD_RE.match(word))
                counts["pagesNoText"] += int(bodyChars <= 20)
                counts["pagesExpectedBates"] += expected
                counts["pagesAnyBates"] += int(bool(batesNumbers))
                pageArea = max(rect.width * rect.height, 1.0)
                imageInfo = page.get_image_info()
                fullImage = 0
                for info in imageInfo:
                    box = info.get("bbox") or (0, 0, 0, 0)
                    if (box[2] - box[0]) * (box[3] - box[1]) >= 0.8 * pageArea:
                        fullImage = 1
                counts["imagesTotal"] += len(imageInfo)
                counts["pagesFullImage"] += fullImage
                counts["pagesNoImage"] += int(not imageInfo)
                for annot in page.annots() or []:
                    counts["annotsTotal"] += 1
                    annotTypes[annot.type[1]] += 1
                counts["linksTotal"] += len(page.get_links())
                if pageIndex < DRAWING_PAGES:
                    for drawing in page.get_drawings():
                        counts["drawingsChecked"] += 1
                        fill = drawing.get("fill")
                        box = drawing.get("rect")
                        if fill and max(fill) < 0.2 and box is not None \
                                and box.width >= 20 and box.height >= 6:
                            counts["darkRectsChecked"] += 1
                if pageIndex == 0:
                    try:
                        spans = page.get_texttrace()
                        if spans:
                            hidden = sum(1 for span in spans if span.get("type") == 3)
                            row["invisibleTextShareP1"] = round(hidden / len(spans), 3)
                    except Exception:
                        pass
                headers = find_headers(lines)
                headerAtTop = 0
                for lineIndex, sameLine, dateValue in headers:
                    counts["headerBlocks"] += 1
                    if lineIndex < TOP_LINES:
                        counts["headersTopOfPage"] += 1
                        headerAtTop = 1
                    else:
                        counts["headersMidPage"] += 1
                    counts["headersSameLine" if sameLine else "headersSplitLine"] += 1
                    counts[classify_date(dateValue)] += 1
                if headers:
                    counts["pagesWithHeaderStart"] += 1
                    if not firstHeaderPage:
                        firstHeaderPage = pageIndex + 1
                for line in lines:
                    attach = ATTACH_RE.match(line)
                    if attach:
                        counts["attachmentLabels"] += 1
                        for ext in EXT_RE.findall(attach.group(1)):
                            exts[ext.lower()] += 1
                    label = ANY_LABEL_RE.match(line)
                    if label:
                        labels.add(" ".join(label.group(1).lower().split()))
                pageRows.append({"dataSet": dataSet, "fileName": fileName, "pageNum": pageIndex + 1,
                                 "chars": bodyChars, "words": len(words), "images": len(imageInfo),
                                 "fullImage": fullImage, "expectedBates": expected,
                                 "headerStarts": len(headers), "headerAtTop": headerAtTop})
            for name in ("rotatedPages", "charsTotal", "wordsTotal", "pagesNoText",
                         "pagesExpectedBates", "pagesAnyBates", "imagesTotal", "pagesFullImage",
                         "pagesNoImage", "annotsTotal", "linksTotal", "drawingsChecked",
                         "darkRectsChecked", "headerBlocks", "headersTopOfPage", "headersMidPage",
                         "pagesWithHeaderStart", "headersSameLine", "headersSplitLine",
                         "attachmentLabels", "dateRfcOffset", "dateTzAbbrev", "dateNoTz",
                         "dateBlank"):
                row[name] = counts[name]
            row["pagesRead"] = pagesRead
            row["distinctPageSizes"] = len(sizes)
            row["firstHeaderPage"] = firstHeaderPage
            row["alphaWordShare"] = round(alphaWords / counts["wordsTotal"], 3) if counts["wordsTotal"] else ""
            row["annotTypes"] = ";".join(f"{name}={count}" for name, count in sorted(annotTypes.items()))
        finally:
            doc.close()
    except Exception as exc:
        row["error"] = (type(exc).__name__ + ": " + str(exc))[:200].replace("\n", " ")
    row["seconds"] = round(time.time() - started, 4)
    return row, pageRows, labels, exts


def draw_sample(manifestPath, perSet, longPerSet, runs, runLength, seed):
    """Stratified sample from the manifest. Returns a list of tasks without dataRoot."""
    bySet = collections.defaultdict(list)
    with open(manifestPath, newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            if record["dataset"] in EXCLUDED_SETS or record["isPdf"] != "1":
                continue
            pages = int(record["pages"])
            if pages > 0:
                bySet[record["dataset"]].append((record["filename"], pages))
    rng = random.Random(seed)
    tasks = []
    for dataSet in sorted(bySet):
        files = sorted(bySet[dataSet])
        chosen = {}
        if len(files) <= perSet:
            for fileName, pages in files:
                chosen[fileName] = (pages, "all", "", "")
        else:
            for fileName, pages in rng.sample(files, perSet):
                chosen[fileName] = (pages, "random", "", "")
            longFiles = [item for item in files if item[1] > LONG_FILE_PAGES]
            for fileName, pages in rng.sample(longFiles, min(longPerSet, len(longFiles))):
                chosen.setdefault(fileName, (pages, "long", "", ""))
            for runIndex in range(runs):
                start = rng.randrange(0, len(files) - runLength)
                runId = f"{dataSet[-2:]}-{runIndex:03d}"
                for position in range(runLength):
                    fileName, pages = files[start + position]
                    previous = chosen.get(fileName)
                    stratum = previous[1] if previous and previous[1] != "run" else "run"
                    chosen[fileName] = (pages, stratum, runId, position)
        for fileName in sorted(chosen):
            pages, stratum, runId, runPos = chosen[fileName]
            tasks.append((dataSet, fileName, pages, stratum, runId, runPos))
    return tasks, {dataSet: len(files) for dataSet, files in bySet.items()}


def percent(part, whole):
    return f"{100.0 * part / whole:.1f}%" if whole else "n/a"


def number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def write_summary(path, fileRows, labelFiles, extCounts, populations, args, elapsed):
    bySet = collections.defaultdict(list)
    for row in fileRows:
        bySet[row["dataSet"]].append(row)
    out = []
    add = out.append
    add("# Corpus profile (scoping step S-1)")
    add("")
    add(f"Sample seed {args.seed}; perSet {args.perSet}; long files per set {args.longPerSet}; "
        f"runs {args.runs} x {args.runLength}; pages read per file capped at {MAX_PAGES_READ}.")
    add(f"Files profiled: {len(fileRows):,} in {elapsed / 60:.1f} minutes with {args.workers} workers.")
    add("Rates below mix strata (random, long, run) unless a table says otherwise. "
        "Header counts come from a rough heuristic, not the production parser.")
    add("")

    add("## 1. Sample and errors")
    add("")
    add("| Set | Files in set | Sampled | random or all | long | run | Errors |")
    add("|---|---|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = bySet[dataSet]
        strata = collections.Counter(row["stratum"] for row in rows)
        add(f"| {dataSet[-2:]} | {populations.get(dataSet, 0):,} | {len(rows):,} | "
            f"{strata['random'] + strata['all']:,} | {strata['long']:,} | {strata['run']:,} | "
            f"{sum(1 for row in rows if row['error']):,} |")
    add("")

    add("## 2. What a page offers (all pages read)")
    add("")
    add("| Set | Pages read | No text | Expected Bates on page | Any Bates | Full-page image | No image | "
        "Words per page | Alphabetic word share | Annotations | Links |")
    add("|---|---|---|---|---|---|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"]]
        pagesRead = sum(number(row["pagesRead"]) for row in rows)
        total = lambda name: sum(number(row[name]) for row in rows)
        shares = [number(row["alphaWordShare"]) for row in rows if row["alphaWordShare"] != ""]
        add(f"| {dataSet[-2:]} | {pagesRead:,.0f} | {percent(total('pagesNoText'), pagesRead)} | "
            f"{percent(total('pagesExpectedBates'), pagesRead)} | {percent(total('pagesAnyBates'), pagesRead)} | "
            f"{percent(total('pagesFullImage'), pagesRead)} | {percent(total('pagesNoImage'), pagesRead)} | "
            f"{total('wordsTotal') / pagesRead if pagesRead else 0:,.0f} | "
            f"{sum(shares) / len(shares) if shares else 0:.2f} | {total('annotsTotal'):,.0f} | "
            f"{total('linksTotal'):,.0f} |")
    add("")

    add("## 3. Redaction and text-layer signals")
    add("")
    add(f"Vector drawings are checked on the first {DRAWING_PAGES} pages of each file. A dark rectangle is a "
        "filled vector shape at least 20 by 6 points with a near-black fill. If these are near zero, "
        "redactions are burned into the page image and only image-based detection can find them.")
    add("")
    add("| Set | Files with any vector drawing | Files with a dark rectangle | Files with annotations | "
        "Mean invisible-text share, page 1 | Distinct page sizes > 1 | Files with rotated pages |")
    add("|---|---|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"]]
        count = len(rows)
        has = lambda name: sum(1 for row in rows if number(row[name]) > 0)
        hidden = [number(row["invisibleTextShareP1"]) for row in rows if row["invisibleTextShareP1"] != ""]
        add(f"| {dataSet[-2:]} | {percent(has('drawingsChecked'), count)} | {percent(has('darkRectsChecked'), count)} | "
            f"{percent(has('annotsTotal'), count)} | {sum(hidden) / len(hidden) if hidden else 0:.2f} | "
            f"{percent(sum(1 for row in rows if number(row['distinctPageSizes']) > 1), count)} | "
            f"{percent(has('rotatedPages'), count)} |")
    add("")
    annotTotals = collections.Counter()
    for row in fileRows:
        for part in (row["annotTypes"] or "").split(";"):
            if "=" in part:
                name, count = part.split("=")
                annotTotals[name] += int(count)
    add("Annotation types: " + (", ".join(f"{name} {count:,}" for name, count in annotTotals.most_common()) or "none"))
    add("")

    add("## 4. PDF metadata")
    add("")
    for field in ("producer", "creator"):
        add(f"Top {field} values (share of sampled files):")
        add("")
        add("| Set | Value | Share |")
        add("|---|---|---|")
        for dataSet in sorted(bySet):
            rows = [row for row in bySet[dataSet] if not row["error"]]
            values = collections.Counter(row[field] or "(blank)" for row in rows)
            for value, count in values.most_common(3):
                add(f"| {dataSet[-2:]} | {value.replace('|', '/')} | {percent(count, len(rows))} |")
        add("")
    add("| Set | Has title | Has author | Creation-date years seen |")
    add("|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"]]
        years = collections.Counter()
        for row in rows:
            match = re.search(r"(19|20)\d{2}", row["creationDate"] or "")
            years[match.group(0) if match else "none"] += 1
        add(f"| {dataSet[-2:]} | {percent(sum(number(row['hasTitle']) for row in rows), len(rows))} | "
            f"{percent(sum(number(row['hasAuthor']) for row in rows), len(rows))} | "
            f"{', '.join(f'{year} ({count})' for year, count in years.most_common(4))} |")
    add("")

    add("## 5. The document unit: headers inside files (random and all strata only)")
    add("")
    add("| Set | Files | No header | 1 header | 2 to 5 | 6 or more | First header not on page 1 | "
        "Files with 2+ top-of-page headers | Top-of-page headers | Mid-page headers |")
    add("|---|---|---|---|---|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"] and row["stratum"] in ("random", "all")]
        count = len(rows)
        blocks = [number(row["headerBlocks"]) for row in rows]
        add(f"| {dataSet[-2:]} | {count:,} | {percent(sum(1 for value in blocks if value == 0), count)} | "
            f"{percent(sum(1 for value in blocks if value == 1), count)} | "
            f"{percent(sum(1 for value in blocks if 2 <= value <= 5), count)} | "
            f"{percent(sum(1 for value in blocks if value >= 6), count)} | "
            f"{percent(sum(1 for row in rows if number(row['firstHeaderPage']) > 1), count)} | "
            f"{percent(sum(1 for row in rows if number(row['headersTopOfPage']) >= 2), count)} | "
            f"{sum(number(row['headersTopOfPage']) for row in rows):,.0f} | "
            f"{sum(number(row['headersMidPage']) for row in rows):,.0f} |")
    add("")
    add("Reading: many files with two or more top-of-page headers means one file can hold several "
        "documents. Mid-page headers are mostly quoted or forwarded messages.")
    add("")
    add("Long files (more than 20 pages), same measures:")
    add("")
    add("| Set | Long files | No header | Mean header blocks | Mean pages with a header start | Mean pages read |")
    add("|---|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"] and number(row["pages"]) > LONG_FILE_PAGES]
        if not rows:
            continue
        count = len(rows)
        mean = lambda name: sum(number(row[name]) for row in rows) / count
        add(f"| {dataSet[-2:]} | {count:,} | {percent(sum(1 for row in rows if number(row['headerBlocks']) == 0), count)} | "
            f"{mean('headerBlocks'):.1f} | {mean('pagesWithHeaderStart'):.1f} | {mean('pagesRead'):.0f} |")
    add("")

    add("## 6. Attachments and neighbors (run stratum: consecutive files)")
    add("")
    add("| Set | Run pairs | Next file has no header, after a file listing attachments | "
        "Next file has no header, after a file listing none | Files listing attachments |")
    add("|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        runs = collections.defaultdict(dict)
        for row in bySet[dataSet]:
            if row["runId"] != "" and not row["error"]:
                runs[row["runId"]][int(row["runPos"])] = row
        after = collections.Counter()
        pairs = 0
        for members in runs.values():
            for position in sorted(members):
                following = members.get(position + 1)
                if following is None:
                    continue
                pairs += 1
                listed = "withAttachment" if number(members[position]["attachmentLabels"]) > 0 else "without"
                after[listed] += 1
                if number(following["headerBlocks"]) == 0:
                    after[listed + "NoHeader"] += 1
        rows = [row for row in bySet[dataSet] if not row["error"]]
        add(f"| {dataSet[-2:]} | {pairs:,} | "
            f"{percent(after['withAttachmentNoHeader'], after['withAttachment'])} of {after['withAttachment']:,} | "
            f"{percent(after['withoutNoHeader'], after['without'])} of {after['without']:,} | "
            f"{percent(sum(1 for row in rows if number(row['attachmentLabels']) > 0), len(rows))} |")
    add("")
    add("Reading: if the first rate is well above the second, attachments are produced as the files "
        "that follow their email, and the document table needs a parent link.")
    add("")
    add("Attachment extensions named on Attachments: lines: "
        + (", ".join(f"{ext} {count:,}" for ext, count in extCounts.most_common(15)) or "none"))
    add("")

    add("## 7. Header layout and date formats")
    add("")
    add("| Set | Header blocks | Value on label line | Value on next line | Date with numeric offset | "
        "Date with zone abbreviation | Date with no zone | Date blank |")
    add("|---|---|---|---|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"]]
        total = lambda name: sum(number(row[name]) for row in rows)
        blocks = total("headerBlocks")
        add(f"| {dataSet[-2:]} | {blocks:,.0f} | {percent(total('headersSameLine'), blocks)} | "
            f"{percent(total('headersSplitLine'), blocks)} | {percent(total('dateRfcOffset'), blocks)} | "
            f"{percent(total('dateTzAbbrev'), blocks)} | {percent(total('dateNoTz'), blocks)} | "
            f"{percent(total('dateBlank'), blocks)} |")
    add("")

    add("## 8. Label inventory (discovers non-email formats)")
    add("")
    add(f"A label is a short phrase followed by a colon at the start of a line. Shown: labels found in at "
        f"least {MIN_FILES_FOR_LABEL} sampled files of a set, top 40 per set, with the number of files.")
    add("")
    for dataSet in sorted(labelFiles):
        shown = [(label, count) for label, count in labelFiles[dataSet].most_common(40)
                 if count >= MIN_FILES_FOR_LABEL]
        add(f"- Set {dataSet[-2:]}: " + (", ".join(f"{label} ({count})" for label, count in shown) or "none"))
    add("")

    add("## 9. Run-time and storage estimates")
    add("")
    add("| Set | Seconds per page (one worker) | Words per page | Estimated words in whole set |")
    add("|---|---|---|---|")
    for dataSet in sorted(bySet):
        rows = [row for row in bySet[dataSet] if not row["error"] and row["stratum"] in ("random", "all")]
        pagesRead = sum(number(row["pagesRead"]) for row in rows)
        seconds = sum(number(row["seconds"]) for row in rows)
        words = sum(number(row["wordsTotal"]) for row in rows)
        allPages = sum(number(row["pages"]) for row in rows)
        scale = populations.get(dataSet, 0) / len(rows) if rows else 0
        add(f"| {dataSet[-2:]} | {seconds / pagesRead if pagesRead else 0:.4f} | "
            f"{words / pagesRead if pagesRead else 0:,.0f} | "
            f"{(words / pagesRead if pagesRead else 0) * allPages * scale:,.0f} |")
    add("")
    add("The last column sizes a word-level table (one row per word with its position).")
    add("")
    with open(path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(out))


def main():
    parser = argparse.ArgumentParser(description="Profile a sample of the raw DOJ release (read-only).")
    parser.add_argument("--dataRoot", default=DEFAULT_DATA_ROOT)
    parser.add_argument("--manifest", default=DEFAULT_MANIFEST)
    parser.add_argument("--outDir", default=DEFAULT_OUT_DIR)
    parser.add_argument("--perSet", type=int, default=2000, help="random files per large set")
    parser.add_argument("--longPerSet", type=int, default=200, help="extra files with more than 20 pages")
    parser.add_argument("--runs", type=int, default=150, help="runs of consecutive files per large set")
    parser.add_argument("--runLength", type=int, default=10)
    parser.add_argument("--seed", type=int, default=20261215)
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 2) - 1))
    parser.add_argument("--limit", type=int, default=0, help="profile only the first N sampled files")
    args = parser.parse_args()

    try:
        load_pymupdf()
    except ImportError:
        sys.exit("PyMuPDF is not installed. Run:  python -m pip install pymupdf")
    dataRoot = os.path.abspath(args.dataRoot)
    outDir = os.path.abspath(args.outDir)
    manifestPath = os.path.abspath(args.manifest)
    if not os.path.isdir(dataRoot):
        sys.exit("Data root not found: " + dataRoot)
    if not os.path.isfile(manifestPath):
        sys.exit("Manifest not found: " + manifestPath)
    if os.path.commonpath([dataRoot, outDir]) == dataRoot:
        sys.exit("Refusing to write inside the data root. Choose another --outDir.")
    os.makedirs(outDir, exist_ok=True)

    print("Reading manifest and drawing the sample ...")
    sample, populations = draw_sample(manifestPath, args.perSet, args.longPerSet, args.runs,
                                      args.runLength, args.seed)
    if args.limit:
        sample = sample[:args.limit]
    tasks = [(dataRoot,) + item for item in sample]
    print(f"Files to profile: {len(tasks):,} | workers: {args.workers}")

    filesPath = os.path.join(outDir, "profile-files.csv")
    pagesPath = os.path.join(outDir, "profile-pages.csv")
    fileRows = []
    labelFiles = collections.defaultdict(collections.Counter)
    extCounts = collections.Counter()
    started = time.time()
    with open(filesPath, "w", newline="", encoding="utf-8") as fileHandle, \
            open(pagesPath, "w", newline="", encoding="utf-8") as pageHandle:
        fileWriter = csv.DictWriter(fileHandle, fieldnames=FILE_COLUMNS)
        pageWriter = csv.DictWriter(pageHandle, fieldnames=PAGE_COLUMNS)
        fileWriter.writeheader()
        pageWriter.writeheader()
        with Pool(args.workers) as pool:
            try:
                for row, pageRows, labels, exts in pool.imap_unordered(profile_file, tasks, chunksize=16):
                    fileWriter.writerow(row)
                    pageWriter.writerows(pageRows)
                    fileRows.append(row)
                    for label in labels:
                        labelFiles[row["dataSet"]][label] += 1
                    extCounts.update(exts)
                    if len(fileRows) % 1000 == 0:
                        rate = len(fileRows) / (time.time() - started)
                        print(f"  {len(fileRows):,} / {len(tasks):,}  "
                              f"(about {(len(tasks) - len(fileRows)) / rate / 60:.0f} min left)", flush=True)
            except KeyboardInterrupt:
                pool.terminate()
                sys.exit("Interrupted. Nothing to resume; re-run to start over.")
    elapsed = time.time() - started
    summaryPath = os.path.join(outDir, "profile-summary.md")
    write_summary(summaryPath, fileRows, labelFiles, extCounts, populations, args, elapsed)
    print(f"Done: {len(fileRows):,} files in {elapsed / 60:.1f} min")
    print("Summary:", summaryPath)


if __name__ == "__main__":
    main()
