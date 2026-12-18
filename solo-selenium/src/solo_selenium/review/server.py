"""The review server: a page for one person, on this machine only.

It listens on 127.0.0.1, under an address that carries a random token, and answers nothing
else. Page images are made in memory by the shared page-image function and sent with headers
that tell the browser not to keep them. The only thing written is the label log.
"""
import http.server
import json
import secrets
import time
from pathlib import Path

import pyarrow.parquet as pq

from .. import io as ssio
from ..page_image import Caller, PageImageReader, PageRefused
from ..protected import family
from ..runner import RunnerError, git_state, table_base, utc_now
from ..schemas import load_schema
from . import PAGE_FEATURES, PAGE_REASONS, TOOL_VERSION, VERDICTS, WORD_REASONS, review_settings
from .labels import (append_line, latest_by_item, log_path, read_lines, reported_pages, reports_path, sample_path)
from .pixels import box_pixels, dark_mask, dark_share, png_gray, thumbnail
from .sample import layer1_runs

PAGE_FILE = Path(__file__).with_name("word-boxes.html")
NOTE_LIMIT = 500
MARK_LIMIT = 5000
WORD_COLUMNS = ["fileId", "pageNo", "blockNo", "lineNo", "wordNo", "text", "x0", "y0", "x1", "y1", "isVisible"]
NO_STORE = {"Cache-Control": "no-store, max-age=0", "Pragma": "no-cache", "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
            "Content-Security-Policy": "default-src 'none'; img-src blob:; style-src 'unsafe-inline'; "
                                       "script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; "
                                       "form-action 'none'"}


class ReviewError(Exception):
    """A request the tool refuses; the message is for the reviewer."""

    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


