"""Withdrawn-file check, 100-file pilot (P0-11).

Sends one status request per sampled file to the live DOJ site, one at a time with a
pause, and records what comes back. No file body is downloaded and no redirect is
followed. Mark runs this; nothing here runs without his launcher.

The first part holds five probes: two files this copy has, two numbers it lacks, and
one of the set 08 files saved as HTML. If no cookie is configured and every probe is
redirected to the site's age-verification page, a status request teaches nothing, so
the stage stops there and reports.
"""
import collections
import datetime
import http.cookiejar
import random
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

from .. import io as ssio
from ..ids import file_name_from_id
from ..runner import Part, PartResult, Stage, StageStop, latest_complete_record
from ..schemas import load_schema
from .layer0_files import build_layer0, read_manifest

PROBE_COUNT = 5
FILES_PER_PART = 5
STOP_STATUSES = (403, 429)
COLUMNS = ("fileId", "checkedOn", "sampleRole", "requestMethod", "httpStatus", "redirectKind",
           "contentType", "reportedBytes", "manifestBytes", "publicStatus", "responseSeconds")


def set_number(dataSet):
    return int(dataSet.rsplit("_", 1)[1])


def build_url(pattern, dataSet, fileId):
    return pattern.format(setNumber=set_number(dataSet), fileName=file_name_from_id(fileId))


def effective_pause(configPause, crawlDelay):
    """The longer of the configured pause and the site's Crawl-delay."""
    return max(float(configPause), float(crawlDelay or 0))


def draw_pilot_sample(filesBySet, gapsBySet, excludedSets, size, seed):
    """Return [(dataSet, fileId, manifestBytes, role)], probes first. Deterministic."""
    rng = random.Random(seed)
    sets = sorted(d for d in filesBySet if d not in excludedSets)
    included = {d: [r for r in filesBySet[d] if r["included"]] for d in sets}
    controls = []
    for kind in ("gap", "betweenSets"):
        for dataSet in sets:
            hit = next((g for g in gapsBySet.get(dataSet, []) if g["kind"] == kind), None)
            if hit:
                controls.append((dataSet, hit["eftaFrom"], None, "control"))
                break
    special = []
    for dataSet in sets:
        for row in filesBySet[dataSet]:
            if row["excludeReason"] in ("notPdf", "zeroPages", "crossSetDuplicate", "misfiledConflict"):
                special.append((dataSet, row["fileId"], row["sizeBytes"], "special"))
    sharedIds = {item[1] for item in special
                 if any(r["fileId"] == item[1] and r["excludeReason"] in ("crossSetDuplicate", "misfiledConflict")
                        for r in filesBySet[item[0]])}
    for dataSet in sets:                      # the kept copy of each number that sits in two sets
        for row in included[dataSet]:
            if row["fileId"] in sharedIds:
                special.append((dataSet, row["fileId"], row["sizeBytes"], "special"))
    largest = sorted(sets, key=lambda d: -len(included[d]))[:2]
    probes = [(d, rng.choice(included[d])["fileId"]) for d in largest if included[d]]
    probes = [(d, i, next(r["sizeBytes"] for r in included[d] if r["fileId"] == i), "probe") for d, i in probes]
    firstHtml = next((s for s in special if any(
        r["fileId"] == s[1] and r["excludeReason"] == "notPdf" for r in filesBySet[s[0]])), None)
    head = probes + controls[:2] + ([firstHtml] if firstHtml else [])
    head = [(d, i, b, "probe" if role != "control" else "control") for d, i, b, role in head]
    chosen = {(d, i) for d, i, _, _ in head}
    rest = [s for s in sorted(special) if (s[0], s[1]) not in chosen]
    chosen |= {(d, i) for d, i, _, _ in rest}
    remaining = max(size - len(head) - len(rest), 0)
    randoms = []
    while remaining > 0:
        progressed = False
        for dataSet in sets:
            pool = [r for r in included[dataSet] if (dataSet, r["fileId"]) not in chosen]
            if pool and remaining > 0:
                row = rng.choice(pool)
                chosen.add((dataSet, row["fileId"]))
                randoms.append((dataSet, row["fileId"], row["sizeBytes"], "random"))
                remaining -= 1
                progressed = True
        if not progressed:
            break
    return (head + rest + sorted(randoms))[:max(size, len(head))]


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def classify(status, headers, manifestBytes, method):
    """Return (redirectKind, contentType, reportedBytes, publicStatus) for one response."""
    headers = headers or {}
    contentType = (headers.get("Content-Type") or "").split(";")[0].strip().lower() or None
    reported = None
    if method == "GET" and headers.get("Content-Range"):
        total = headers["Content-Range"].rsplit("/", 1)[-1]
        reported = int(total) if total.isdigit() else None
    elif headers.get("Content-Length", "").strip().isdigit():
        reported = int(headers["Content-Length"])
    redirectKind = "none"
    if status in (301, 302, 303, 307, 308):
        target = urllib.parse.urlsplit(headers.get("Location") or "").path
        redirectKind = "ageVerify" if target.rstrip("/").endswith("/age-verify") else "other"
    if redirectKind == "ageVerify":
        verdict = "gated"
    elif status in (404, 410):
        verdict = "absent"
    elif status in (200, 206) and contentType == "application/pdf" and reported is not None:
        verdict = "public" if reported == manifestBytes else "changed"
    else:
        verdict = "unknown"
    if status not in (200, 206):
        reported = None
    return redirectKind, contentType, reported, verdict


