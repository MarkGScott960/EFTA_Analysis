"""Draw and freeze a review sample (decision record 2026-12-17, section 3c, R6).

By data set: files are sampled without replacement, then one page of each sampled file. Where
a set has fewer eligible files than pages wanted, every eligible file is used and several pages
are drawn from each. Only included files with no listed page are eligible, and every drawn page is passed through
the protected-page gate again before the sample is written. The draw uses hashes of the
seed, the sample ID, and each key, so it is the same on every machine and every version.

A sample is written once under data/labels/samples and never rewritten. It records the
inclusion probability of every page, so results can be weighted, and the counts that show
how much the "no listed page" rule narrowed each set. It is exploratory: not one of the
validation samples V1 to V9.
"""
import hashlib
import math
import re

import pyarrow as pa

from .. import io as ssio
from ..protected import assert_no_protected, family, load_protected
from ..runner import RunnerError, latest_complete_record, table_base, utc_now
from ..schemas import load_schema
from . import TOOL_VERSION, review_settings
from .labels import sample_path

SAMPLE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
REPEAT_GAP_MIN, REPEAT_GAP_SPREAD = 20, 40
PURPOSE = "exploratory; not a validation sample of scope-decisions.md D3"


def _rank(*parts):
    """A whole number that depends only on the parts; used to order and to pick."""
    return int.from_bytes(hashlib.sha256("|".join(str(p) for p in parts).encode("utf-8")).digest()[:8], "big")


