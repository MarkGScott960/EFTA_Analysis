"""The listing-page probe against a local stand-in. Nothing leaves this machine."""
import http.server
import threading

import pytest

from conftest import write_project
from solo_selenium.runner import StageStop
from solo_selenium.stages.listing_probe import run_listing_probe, summarize_page

QUIET = lambda *args: None
PAGE = (b'<html><body><a href="/epstein/files/DataSet%202/EFTA00000011.pdf">a</a>'
        b'<a href="https://x/epstein/files/DataSet%202/EFTA00000012.pdf">b</a>'
        b'<a href="/epstein/files/DataSet%202/EFTA00000099.pdf">c</a>'
        b'<a href="?page=1">next</a><a href="?page=7">last</a><a href="/about">about</a></body></html>')


class Listing(http.server.BaseHTTPRequestHandler):
    gate = False
    log = []

    def do_GET(self):
        type(self).log.append((self.path, self.headers.get("Cookie")))
        if self.path == "/robots.txt":
            body, kind = b"User-agent: *\nCrawl-delay: 0\n", "text/plain"
        elif self.gate:
            self.send_response(302)
            self.send_header("Location", "/age-verify?destination=" + self.path)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        else:
            body, kind = PAGE, "text/html; charset=utf-8"
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


@pytest.fixture
def config(tmp_path, release):
    Listing.gate, Listing.log = False, []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Listing)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    site = f"http://127.0.0.1:{server.server_address[1]}"
    yield write_project(
        tmp_path / "p", *release, userAgent="Test-Agent (test@example.org)",
        withdrawnCheck={"urlPattern": site + "/f/DataSet%20{setNumber}/{fileName}", "robotsUrl": site + "/robots.txt",
                        "pauseSeconds": 0, "timeoutSeconds": 5, "pilotSize": 5, "maxConsecutiveErrors": 3},
        listingProbe={"urlPattern": site + "/list/data-set-{setNumber}-files?page={page}", "setNumber": 2, "pages": [0, 1]})
    server.shutdown()


def test_summarize_page_counts_links():
    summary = summarize_page(PAGE, {11, 12, 13})
    assert summary == {"links": 6, "pdfLinks": 3, "distinctFiles": 3, "firstNumber": 11, "lastNumber": 99,
                       "heldHere": 2, "highestPageLinked": 7}


def test_probe_reads_two_pages_and_reports_counts(config):
    text = run_listing_probe(config, out=QUIET).read_text(encoding="utf-8")
    assert [entry[0] for entry in Listing.log] == ["/robots.txt", "/list/data-set-2-files?page=0",
                                                   "/list/data-set-2-files?page=1"]
    assert {entry[1] for entry in Listing.log} == {None}                       # no cookie sent
    assert "| 0 | yes | 200 | none | text/html |" in text and "EFTA00000099" in text
    assert len(list((config.dataDir / "scoping" / "listing-probe").glob("*.html"))) == 2
    text.encode("ascii")


def test_probe_stops_at_the_gate(config):
    Listing.gate = True
    text = run_listing_probe(config, out=QUIET).read_text(encoding="utf-8")
    assert len(Listing.log) == 2 and "| 0 | yes | 302 | ageVerify |" in text
    assert not (config.dataDir / "scoping" / "listing-probe").exists()


def test_probe_needs_a_user_agent(tmp_path, release, config):
    bare = write_project(tmp_path / "bare", *release, userAgent="", withdrawnCheck=config.withdrawnCheck,
                         listingProbe=config.committed["listingProbe"])
    with pytest.raises(StageStop, match="userAgent"):
        run_listing_probe(bare, out=QUIET)
    assert Listing.log == []