class WithdrawnPilot(Stage):
    name = "withdrawnPilot"
    layerDir = "scoping/withdrawn-pilot"
    tables = ("publicStatus",)
    parallel = False
    needsDataRoot = False
    configKeys = ("excludedSets", "numberingArtifacts", "seed", "withdrawnCheck")

    def __init__(self):
        self._opener = None
        self._pause = None
        self._method = "HEAD"
        self._lastRequest = None
        self._consecutiveErrors = 0
        self._gated = None
        self._probeParts = []
        self.notes = {}

    def input_hashes(self, config):
        return {"manifest": ssio.sha256_file(config.manifestPath)}

    def before_run(self, config):
        settings = config.withdrawnCheck
        if settings is None:
            raise StageStop("config.yaml has no withdrawnCheck section.")
        if not config.userAgent:
            raise StageStop("config.local.yaml needs a userAgent line that identifies you to the site, "
                            "for example:\n\n    userAgent: \"YourName-Student (you@example.edu)\"\n")
        handlers = [_NoRedirect()]
        if config.cookieFile is not None:
            jar = http.cookiejar.MozillaCookieJar(str(config.cookieFile))
            jar.load(ignore_discard=True, ignore_expires=True)
            live = sum(1 for cookie in jar if not cookie.is_expired())
            self.notes["cookies"] = f"cookie file loaded: {len(jar)} cookies, {live} not expired"
            handlers.append(urllib.request.HTTPCookieProcessor(jar))
        else:
            self.notes["cookies"] = "no cookie file configured"
        self._opener = urllib.request.build_opener(*handlers)
        self._opener.addheaders = [("User-Agent", config.userAgent)]
        robots = urllib.robotparser.RobotFileParser()
        try:
            with self._opener.open(settings["robotsUrl"], timeout=settings["timeoutSeconds"]) as response:
                robots.parse(response.read().decode("utf-8", errors="replace").splitlines())
        except (urllib.error.URLError, OSError) as exc:
            raise StageStop(f"Could not read robots.txt ({exc}); nothing else was requested.") from None
        self._lastRequest = time.monotonic()
        sample = build_url(settings["urlPattern"], "Data_Set_09", 39025)
        if not robots.can_fetch(config.userAgent, sample):
            raise StageStop("robots.txt disallows these addresses for this user agent; nothing was requested.")
        crawlDelay = robots.crawl_delay(config.userAgent)
        self._pause = effective_pause(settings["pauseSeconds"], crawlDelay)
        self.notes["robots"] = (f"robots.txt Crawl-delay: {crawlDelay if crawlDelay is not None else 'none stated'}; "
                                f"pause used: {self._pause:g} seconds")
        print(f"[{self.name}] {self.notes['robots']}; {self.notes['cookies']}")

    def plan(self, config):
        rows = read_manifest(config.manifestPath)
        filesBySet, gapsBySet, _ = build_layer0(rows, config.excludedSets, config.numberingArtifacts)
        sample = draw_pilot_sample(filesBySet, gapsBySet, config.excludedSets,
                                   config.withdrawnCheck["pilotSize"], config.seed)
        # Requests go out in sample order. A part is a run of consecutive files from one data
        # set, at most FILES_PER_PART long; the probes at the head of the sample get parts of
        # their own, so the stage can look at them before going on.
        parts, counters, group = [], collections.Counter(), []

        def close():
            if group:
                dataSet = group[0][1][0]
                isProbe = group[0][0] < PROBE_COUNT
                parts.append(Part(dataSet=dataSet, partNo=counters[dataSet], unitCount=len(group),
                                  payload=(isProbe, tuple(item for _, item in group))))
                counters[dataSet] += 1
                group.clear()

        for index, item in enumerate(sample):
            if group and (group[0][1][0] != item[0] or len(group) >= FILES_PER_PART or index == PROBE_COUNT):
                close()
            group.append((index, item))
        close()
        self._probeParts = [(part.dataSet, part.partNo) for part in parts if part.payload[0]]
        return parts

    def _request(self, config, url):
        settings = config.withdrawnCheck
        wait = self._pause - (time.monotonic() - self._lastRequest)
        if wait > 0:
            time.sleep(wait)
        headers = {"Range": "bytes=0-0"} if self._method == "GET" else {}
        request = urllib.request.Request(url, method=self._method, headers=headers)
        started = time.monotonic()
        try:
            with self._opener.open(request, timeout=settings["timeoutSeconds"]) as response:
                status, responseHeaders = response.status, response.headers
        except urllib.error.HTTPError as error:
            status, responseHeaders = error.code, error.headers
        except (urllib.error.URLError, OSError):
            status, responseHeaders = None, None
        self._lastRequest = time.monotonic()
        return status, responseHeaders, self._lastRequest - started

    def _gate_blocks(self, config):
        """True when no cookie is configured and every probe was sent to age verification."""
        if self._gated is None:
            version = load_schema("publicStatus", config.schemasDir)["schemaVersion"]
            verdicts = []
            for dataSet, partNo in self._probeParts:
                path = ssio.part_path(config.dataDir, self.layerDir, "publicStatus", version, dataSet, partNo)
                if path.is_file():
                    verdicts += ssio.read_part(path).column("publicStatus").to_pylist()
            self._gated = bool(verdicts) and all(v == "gated" for v in verdicts)
        return self._gated and config.cookieFile is None

    def process(self, config, part):
        isProbe, items = part.payload
        if not isProbe and self._gate_blocks(config):
            raise StageStop(
                "Stopped after the probes: without a cookie the site redirects every status request to "
                "its age-verification page, including numbers this copy does not hold, so a status "
                "request says nothing about whether a file is public. The probe results are kept. "
                "Whether to use a cookie is Mark's decision (docs\\withdrawn-file-check.md).", exitCode=4)
        columns = {name: [] for name in COLUMNS}
        today = datetime.datetime.now(datetime.timezone.utc).date()
        for dataSet, fileId, manifestBytes, role in items:
            url = build_url(config.withdrawnCheck["urlPattern"], dataSet, fileId)
            status, headers, seconds = self._request(config, url)
            if status in (405, 501) and self._method == "HEAD":
                self._method = "GET"          # the site refuses HEAD: ask for one byte instead
                status, headers, seconds = self._request(config, url)
            if status in STOP_STATUSES:
                raise StageStop(f"The site answered {status}; stopping at once. Parts already written are kept. "
                                "Do not re-run until you have decided what this means.", exitCode=5)
            self._consecutiveErrors = self._consecutiveErrors + 1 if status is None else 0
            if self._consecutiveErrors >= config.withdrawnCheck["maxConsecutiveErrors"]:
                raise StageStop(f"{self._consecutiveErrors} requests in a row got no response; stopping.", exitCode=5)
            redirectKind, contentType, reported, verdict = classify(status, headers, manifestBytes, self._method)
            values = dict(fileId=fileId, checkedOn=today, sampleRole=role, requestMethod=self._method,
                          httpStatus=status, redirectKind=redirectKind, contentType=contentType,
                          reportedBytes=reported, manifestBytes=manifestBytes, publicStatus=verdict,
                          responseSeconds=seconds)
            for name in COLUMNS:
                columns[name].append(values[name])
        return PartResult(tables={"publicStatus": columns}, metrics={"requests": len(items)})


