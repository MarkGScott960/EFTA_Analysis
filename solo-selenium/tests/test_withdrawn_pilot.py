"""The withdrawn-file pilot against a local stand-in for the site. Nothing leaves this machine."""
import http.server
import json
import threading

import pytest

from conftest import write_project
from solo_selenium import io as ssio
from solo_selenium.runner import StageStop, run_stage
from solo_selenium.stages.withdrawn_pilot import (WithdrawnPilot, build_url, classify, effective_pause,
                                                  render_report)

QUIET = lambda *args: None


class FakeSite(http.server.BaseHTTPRequestHandler):
    """Serves sizes from a dict; without the cookie, everything is sent to age verification."""

    sizes = {}            # {(setNumber, fileName): bytes}
    gate = False
    refuseHead = False
    log = []

    def _answer(self):
        type(self).log.append((self.command, self.path, self.headers.get("User-Agent"), self.headers.get("Cookie")))
        if self.path == "/robots.txt":
            body = b"User-agent: *\nCrawl-delay: 0\nDisallow: /private/\n"
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command == "GET":
                self.wfile.write(body)
            return
        if self.command == "HEAD" and self.refuseHead:
            self.send_response(405)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.gate and "ageOk=1" not in (self.headers.get("Cookie") or ""):
            self.send_response(302)
            self.send_header("Location", "/age-verify?destination=" + self.path)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        parts = self.path.split("/")
        key = (parts[-2].replace("DataSet%20", ""), parts[-1])
        if key not in self.sizes:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        size = self.sizes[key]
        if self.command == "GET":
            self.send_response(206)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Range", f"bytes 0-0/{size}")
            self.send_header("Content-Length", "1")
            self.end_headers()
            self.wfile.write(b"%")
        else:
            self.send_response(200)
            self.send_header("Content-Type", "application/pdf")
            self.send_header("Content-Length", str(size))
            self.end_headers()

    do_HEAD = _answer
    do_GET = _answer

    def log_message(self, *args):
        pass


@pytest.fixture
def site(release):
    """A local server that 'publishes' every readable synthetic PDF, one of them at a changed size."""
    rawDir, _ = release
    sizes = {}
    for path in rawDir.glob("Data_Set_0[1-4]/*.pdf"):
        if path.read_bytes()[:4] == b"%PDF" and path.stat().st_size > 400:      # skip the HTML and zero-page files
            sizes[(str(int(path.parent.name[-2:])), path.name)] = path.stat().st_size
    sizes[("4", "EFTA00000017.pdf")] += 7                                           # re-redacted since download
    del sizes[("3", "EFTA00000027.pdf")]                                            # withdrawn since download
    FakeSite.sizes, FakeSite.gate, FakeSite.refuseHead, FakeSite.log = sizes, False, False, []
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeSite)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def pilot_project(tmp_path, release, site, **overrides):
    settings = {"urlPattern": site + "/epstein/files/DataSet%20{setNumber}/{fileName}",
                "robotsUrl": site + "/robots.txt", "pauseSeconds": 0, "timeoutSeconds": 5,
                "pilotSize": 30, "maxConsecutiveErrors": 3}
    overrides.setdefault("userAgent", "Test-Agent (test@example.org)")
    return write_project(tmp_path / "p", *release, withdrawnCheck=settings, **overrides)


def results(config):
    rows = ssio.read_table_dir(ssio.table_dir(config.dataDir, "scoping/withdrawn-pilot", "publicStatus", 0)).to_pylist()
    return {(r["dataSet"], r["fileId"]): r for r in rows}


def test_url_and_pause_rules():
    assert build_url("https://x/DataSet%20{setNumber}/{fileName}", "Data_Set_09", 48963) == \
        "https://x/DataSet%209/EFTA00048963.pdf"
    assert effective_pause(15, None) == 15 and effective_pause(15, 30) == 30 and effective_pause(2, 1) == 2


def test_classification():
    pdf = {"Content-Type": "application/pdf; x=1", "Content-Length": "100"}
    assert classify(200, pdf, 100, "HEAD")[3] == "public"
    assert classify(200, pdf, 90, "HEAD")[3] == "changed"
    assert classify(404, {}, 100, "HEAD")[3] == "absent"
    assert classify(302, {"Location": "https://s/age-verify?destination=/a"}, 100, "HEAD")[::3] == ("ageVerify", "gated")
    assert classify(302, {"Location": "/notice"}, 100, "HEAD")[::3] == ("other", "unknown")
    assert classify(200, {"Content-Type": "text/html", "Content-Length": "53695"}, 53695, "HEAD")[3] == "unknown"
    assert classify(None, None, 100, "HEAD")[3] == "unknown"
    assert classify(206, {"Content-Type": "application/pdf", "Content-Range": "bytes 0-0/100"}, 100, "GET")[2:] == (100, "public")


