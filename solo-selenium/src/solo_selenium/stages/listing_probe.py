"""Listing-page probe for the withdrawn-file check: can DOJ's listing pages stand in for per-file requests?

Reads robots.txt, then asks for a few listing pages of one data set, one at a time
with the same pause as the pilot. No cookie is sent, no redirect is followed, and no
PDF is requested. The page bodies are kept under data/scoping/listing-probe/ (git-ignored)
so the page structure can be examined; reports/listing-probe.md holds counts only.
"""
import csv
import datetime
import html.parser
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser

from .. import io as ssio
from ..runner import StageStop
from .withdrawn_pilot import _NoRedirect, effective_pause

MAX_BODY_BYTES = 5_000_000
PDF_RE = re.compile(r"EFTA(\d{8})\.pdf$", re.IGNORECASE)
PAGE_RE = re.compile(r"[?&]page=(\d+)")


class _Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def summarize_page(body, heldNumbers):
    """Counts from one listing page: PDF links, their number range, pagination, overlap with this copy."""
    parser = _Links()
    parser.feed(body.decode("utf-8", errors="replace"))
    numbers = []
    for href in parser.hrefs:
        match = PDF_RE.search(urllib.parse.urlsplit(href).path)
        if match:
            numbers.append(int(match.group(1)))
    pages = [int(m.group(1)) for href in parser.hrefs for m in [PAGE_RE.search(href)] if m]
    distinct = sorted(set(numbers))
    return {"links": len(parser.hrefs), "pdfLinks": len(numbers), "distinctFiles": len(distinct),
            "firstNumber": distinct[0] if distinct else None, "lastNumber": distinct[-1] if distinct else None,
            "heldHere": sum(1 for n in distinct if n in heldNumbers),
            "highestPageLinked": max(pages) if pages else None}


def run_listing_probe(config, out=print):
    settings, probe = config.withdrawnCheck, config.committed.get("listingProbe")
    if settings is None or probe is None:
        raise StageStop("config.yaml needs both a withdrawnCheck and a listingProbe section.")
    if not config.userAgent:
        raise StageStop("config.local.yaml needs a userAgent line that identifies you to the site.")
    dataSet = f"Data_Set_{probe['setNumber']:02d}"
    held = set()
    with open(config.manifestPath, newline="", encoding="utf-8") as handle:
        for record in csv.DictReader(handle):
            if record["dataset"] == dataSet:
                held.add(int(record["filename"][4:12]))

    opener = urllib.request.build_opener(_NoRedirect())
    opener.addheaders = [("User-Agent", config.userAgent)]
    robots = urllib.robotparser.RobotFileParser()
    try:
        with opener.open(settings["robotsUrl"], timeout=settings["timeoutSeconds"]) as response:
            robots.parse(response.read().decode("utf-8", errors="replace").splitlines())
    except (urllib.error.URLError, OSError) as exc:
        raise StageStop(f"Could not read robots.txt ({exc}); nothing else was requested.") from None
    crawlDelay = robots.crawl_delay(config.userAgent)
    pause = effective_pause(settings["pauseSeconds"], crawlDelay)
    out(f"[listingProbe] robots.txt Crawl-delay: {crawlDelay if crawlDelay is not None else 'none stated'}; "
        f"pause used: {pause:g} seconds")

    outDir = config.dataDir / "scoping" / "listing-probe"
    rows = []
    for page in probe["pages"]:
        url = probe["urlPattern"].format(setNumber=probe["setNumber"], page=page)
        row = {"page": page, "allowedByRobots": robots.can_fetch(config.userAgent, url), "status": None,
               "redirect": "none", "contentType": None, "bytes": None, "seconds": None, "summary": None}
        rows.append(row)
        if not row["allowedByRobots"]:
            out(f"[listingProbe] page {page}: robots.txt disallows this address; not requested")
            continue
        time.sleep(pause)
        started = time.monotonic()
        body = b""
        try:
            with opener.open(urllib.request.Request(url, method="GET"), timeout=settings["timeoutSeconds"]) as response:
                row["status"], headers = response.status, response.headers
                body = response.read(MAX_BODY_BYTES)
        except urllib.error.HTTPError as error:
            row["status"], headers = error.code, error.headers
        except (urllib.error.URLError, OSError):
            headers = None
        row["seconds"] = time.monotonic() - started
        if headers is not None:
            row["contentType"] = (headers.get("Content-Type") or "").split(";")[0].strip().lower() or None
            if row["status"] in (301, 302, 303, 307, 308):
                target = urllib.parse.urlsplit(headers.get("Location") or "").path
                row["redirect"] = "ageVerify" if target.rstrip("/").endswith("/age-verify") else "other"
        out(f"[listingProbe] page {page}: HTTP {row['status']}, redirect {row['redirect']}, {len(body):,} bytes")
        if row["status"] in (403, 429):
            break
        if row["status"] == 200 and body:
            row["bytes"] = len(body)
            row["summary"] = summarize_page(body, held)
            ssio.write_bytes_atomic(body, outDir / f"data-set-{probe['setNumber']}-page-{page}.html", config.dataRoot)
        if row["redirect"] == "ageVerify":
            out("[listingProbe] the listing page is behind the age gate; stopping")
            break

    lines = ["# Listing-page probe (withdrawn-file check)", "",
             f"Date: {datetime.datetime.now(datetime.timezone.utc).date().isoformat()} (UTC). No cookie sent; "
             "no redirect followed; no PDF requested.", "",
             f"- robots.txt Crawl-delay for this user agent: {crawlDelay if crawlDelay is not None else 'none stated'}",
             f"- Pause used between requests: {pause:g} seconds",
             f"- Data set asked: {dataSet}; files of that set in this copy: {len(held):,}", "",
             "| Page | Allowed by robots.txt | HTTP status | Redirect | Content type | Bytes | Links | PDF links | "
             "Distinct files | First number | Last number | Held in this copy | Highest page number linked |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for row in rows:
        summary = row["summary"] or {}
        cell = lambda value: "" if value is None else (f"{value:,}" if isinstance(value, int) and not isinstance(value, bool) else str(value))
        number = lambda value: "" if value is None else f"EFTA{value:08d}"
        lines.append(f"| {row['page']} | {'yes' if row['allowedByRobots'] else 'no'} | {cell(row['status'])} | "
                     f"{row['redirect']} | {row['contentType'] or ''} | {cell(row['bytes'])} | {cell(summary.get('links'))} | "
                     f"{cell(summary.get('pdfLinks'))} | {cell(summary.get('distinctFiles'))} | "
                     f"{number(summary.get('firstNumber'))} | {number(summary.get('lastNumber'))} | "
                     f"{cell(summary.get('heldHere'))} | {cell(summary.get('highestPageLinked'))} |")
    lines.append("")
    path = config.reportsDir / "listing-probe.md"
    ssio.write_text_atomic("\n".join(lines), path, config.dataRoot)
    return path