def render_report(config):
    """reports/withdrawn-pilot.md: aggregate counts from the pilot table."""
    version = load_schema("publicStatus", config.schemasDir)["schemaVersion"]
    base = ssio.table_dir(config.dataDir, WithdrawnPilot.layerDir, "publicStatus", version)
    rows = ssio.read_table_dir(base).to_pylist()
    record = latest_complete_record(config, WithdrawnPilot.name)
    lines = ["# Withdrawn-file check: pilot results (P0-11)", "",
             f"Requests recorded: {len(rows)} (planned {config.withdrawnCheck['pilotSize']}). "
             f"Run {'complete' if record else 'stopped early; see the reason printed by the launcher'}. "
             f"Dates: {', '.join(sorted({str(r['checkedOn']) for r in rows}))}. "
             f"Cookie file configured: {'yes' if config.cookieFile else 'no'}.", "",
             "Status requests only: no file was downloaded and no redirect was followed.", "",
             "## Outcome by role", "", "| Role | public | changed | absent | gated | unknown |", "|---|---|---|---|---|---|"]
    verdicts = ("public", "changed", "absent", "gated", "unknown")
    for role in ("probe", "control", "special", "random"):
        counts = collections.Counter(r["publicStatus"] for r in rows if r["sampleRole"] == role)
        lines.append(f"| {role} | " + " | ".join(str(counts.get(v, 0)) for v in verdicts) + " |")
    lines += ["", "## Responses", "", "| Method | HTTP status | Redirect | Content type | Requests |", "|---|---|---|---|---|"]
    shapes = collections.Counter((r["requestMethod"], r["httpStatus"], r["redirectKind"], r["contentType"]) for r in rows)
    for (method, status, redirect, contentType), count in sorted(shapes.items(), key=str):
        lines.append(f"| {method} | {status if status is not None else 'no response'} | {redirect} | "
                     f"{contentType or ''} | {count} |")
    times = sorted(r["responseSeconds"] for r in rows)
    if times:
        lines += ["", f"Response time: median {times[len(times) // 2]:.2f} seconds, longest {times[-1]:.2f}."]
    lines += ["", "## Control and special files", "",
              "| Set asked | File | Role | HTTP status | Reported bytes | This copy's bytes | Outcome |", "|---|---|---|---|---|---|---|"]
    for row in sorted((r for r in rows if r["sampleRole"] in ("control", "special") or r["publicStatus"] in ("changed", "absent")),
                      key=lambda r: (r["dataSet"], r["fileId"])):
        lines.append(f"| {row['dataSet']} | EFTA{row['fileId']:08d} | {row['sampleRole']} | {row['httpStatus']} | "
                     f"{row['reportedBytes'] if row['reportedBytes'] is not None else ''} | "
                     f"{row['manifestBytes'] if row['manifestBytes'] is not None else ''} | {row['publicStatus']} |")
    lines.append("")
    return "\n".join(lines)


def write_report(config):
    path = config.reportsDir / "withdrawn-pilot.md"
    ssio.write_text_atomic(render_report(config), path, config.dataRoot)
    return path
