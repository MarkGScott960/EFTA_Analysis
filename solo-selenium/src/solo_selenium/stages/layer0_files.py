"""Layer 0: the frozen file list (files) and the breaks in page numbering (gaps).

Input is the audit's manifest only; no PDF is opened. Every manifest row becomes a
row of files. Excluded files keep their row with included = false and a reason.

Rules (phase-0-spec.md section 8):
  - A file in an excluded set is a testCopy.
  - A file without the PDF signature is notPdf; a PDF with zero pages is zeroPages.
  - When one EFTA number sits in two sets, the copy in the set whose own number range
    contains it is kept. Another copy with the same content is a crossSetDuplicate;
    another copy with different content is a misfiledConflict.
  - Page-number continuity is checked over every file of a folder (included or not),
    except excluded test folders, the way the audit checked it.
"""
import bisect
import collections
import csv

from .. import io as ssio
from ..ids import efta_label, file_id_from_name
from ..runner import Part, PartResult, RunnerError, Stage, StageStop

ARTIFACT_REASONS = ("crossSetDuplicate", "misfiledConflict")
REASON_ORDER = ("testCopy", "notPdf", "zeroPages", "unreadablePdf", "crossSetDuplicate",
                "misfiledConflict", "unresolvedDuplicate")
GAP_KINDS = ("gap", "numberingArtifact", "overlap", "consecutiveNumberOverlap", "betweenSets")


class Layer0Error(RunnerError):
    """The manifest or the configuration contradicts a layer 0 rule."""