def test_pilot_records_public_changed_and_absent(tmp_path, release, site):
    config = pilot_project(tmp_path, release, site)
    record = run_stage(WithdrawnPilot(), config, out=QUIET)
    found = results(config)
    assert record["exitCode"] == 0 and len(found) == 27
    assert found[("Data_Set_04", 17)]["publicStatus"] == "changed"
    assert found[("Data_Set_02", 17)]["publicStatus"] == "public"
    assert found[("Data_Set_04", 26)]["publicStatus"] == "public"                 # the duplicate, asked under its own set
    assert found[("Data_Set_02", 16)]["publicStatus"] == "absent"                 # HTML file: nothing at that address
    controls = [r for r in found.values() if r["sampleRole"] == "control"]
    assert len(controls) == 2 and all(r["publicStatus"] == "absent" and r["manifestBytes"] is None for r in controls)
    if ("Data_Set_03", 27) in found:
        assert found[("Data_Set_03", 27)]["publicStatus"] == "absent"
    requests = [entry for entry in FakeSite.log if entry[1] != "/robots.txt"]
    assert len(requests) == 27 and {entry[0] for entry in requests} == {"HEAD"}   # one request per file, no bodies
    assert {entry[2] for entry in FakeSite.log} == {"Test-Agent (test@example.org)"}
    assert FakeSite.log[0][1] == "/robots.txt"
    text = render_report(config)
    assert "Requests recorded: 27" in text and "EFTA00000017" in text
    text.encode("ascii")


def test_gate_without_cookie_stops_after_the_probes(tmp_path, release, site):
    FakeSite.gate = True
    config = pilot_project(tmp_path, release, site)
    with pytest.raises(StageStop, match="age-verification"):
        run_stage(WithdrawnPilot(), config, out=QUIET)
    found = results(config)
    assert len(found) == 5 and {r["publicStatus"] for r in found.values()} == {"gated"}
    stopped = [json.loads(p.read_text(encoding="utf-8")) for p in config.runsDir.glob("*.json")]
    assert [r["status"] for r in stopped] == ["stopped"] and "age-verification" in stopped[0]["stopReason"]
    assert "Crawl-delay" in stopped[0]["notes"]["robots"]
    assert len([entry for entry in FakeSite.log if entry[1] != "/robots.txt"]) == 5
    with pytest.raises(StageStop, match="age-verification"):                      # a re-run asks nothing more
        run_stage(WithdrawnPilot(), config, out=QUIET)
    assert len([entry for entry in FakeSite.log if entry[1] != "/robots.txt"]) == 5


def test_gate_with_cookie_file_runs_through(tmp_path, release, site):
    FakeSite.gate = True
    host = site.split("//")[1].split(":")[0]
    cookieFile = tmp_path / "cookies.txt"
    cookieFile.write_text("# Netscape HTTP Cookie File\n" + "\t".join(
        [host, "FALSE", "/", "FALSE", "4102444800", "ageOk", "1"]) + "\n", encoding="utf-8")
    config = pilot_project(tmp_path, release, site, cookieFile=str(cookieFile))
    assert run_stage(WithdrawnPilot(), config, out=QUIET)["exitCode"] == 0
    assert "gated" not in {r["publicStatus"] for r in results(config).values()}
    assert cookieFile.read_text(encoding="utf-8").count("ageOk") == 1             # read, never rewritten


def test_falls_back_to_one_byte_get_when_head_is_refused(tmp_path, release, site):
    FakeSite.refuseHead = True
    config = pilot_project(tmp_path, release, site)
    run_stage(WithdrawnPilot(), config, out=QUIET)
    found = results(config)
    assert {r["requestMethod"] for r in found.values()} == {"GET"}
    assert found[("Data_Set_04", 17)]["publicStatus"] == "changed"


def test_refuses_to_run_without_a_user_agent(tmp_path, release, site):
    config = pilot_project(tmp_path, release, site, userAgent="")
    with pytest.raises(StageStop, match="userAgent"):
        run_stage(WithdrawnPilot(), config, out=QUIET)
    assert FakeSite.log == []
