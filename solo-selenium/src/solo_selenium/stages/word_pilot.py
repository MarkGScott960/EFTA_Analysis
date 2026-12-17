"""Word-extraction pilot (P0-10): size and time the words table before phase 1 commits to it.

Reads the S-1 sample (same drawing rules, same seed), extracts word positions with
page.get_text("words"), and writes them with the planned words schema (version 0)
under data/scoping/word-pilot/. The pilot tables are thrown away; only the report
(reports/word-pilot.md) is kept. No page is rendered and no text leaves data/.
"""
import collections
import csv
import random
import time

from .. import io as ssio
from ..ids import file_id_from_name
from ..runner import Part, PartResult, Stage, latest_complete_record
from ..schemas import load_schema

TEXT_SOURCE = "dojLayer"
ESTIMATE_STRATA = ("all", "random")      # strata that represent a set's files without a tilt to long files
WORD_COLUMNS = ("fileId", "pageNo", "blockNo", "lineNo", "wordNo", "text", "x0", "y0", "x1", "y1", "textSource")


def draw_sample(manifestPath, excludedSets, settings, seed):
    """The S-1 stratified sample: (dataSet, fileName, pages, stratum) tuples, and files per set.

    Same rules as scoping/profile_corpus.py: every file of a small set; in a large set
    perSet random files, longPerSet files over longFilePages pages, and runs of
    consecutive files. With the same manifest and seed it draws the same files.
    """
    bySet = collections.defaultdict(list)
    with open(manifestPath, newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            if record["dataset"] in excludedSets or record["isPdf"] != "1":
                continue
            pages = int(record["pages"])
            if pages > 0:
                bySet[record["dataset"]].append((record["filename"], pages))
    rng = random.Random(seed)
    sample = []
    for dataSet in sorted(bySet):
        files = sorted(bySet[dataSet])
        chosen = {}
        if len(files) <= settings["perSet"]:
            for fileName, pages in files:
                chosen[fileName] = (pages, "all")
        else:
            for fileName, pages in rng.sample(files, settings["perSet"]):
                chosen[fileName] = (pages, "random")
            longFiles = [item for item in files if item[1] > settings["longFilePages"]]
            for fileName, pages in rng.sample(longFiles, min(settings["longPerSet"], len(longFiles))):
                chosen.setdefault(fileName, (pages, "long"))
            for _ in range(settings["runs"]):
                start = rng.randrange(0, len(files) - settings["runLength"])
                for position in range(settings["runLength"]):
                    fileName, pages = files[start + position]
                    previous = chosen.get(fileName)
                    stratum = previous[1] if previous and previous[1] != "run" else "run"
                    chosen[fileName] = (pages, stratum)
        for fileName in sorted(chosen):
            sample.append((dataSet, fileName, chosen[fileName][0], chosen[fileName][1]))
    populations = {dataSet: (len(files), sum(pages for _, pages in files)) for dataSet, files in bySet.items()}
    return sample, populations


def extract_words(pymupdf, path, maxPages):
    """Return (columns without fileId, pagesRead) for one PDF. Opens the file read-only."""
    columns = {name: [] for name in WORD_COLUMNS if name not in ("fileId", "textSource")}
    with pymupdf.open(path) as doc:
        pagesRead = doc.page_count if maxPages is None else min(doc.page_count, maxPages)
        for index in range(pagesRead):
            for x0, y0, x1, y1, text, blockNo, lineNo, wordNo in doc[index].get_text("words"):
                columns["pageNo"].append(index + 1)
                columns["blockNo"].append(blockNo)
                columns["lineNo"].append(lineNo)
                columns["wordNo"].append(wordNo)
                columns["text"].append(text)
                columns["x0"].append(x0)
                columns["y0"].append(y0)
                columns["x1"].append(x1)
                columns["y1"].append(y1)
    return columns, pagesRead


class WordPilot(Stage):
    name = "wordPilot"
    layerDir = "scoping/word-pilot"
    tables = ("pilotWords",)
    parallel = True
    needsDataRoot = True
    configKeys = ("excludedSets", "seed", "filesPerPart", "maxPagesPerFile", "wordPilot")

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
        maxPages = config.wordPilot["maxPagesPerFile"]
        if config.maxPagesPerFile is not None:
            maxPages = min(maxPages, config.maxPagesPerFile)
        columns = {name: [] for name in WORD_COLUMNS}
        errors = []
        metrics = collections.Counter()
        for fileName, stratum in part.payload:
            group = "estimate" if stratum in ESTIMATE_STRATA else "other"
            started = time.perf_counter()
            try:
                words, pagesRead = extract_words(pymupdf, config.dataRoot / part.dataSet / fileName, maxPages)
            except Exception as exc:        # one bad file must not stop the run
                errors.append({"fileName": fileName, "errorType": type(exc).__name__, "errorText": str(exc)})
                continue
            seconds = time.perf_counter() - started
            count = len(words["text"])
            fileId = file_id_from_name(fileName)
            for name, values in words.items():
                columns[name].extend(values)
            columns["fileId"].extend([fileId] * count)
            columns["textSource"].extend([TEXT_SOURCE] * count)
            for prefix in ("all", group):
                metrics[f"{prefix}Files"] += 1
                metrics[f"{prefix}Pages"] += pagesRead
                metrics[f"{prefix}Words"] += count
                metrics[f"{prefix}Seconds"] += seconds
        return PartResult(tables={"pilotWords": columns}, errors=errors, metrics=dict(metrics))


def render_report(config):
    """reports/word-pilot.md from the newest complete pilot run. Aggregates only."""
    record = latest_complete_record(config, WordPilot.name)
    if record is None:
        raise FileNotFoundError("no complete word-pilot run found; run launchers\\run-word-pilot.bat first")
    sample, populations = draw_sample(config.manifestPath, config.excludedSets, config.wordPilot, config.seed)
    version = load_schema("pilotWords", config.schemasDir)["schemaVersion"]
    base = ssio.table_dir(config.dataDir, WordPilot.layerDir, "pilotWords", version)
    workers = record["workers"]
    cap = config.wordPilot["maxPagesPerFile"]

    lines = ["# Word-extraction pilot (P0-10)", "",
             f"Run `{record['runId']}`, started {record['startedAt']}, {workers} workers. "
             f"Libraries: " + ", ".join(f"{k} {v}" for k, v in sorted(record["libraryVersions"].items())) + ".", "",
             f"Sample: {len(sample):,} files drawn with the S-1 rules and seed {config.seed} "
             f"(expected {config.wordPilot['expectedSampleSize']:,}; "
             f"{'matches' if len(sample) == config.wordPilot['expectedSampleSize'] else 'DOES NOT MATCH'}). "
             f"Files read: {record['unitCount'] - record['errorCount']:,}; failed: {record['errorCount']:,}. "
             f"Long files were read to {cap} pages.", "",
             "Method: `page.get_text(\"words\")` on every page read, written as Parquet (zstd) with the "
             "pilot schema (`pilotWords`, version 0). Seconds are extraction time inside one worker, "
             "excluding the Parquet write. Rates per page come from the files drawn at random (or all "
             "files, in small sets), so that the extra long files in the sample do not tilt them. "
             "Bytes per row is the size of the set's part files divided by their rows. Projections "
             "multiply these rates by the page count of every PDF in the set with at least one page "
             "(from the manifest).", "",
             "| Set | Files read | Pages read | Words | Seconds per page | Words per page | "
             "Bytes per row | Pages in set | Projected rows | Projected GB | Projected hours, 1 worker |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    totals = collections.Counter()
    for dataSet in sorted(populations):
        metrics = record["metricsBySet"].get(dataSet, {})
        pagesInSet = populations[dataSet][1]
        diskBytes = sum(p.stat().st_size for p in (base / f"dataSet={dataSet}").glob("part-*.parquet"))
        estimatePages = metrics.get("estimatePages", 0)
        if not estimatePages:
            lines.append(f"| {dataSet} | 0 | 0 | 0 | | | | {pagesInSet:,} | | | |")
            continue
        secondsPerPage = metrics["estimateSeconds"] / estimatePages
        wordsPerPage = metrics["estimateWords"] / estimatePages
        bytesPerRow = diskBytes / metrics["allWords"] if metrics.get("allWords") else 0.0
        rows = wordsPerPage * pagesInSet
        gigabytes = rows * bytesPerRow / 1e9
        hours = secondsPerPage * pagesInSet / 3600
        totals.update(files=metrics["allFiles"], pages=metrics["allPages"], words=metrics["allWords"],
                      pagesInSet=pagesInSet, rows=rows, gigabytes=gigabytes, hours=hours, diskBytes=diskBytes)
        lines.append(f"| {dataSet} | {metrics['allFiles']:,} | {metrics['allPages']:,} | {metrics['allWords']:,} | "
                     f"{secondsPerPage:.4f} | {wordsPerPage:,.1f} | {bytesPerRow:.2f} | {pagesInSet:,} | "
                     f"{rows:,.0f} | {gigabytes:.2f} | {hours:.2f} |")
    lines.append(f"| Total | {totals['files']:,} | {totals['pages']:,} | {totals['words']:,} | | | | "
                 f"{totals['pagesInSet']:,} | {totals['rows']:,.0f} | {totals['gigabytes']:.2f} | "
                 f"{totals['hours']:.2f} |")
    wallHours = totals["hours"] / workers if workers else totals["hours"]
    lines += ["",
              f"- Pilot tables on disk: {totals['diskBytes'] / 1e6:,.1f} MB for {totals['words']:,} rows.",
              f"- Projected `words` table for the whole release: about {totals['rows'] / 1e6:,.0f} million rows "
              f"and {totals['gigabytes']:.1f} GB.",
              f"- Projected extraction time: about {totals['hours']:.1f} worker-hours, or {wallHours:.1f} hours "
              f"on {workers} workers if they scale evenly (disk reads may not).", "",
              "## Limits", "",
              "- The large sets are sampled, so their rates carry sampling error.",
              f"- Pages beyond page {cap} of a long file were not read; the projection assumes they "
              "resemble the pages that were.",
              "- Small sets have few rows, so fixed file overhead inflates their bytes per row.",
              "- Time excludes sorting, hashing, and writing, which the full stage also pays.", "",
              "## Decision this feeds (phase-0-spec.md section 10)", "",
              "If the projection is under about 50 GB and a few hours, phase 1 stores `words` for every "
              "set as decided in D2. If it is far larger, Mark chooses between storing it anyway, storing "
              "it compressed by line with word offsets, or a two-pass design. The decision is recorded in "
              "`scope.md`.", "",
              f"Projection: {totals['gigabytes']:.1f} GB and {wallHours:.1f} hours on {workers} workers. "
              f"Under 50 GB: {'yes' if totals['gigabytes'] < 50 else 'no'}.", ""]
    return "\n".join(lines)


def write_report(config):
    path = config.reportsDir / "word-pilot.md"
    ssio.write_text_atomic(render_report(config), path, config.dataRoot)
    return path