class ReviewApp:
    """Everything the page can ask for, as plain methods (the HTTP layer below only passes requests on)."""

    kind = "wordBoxes"

    def __init__(self, config, sampleId):
        self.config = config
        self.settings = review_settings(config)
        path = sample_path(config, sampleId)
        if not path.is_file():
            raise RunnerError(f"Sample {sampleId} does not exist ({path}). Draw it first with review-sample.")
        with open(path, encoding="utf-8") as handle:
            self.sample = json.load(handle)
        if self.sample.get("kind") != self.kind:
            raise RunnerError(f"Sample {sampleId} is of kind {self.sample.get('kind')}, not {self.kind}.")
        self.familyName = self.sample["family"]
        self.runs = layer1_runs(config, self.familyName)
        if self.runs["read"] != self.sample["layer1Runs"]["read"]:
            raise RunnerError(f"Sample {sampleId} was drawn from layer 1 read run {self.sample['layer1Runs']['read']}; "
                              f"the tables on disk are from {self.runs['read']}. Draw a new sample.")
        self.items = {item["itemNo"]: item for item in self.sample["items"]}
        self.reader = PageImageReader(config, Caller.PROGRAM, self.familyName)      # never given a protected page
        stages = family(self.familyName)
        self.wordsBase = table_base(config, stages.read, "words", load_schema("words", config.schemasDir))
        self.logPath = log_path(config, self.kind, sampleId)
        self.git = git_state(config.projectDir)
        self._cache = (None, None)          # (itemNo, rendered page): one page in memory at a time
        self._shownAt = {}

    # ---- what may be shown
    def _item(self, itemNo):
        try:
            return self.items[int(itemNo)]
        except (KeyError, TypeError, ValueError):
            raise ReviewError("No such item.", 404) from None

    def _refusal(self, item):
        """Why this page may not be shown, or None. Checked again on every request."""
        key = (item["dataSet"], int(item["fileId"]), int(item["pageNo"]))
        if key in reported_pages(self.config):
            return "reported"
        try:
            return None if self.reader.may_show(*key) else "protected"
        except PageRefused:
            return "listUnusable"

    def _render(self, item):
        if self._cache[0] != item["itemNo"]:
            refusal = self._refusal(item)
            if refusal:
                raise ReviewError(f"This page may not be shown ({refusal}).", 403)
            image = self.reader.page_image(item["dataSet"], item["fileId"], item["pageNo"])
            self._cache = (item["itemNo"], image)
        return self._cache[1]

    def _forget(self):
        self._cache = (None, None)

    # ---- requests
    def state(self):
        latest = latest_by_item(read_lines(self.logPath))
        refused = {n for n in self.items if n not in latest and self._refusal(self.items[n])}
        todo = [n for n in sorted(self.items) if n not in latest and n not in refused]
        return {"sampleId": self.sample["sampleId"], "kind": self.kind, "items": len(self.items),
                "labeled": len(latest), "notShowable": len(refused), "next": todo[0] if todo else None,
                "textSource": self.sample["textSource"],
                "wordReasons": list(WORD_REASONS), "pageReasons": list(PAGE_REASONS), "verdicts": list(VERDICTS),
                "pageFeatures": list(PAGE_FEATURES), "toolVersion": TOOL_VERSION,
                "provisional": self.config.provisional}

    def item(self, itemNo):
        """The item's boxes. The text of a word on a mostly dark region is left out here, so it never leaves this program."""
        item = self._item(itemNo)
        refusal = self._refusal(item)
        if refusal:
            return {"itemNo": item["itemNo"], "refused": refusal}
        image = self._render(item)
        mask = dark_mask(image.samples, self.settings["darkPixelLevel"])
        table = pq.read_table(self.wordsBase / (item["partKey"] + ".parquet"), columns=WORD_COLUMNS,
                              filters=[("fileId", "=", item["fileId"]), ("pageNo", "=", item["pageNo"])])
        words = []
        for row in table.to_pylist():
            box = box_pixels(row["x0"], row["y0"], row["x1"], row["y1"], image.width, image.height)
            withheld = dark_share(mask, image.width, box) >= self.settings["darkBoxMinShare"]
            words.append({"key": f"{row['blockNo']}.{row['lineNo']}.{row['wordNo']}", "box": list(box),
                          "line": f"{row['blockNo']}.{row['lineNo']}", "visible": bool(row["isVisible"]),
                          "withheld": withheld, "text": None if withheld else row["text"]})
        self._shownAt[item["itemNo"]] = time.time()
        previous = latest_by_item(read_lines(self.logPath)).get(item["itemNo"])
        return {"itemNo": item["itemNo"], "refused": None, "width": image.width, "height": image.height,
                "words": words, "withheldCount": sum(1 for w in words if w["withheld"]),
                "alreadyLabeled": previous["verdict"] if previous else None}

    def thumb(self, itemNo):
        image = self._render(self._item(itemNo))
        return png_gray(*thumbnail(image.width, image.height, image.samples, self.settings["thumbnailDivisor"]))

    def image(self, itemNo):
        image = self._render(self._item(itemNo))
        return png_gray(image.width, image.height, image.samples)

    def _base_record(self, item):
        return {"sampleId": self.sample["sampleId"], "kind": self.kind, "itemNo": item["itemNo"],
                "dataSet": item["dataSet"], "fileId": item["fileId"], "pageNo": item["pageNo"],
                "showing": item["showing"], "textSource": self.sample["textSource"], "labeledAt": utc_now(),
                "toolVersion": TOOL_VERSION, "gitCommit": self.git["gitCommit"], "gitTreeClean": self.git["gitTreeClean"],
                "layer1Runs": self.runs, "provisional": self.config.provisional}

    def label(self, payload):
        """Check one decision and add it to the log."""
        item = self._item(payload.get("itemNo"))
        verdict = payload.get("verdict")
        reasons = payload.get("reasons") or []
        wordMarks = payload.get("wordMarks") or {}
        missingMarks = payload.get("missingMarks") or []
        note = payload.get("note") or ""
        revealed = bool(payload.get("revealed"))
        features = payload.get("features") or []
        notAllMarked = payload.get("notAllMarked", False)
        if (not isinstance(features, list) or any(f not in PAGE_FEATURES for f in features)
                or not isinstance(notAllMarked, bool)):
            raise ReviewError("The label is not in the expected form.")
        if verdict not in VERDICTS:
            raise ReviewError("The verdict must be good, bad, or skip.")
        if (not isinstance(reasons, list) or any(r not in PAGE_REASONS for r in reasons)
                or not isinstance(wordMarks, dict) or len(wordMarks) > MARK_LIMIT
                or any(not isinstance(k, str) or v not in WORD_REASONS for k, v in wordMarks.items())
                or not isinstance(missingMarks, list) or len(missingMarks) > MARK_LIMIT
                or any(not (isinstance(m, list) and len(m) == 2 and all(isinstance(v, int) for v in m))
                       for m in missingMarks)
                or not isinstance(note, str)):
            raise ReviewError("The label is not in the expected form.")
        if not note.isascii():
            raise ReviewError("Notes use standard keyboard characters only.")
        if verdict != "skip" and not revealed:
            raise ReviewError("Reveal the page before judging it.")
        if verdict == "good" and (reasons or wordMarks or missingMarks or notAllMarked):
            raise ReviewError("A good page has no reasons and no marked words.")
        if notAllMarked and verdict != "bad":
            raise ReviewError("\"Not all marked\" goes with a bad page.")
        if verdict == "bad" and not (reasons or wordMarks or missingMarks):
            raise ReviewError("A bad page needs a reason or a marked word.")
        reasons = sorted(set(reasons) | set(wordMarks.values()) | ({"missingText"} if missingMarks else set()),
                         key=PAGE_REASONS.index)
        counts = payload.get("counts") or {}
        shownAt = self._shownAt.get(item["itemNo"])
        record = self._base_record(item)
        record.update(verdict=verdict, reasons=reasons, wordMarks=dict(sorted(wordMarks.items())),
                      missingMarks=missingMarks, note=" ".join(note.split())[:NOTE_LIMIT], revealed=revealed,
                      features=sorted(set(features), key=PAGE_FEATURES.index), notAllMarked=notAllMarked,
                      wordCount=int(counts.get("words", 0)), withheldCount=int(counts.get("withheld", 0)),
                      secondsShown=None if shownAt is None else round(time.time() - shownAt, 1))
        append_line(self.logPath, record, self.config.dataRoot)
        self._forget()
        return self.state()

    def protect(self, payload):
        """The reviewer says this page should be protected: log it, and never show it again."""
        item = self._item(payload.get("itemNo"))
        self._forget()
        record = self._base_record(item)
        record.update(report="shouldBeProtected", revealed=bool(payload.get("revealed")))
        append_line(reports_path(self.config), record, self.config.dataRoot)
        skip = self._base_record(item)
        skip.update(verdict="skip", reasons=["notADocument"], wordMarks={}, missingMarks=[], note="", revealed=False,
                    features=[], notAllMarked=False,
                    wordCount=0, withheldCount=0, secondsShown=None, reportedShouldBeProtected=True)
        append_line(self.logPath, skip, self.config.dataRoot)
        return self.state()

    def close(self):
        self._forget()
        self.reader.close()