def page_quotas(pageCounts, perSet):
    """How many pages to draw from each file, given the files in drawing order.

    With perSet files or more: one page from each of the first perSet files. With fewer: every file
    is used and the perSet pages are shared out as evenly as the files' lengths allow, the earlier
    files in the order taking the remainder (ruled 2026-12-17: several pages per clean file where a
    set has too few clean files).
    """
    if len(pageCounts) >= perSet:
        return [1] * perSet + [0] * (len(pageCounts) - perSet)
    quotas = [0] * len(pageCounts)
    left = min(perSet, sum(pageCounts))
    while left > 0:
        open_ = [i for i, pages in enumerate(pageCounts) if quotas[i] < pages]
        share = max(1, left // len(open_))
        for i in open_:
            give = min(share, pageCounts[i] - quotas[i], left)
            quotas[i] += give
            left -= give
            if left == 0:
                break
    return quotas


def layer1_runs(config, familyName):
    stages = family(familyName)
    records = {"read": latest_complete_record(config, stages.read.name),
               "derive": latest_complete_record(config, stages.derive.name),
               "protected": latest_complete_record(config, stages.protected.name)}
    return {name: (record or {}).get("runId") for name, record in records.items()}


def draw_sample(config, sampleId, kind="wordBoxes", familyName="layer1", perSet=None):
    """Draw the sample, write it, and return its path. Refuses to replace an existing sample."""
    import duckdb
    if not SAMPLE_ID_RE.match(sampleId or ""):
        raise RunnerError("A sample ID is lower-case letters, digits, and hyphens, at most 40 characters.")
    path = sample_path(config, sampleId)
    if path.exists():
        raise RunnerError(f"Sample {sampleId} already exists ({path}). A sample is frozen; choose another ID.")
    settings = review_settings(config)
    perSet = settings["perSet"] if perSet is None else int(perSet)
    stages = family(familyName)
    _, listed = load_protected(config, familyName)             # fails closed: no list, no sample
    pagesBase = table_base(config, stages.read, "pages", load_schema("pages", config.schemasDir))
    filesBase = ssio.table_dir(config.dataDir, stages.read.layer0Dir, "files",
                               load_schema("files", config.schemasDir)["schemaVersion"])
    files = ssio.read_table_dir(filesBase, columns=["dataSet", "fileId", "included"])
    con = duckdb.connect()
    try:
        con.register("listed", listed)
        con.register("files", files)
        literal = (pagesBase / "dataSet=*" / "part-*.parquet").as_posix().replace("'", "''")
        con.execute(f"create temp table pg as select dataSet, fileId, pageNo, readError, filename as partFile "
                    f"from read_parquet('{literal}', hive_partitioning = true, filename = true)")
        perFile = con.execute("""
            select p.dataSet, p.fileId, count(*) as pagesInFile,
                   count(*) filter (where p.readError is not null) as failedPages,
                   (select count(*) from listed l where l.dataSet = p.dataSet and l.fileId = p.fileId) as listedPages
            from pg p join files f on f.dataSet = p.dataSet and f.fileId = p.fileId and f.included
            group by 1, 2 order by 1, 2""").fetchall()
        strata, chosen = {}, []
        bySet = {}
        for dataSet, fileId, pagesInFile, failedPages, listedPages in perFile:
            stratum = strata.setdefault(dataSet, {"filesRead": 0, "filesEligible": 0, "filesSampled": 0})
            stratum["filesRead"] += 1
            if failedPages == 0 and listedPages == 0:
                stratum["filesEligible"] += 1
                bySet.setdefault(dataSet, []).append((fileId, pagesInFile))
        for dataSet in sorted(bySet):
            eligible = sorted(bySet[dataSet], key=lambda f: (_rank(config.seed, sampleId, "file", dataSet, f[0]), f[0]))
            quotas = page_quotas([pages for _, pages in eligible], perSet)
            strata[dataSet]["filesSampled"] = sum(1 for q in quotas if q)
            strata[dataSet]["pagesEligible"] = sum(pages for _, pages in eligible)
            strata[dataSet]["pagesSampled"] = sum(quotas)
            for (fileId, pagesInFile), quota in zip(eligible, quotas):
                if not quota:
                    continue
                ranked = sorted(range(1, pagesInFile + 1),
                                key=lambda pageNo: (_rank(config.seed, sampleId, "page", dataSet, fileId, pageNo), pageNo))
                # With fewer files than perSet every file is taken; otherwise perSet of them, one page each.
                fileShare = min(1.0, perSet / len(eligible))
                for pageNo in sorted(ranked[:quota]):
                    chosen.append({"dataSet": dataSet, "fileId": int(fileId), "pageNo": int(pageNo),
                                   "pagesInFile": int(pagesInFile), "pagesDrawnFromFile": int(quota),
                                   "inclusionProbability": fileShare * quota / pagesInFile})
        if not chosen:
            raise RunnerError("No page is eligible for a sample; nothing was written.")
        assert_no_protected(config, [{k: c[k] for k in ("dataSet", "fileId", "pageNo")} for c in chosen], familyName)
        con.register("chosen", pa.Table.from_pylist([{k: c[k] for k in ("dataSet", "fileId", "pageNo")} for c in chosen]))
        parts = {(d, f, p): partFile for d, f, p, partFile in con.execute(
            "select p.dataSet, p.fileId, p.pageNo, p.partFile from pg p join chosen c "
            "on c.dataSet = p.dataSet and c.fileId = p.fileId and c.pageNo = p.pageNo").fetchall()}
    finally:
        con.close()
    for item in chosen:
        partFile = parts[(item["dataSet"], item["fileId"], item["pageNo"])].replace("\\", "/")
        item["partKey"] = "/".join(partFile.rsplit("/", 2)[-2:])[:-len(".parquet")]

    order = sorted(chosen, key=lambda c: _rank(config.seed, sampleId, "order", c["dataSet"], c["fileId"], c["pageNo"]))
    items = [dict(item, showing=1) for item in order]
    repeats = sorted(range(len(order)), key=lambda i: _rank(config.seed, sampleId, "repeat", order[i]["dataSet"],
                                                              order[i]["fileId"], order[i]["pageNo"]))
    repeats = sorted(repeats[:int(math.ceil(settings["repeatShare"] * len(order)))], reverse=True)
    for index in repeats:               # from the back, so earlier positions do not move
        gap = REPEAT_GAP_MIN + _rank(config.seed, sampleId, "gap", index) % REPEAT_GAP_SPREAD
        items.insert(min(len(items), index + 1 + gap), dict(order[index], showing=2))
    for itemNo, item in enumerate(items, start=1):
        item["itemNo"] = itemNo
    content = {
        "sampleId": sampleId, "kind": kind, "purpose": PURPOSE, "family": familyName,
        "textSource": stages.read.textSource, "seed": config.seed, "perSet": perSet,
        "repeatShare": settings["repeatShare"], "drawnAt": utc_now(), "toolVersion": TOOL_VERSION,
        "provisional": config.provisional, "layer1Runs": layer1_runs(config, familyName),
        "design": "By data set: included files with no listed and no unread page. With perSet eligible files or "
                  "more: perSet files without replacement, one page each. With fewer: every eligible file, the "
                  "perSet pages shared out evenly. inclusionProbability = min(1, perSet / filesEligible) * "
                  "pagesDrawnFromFile / pagesInFile. Pages of one file are not independent.",
        "strata": strata, "pages": len(order), "items": items}
    ssio.write_json_atomic(content, path, config.dataRoot)
    return path