def read_manifest(path):
    """Return a list of row dicts with typed values, in manifest order."""
    rows = []
    with open(path, newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            fileId = file_id_from_name(record["filename"])
            if fileId is None:
                raise Layer0Error(f"manifest file name does not follow the EFTA pattern: "
                                  f"{record['dataset']}/{record['filename']}")
            rows.append({
                "dataSet": record["dataset"],
                "fileName": record["filename"],
                "fileId": fileId,
                "sizeBytes": int(record["sizeBytes"]),
                "sha256": record["sha256"],
                "isPdf": record["isPdf"] == "1",
                "pages": int(record["pages"]),
            })
    return rows


def build_layer0(rows, excludedSets, numberingArtifacts):
    """Apply the layer 0 rules.

    Returns (filesBySet, gapsBySet, notes): two dicts of row lists keyed by data set,
    and a dict of facts for the summary report.
    """
    excludedSets = set(excludedSets)
    bySet = collections.defaultdict(list)
    for row in rows:
        row.update(excludeReason=None, duplicateOf=None, prevFileId=None, nextFileId=None,
                   gapBefore=None, overlapsNext=None)
        row["pageCount"] = row["pages"] if (row["isPdf"] and row["pages"] >= 0) else None
        row["eftaEnd"] = row["fileId"] + row["pages"] - 1 if (row["isPdf"] and row["pages"] >= 1) else None
        bySet[row["dataSet"]].append(row)
    for dataSet, group in bySet.items():
        group.sort(key=lambda r: r["fileId"])
        ids = [r["fileId"] for r in group]
        if len(set(ids)) != len(ids):
            raise Layer0Error(f"{dataSet} lists the same file number twice")

    # Step 1: reasons that depend on the row alone.
    for row in rows:
        if row["dataSet"] in excludedSets:
            row["excludeReason"] = "testCopy"
        elif not row["isPdf"]:
            row["excludeReason"] = "notPdf"
        elif row["pages"] == 0:
            row["excludeReason"] = "zeroPages"
        elif row["pages"] < 0:
            row["excludeReason"] = "unreadablePdf"

    # Step 2: one number in two or more sets (test folders aside).
    byId = collections.defaultdict(list)
    for row in rows:
        if row["dataSet"] not in excludedSets:
            byId[row["fileId"]].append(row)
    shared = {fileId: group for fileId, group in byId.items() if len(group) > 1}
    ownRange = {}
    for dataSet, group in bySet.items():
        own = [r["fileId"] for r in group if r["fileId"] not in shared]
        if own and dataSet not in excludedSets:
            ownRange[dataSet] = (own[0], own[-1])
    crossSet = []
    for fileId in sorted(shared):
        group = sorted(shared[fileId], key=lambda r: r["dataSet"])
        home = [r for r in group
                if r["dataSet"] in ownRange and ownRange[r["dataSet"]][0] <= fileId <= ownRange[r["dataSet"]][1]]
        for row in group:
            if len(home) != 1:
                verdict = "unresolvedDuplicate"
            elif row is home[0]:
                verdict = None
            elif row["sha256"] == home[0]["sha256"]:
                verdict = "crossSetDuplicate"
                row["duplicateOf"] = home[0]["dataSet"]
            else:
                verdict = "misfiledConflict"
            if verdict and row["excludeReason"] is None:
                row["excludeReason"] = verdict
            crossSet.append({"fileId": fileId, "dataSet": row["dataSet"], "pageCount": row["pageCount"],
                             "sizeBytes": row["sizeBytes"], "sha256": row["sha256"],
                             "excludeReason": row["excludeReason"],
                             "sameContent": len({r["sha256"] for r in group}) == 1})
    for row in rows:
        row["included"] = row["excludeReason"] is None

    includedIds = collections.Counter(r["fileId"] for r in rows if r["included"])
    repeated = sorted(fileId for fileId, count in includedIds.items() if count > 1)
    if repeated:
        raise Layer0Error(f"fileId is not unique among included files: {repeated[:10]}")

    # Step 3: neighbors among included files of the same set.
    for dataSet, group in bySet.items():
        included = [r["fileId"] for r in group if r["included"]]
        for row in group:
            left = bisect.bisect_left(included, row["fileId"])
            right = bisect.bisect_right(included, row["fileId"])
            row["prevFileId"] = included[left - 1] if left > 0 else None
            row["nextFileId"] = included[right] if right < len(included) else None

    # Step 4: continuity over every row of each folder, test folders aside.
    gapsBySet = {dataSet: [] for dataSet in bySet if dataSet not in excludedSets}
    configured = {(dataSet, afterFileId): reason for dataSet, afterFileId, reason in numberingArtifacts}
    usedConfigured = set()
    for dataSet in sorted(gapsBySet):
        group = bySet[dataSet]
        for current, following in zip(group, group[1:]):
            if current["eftaEnd"] is None:
                continue            # page count unknown or zero: the distance cannot be judged
            delta = following["fileId"] - current["eftaEnd"] - 1
            following["gapBefore"] = max(delta, 0)
            current["overlapsNext"] = delta < 0
            if delta > 0:
                gap = {"afterFileId": current["fileId"], "eftaFrom": current["eftaEnd"] + 1,
                       "eftaTo": following["fileId"] - 1, "pagesMissing": delta,
                       "kind": "gap", "kindReason": None}
                excludedSide = [r for r in (current, following) if r["excludeReason"] in ARTIFACT_REASONS]
                if excludedSide:
                    gap["kind"] = "numberingArtifact"
                    gap["kindReason"] = "; ".join(
                        f"{efta_label(r['fileId'])} is excluded from {dataSet} as {r['excludeReason']}"
                        for r in excludedSide)
                elif (dataSet, current["fileId"]) in configured:
                    gap["kind"] = "numberingArtifact"
                    gap["kindReason"] = configured[(dataSet, current["fileId"])]
                    usedConfigured.add((dataSet, current["fileId"]))
                gapsBySet[dataSet].append(gap)
            elif delta < 0:
                consecutive = following["fileId"] == current["fileId"] + 1
                gapsBySet[dataSet].append({
                    "afterFileId": current["fileId"], "eftaFrom": following["fileId"],
                    "eftaTo": current["eftaEnd"], "pagesMissing": 0,
                    "kind": "consecutiveNumberOverlap" if consecutive else "overlap",
                    "kindReason": None})
        last = group[-1]
        if last["eftaEnd"] is not None:
            last["overlapsNext"] = False
    unused = sorted(set(configured) - usedConfigured)
    if unused:
        raise Layer0Error("config.yaml numberingArtifacts lists places where layer 0 finds no plain gap: "
                          + ", ".join(f"{d} after {efta_label(i)}" for d, i in unused))

    # Step 5: numbers that fall between one set's last included page and the next set's first.
    spans = []
    for dataSet in sorted(gapsBySet):
        included = [r for r in bySet[dataSet] if r["included"]]
        if included:
            lastRow = max(included, key=lambda r: r["eftaEnd"])
            spans.append((dataSet, included[0]["fileId"], lastRow))
    for (dataSet, _, lastRow), (_, nextStart, _) in zip(spans, spans[1:]):
        missing = nextStart - lastRow["eftaEnd"] - 1
        if missing > 0:
            gapsBySet[dataSet].append({
                "afterFileId": lastRow["fileId"], "eftaFrom": lastRow["eftaEnd"] + 1,
                "eftaTo": nextStart - 1, "pagesMissing": missing,
                "kind": "betweenSets", "kindReason": None})
    for gaps in gapsBySet.values():
        gaps.sort(key=lambda g: (g["afterFileId"], g["kind"]))

    notes = {"crossSet": crossSet,
             "ownRange": {dataSet: list(span) for dataSet, span in sorted(ownRange.items())}}
    return dict(bySet), gapsBySet, notes


FILES_COLUMNS = ("fileId", "fileName", "eftaStart", "eftaEnd", "pageCount", "sizeBytes", "sha256",
                 "isPdf", "included", "excludeReason", "duplicateOf", "prevFileId", "nextFileId",
                 "gapBefore", "overlapsNext", "publicStatus", "publicStatusCheckedOn")
GAPS_COLUMNS = ("afterFileId", "eftaFrom", "eftaTo", "pagesMissing", "kind", "kindReason")


def files_columns(group):
    columns = {name: [row.get(name) for row in group] for name in FILES_COLUMNS
               if name not in ("eftaStart", "publicStatus", "publicStatusCheckedOn")}
    columns["eftaStart"] = [row["fileId"] for row in group]
    columns["publicStatus"] = [None] * len(group)
    columns["publicStatusCheckedOn"] = [None] * len(group)
    return columns


def gaps_columns(gaps):
    return {name: [gap[name] for gap in gaps] for name in GAPS_COLUMNS}


class Layer0Files(Stage):
    name = "layer0Files"
    layerDir = "layer0"
    tables = ("files", "gaps")
    parallel = False
    needsDataRoot = False
    configKeys = ("excludedSets", "numberingArtifacts")
    logicVersion = 1
    requiresCleanTree = True

    def __init__(self):
        self._built = None
        self._manifestHash = None

    def manifest_hash(self, config):
        if self._manifestHash is None:
            if not config.manifestPath.is_file():
                raise StageStop(f"Manifest not found: {config.manifestPath}")
            self._manifestHash = ssio.sha256_file(config.manifestPath)
        return self._manifestHash

    def before_run(self, config):
        actual = self.manifest_hash(config)
        if config.manifestSha256 is None:
            raise StageStop(
                "manifestSha256 is not set, so nothing was written.\n"
                f"The manifest's SHA-256 is:\n\n    {actual}\n\n"
                "Paste it into config.yaml as\n\n"
                f"    manifestSha256: {actual}\n\n"
                "then run this stage again. From then on layer 0 refuses to run if the manifest changes.")
        if actual != config.manifestSha256:
            raise StageStop(
                "The manifest has changed since it was frozen; nothing was written.\n"
                f"  config.yaml manifestSha256: {config.manifestSha256}\n"
                f"  manifest file now:          {actual}\n"
                "Layer 0 is the frozen file list. Restore the manifest, or decide deliberately to "
                "freeze a new one.", exitCode=3)

    def input_hashes(self, config):
        return {"manifest": self.manifest_hash(config)}

    def build(self, config):
        if self._built is None:
            rows = read_manifest(config.manifestPath)
            self._built = build_layer0(rows, config.excludedSets, config.numberingArtifacts)
        return self._built

    def plan(self, config):
        filesBySet, _, _ = self.build(config)
        return [Part(dataSet=dataSet, partNo=0, unitCount=len(filesBySet[dataSet]))
                for dataSet in sorted(filesBySet)]

    def process(self, config, part):
        filesBySet, gapsBySet, _ = self.build(config)
        return PartResult(tables={
            "files": files_columns(filesBySet[part.dataSet]),
            "gaps": gaps_columns(gapsBySet.get(part.dataSet, [])),
        })

    def after_run(self, config, record):
        from .layer0_summary import write_summary
        path = write_summary(config, record)
        print(f"[{self.name}] summary: {path}")