def make_handler(app, token, hostNames):
    prefix = f"/{token}/"

    class Handler(http.server.BaseHTTPRequestHandler):
        server_version = "soloSeleniumReview"
        protocol_version = "HTTP/1.0"       # one request per connection: the server handles one at a time

        def log_message(self, *args):       # nothing about a request is printed or kept
            pass

        def _send(self, status, contentType, body):
            self.send_response(status)
            for name, value in NO_STORE.items():
                self.send_header(name, value)
            self.send_header("Content-Type", contentType)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _json(self, content, status=200):
            self._send(status, "application/json", json.dumps(content).encode("ascii"))

        def _route(self):
            """The part of the address after the token, or None when the request is not for this tool."""
            if self.headers.get("Host") not in hostNames or not self.path.startswith(prefix):
                return None
            return self.path[len(prefix):]

        def _answer(self, work):
            try:
                work()
            except ReviewError as exc:
                self._json({"error": str(exc)}, exc.status)
            except PageRefused as exc:
                self._json({"error": str(exc)}, 403)

        def do_GET(self):
            route = self._route()
            if route is None:
                return self._send(404, "text/plain", b"Not found.")
            name, _, query = route.partition("?")
            itemNo = query.partition("i=")[2]

            def work():
                if name == "":
                    self._send(200, "text/html; charset=utf-8", PAGE_FILE.read_bytes())
                elif name == "api/state":
                    self._json(app.state())
                elif name == "api/item":
                    self._json(app.item(itemNo))
                elif name == "api/thumb":
                    self._send(200, "image/png", app.thumb(itemNo))
                elif name == "api/image":
                    self._send(200, "image/png", app.image(itemNo))
                else:
                    self._send(404, "text/plain", b"Not found.")
            self._answer(work)

        def do_POST(self):
            route = self._route()
            if route is None or self.headers.get("Content-Type") != "application/json":
                return self._send(404, "text/plain", b"Not found.")
            try:
                length = int(self.headers.get("Content-Length") or 0)
                payload = json.loads(self.rfile.read(length)) if 0 < length <= 1_000_000 else None
            except ValueError:
                payload = None
            if not isinstance(payload, dict):
                return self._json({"error": "The request is not in the expected form."}, 400)

            def work():
                if route == "api/label":
                    self._json(app.label(payload))
                elif route == "api/protect":
                    self._json(app.protect(payload))
                else:
                    self._send(404, "text/plain", b"Not found.")
            self._answer(work)

    return Handler


def start_server(app, port=0):
    """Return (server, address of the page). One request at a time; this machine only."""
    token = secrets.token_urlsafe(24)
    server = http.server.HTTPServer(("127.0.0.1", port), http.server.BaseHTTPRequestHandler)
    actual = server.server_address[1]
    server.RequestHandlerClass = make_handler(app, token, {f"127.0.0.1:{actual}"})
    return server, f"http://127.0.0.1:{actual}/{token}/"
