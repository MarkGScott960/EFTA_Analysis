"""Start the review tool and, if a browser is found, open it in a private window with a throwaway profile."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from .server import ReviewApp, start_server

# (program, flags for a private window). A Chromium browser also gets a new, empty profile folder,
# so no extension, account, or assistant of the everyday profile is loaded.
BROWSERS = (("firefox", ["-private-window"]), ("msedge", ["--inprivate"]), ("chrome", ["--incognito"]))
CHROMIUM_FLAGS = ["--disable-extensions", "--no-first-run", "--no-default-browser-check", "--disable-sync",
                  "--disk-cache-size=1", "--disable-features=msEdgeSidebarV2,EdgeCopilot"]
WINDOWS_FOLDERS = {"firefox": ("Mozilla Firefox",), "msedge": ("Microsoft/Edge/Application",),
                   "chrome": ("Google/Chrome/Application",)}


def find_browser():
    """(name, path, flags) of the first browser found, or None."""
    for name, flags in BROWSERS:
        found = shutil.which(name)
        if not found and sys.platform == "win32":
            for root in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                         os.environ.get("LocalAppData")):
                for folder in WINDOWS_FOLDERS[name]:
                    candidate = Path(root or "") / folder / f"{name}.exe"
                    if root and candidate.is_file():
                        found = str(candidate)
        if found:
            return name, found, flags
    return None


def open_private_window(address):
    """Open the address in a private window. Returns (description, profile folder to delete later or None)."""
    browser = find_browser()
    if browser is None:
        return None, None
    name, path, flags = browser
    profile = None
    command = [path, *flags]
    if name != "firefox":
        profile = tempfile.mkdtemp(prefix="solo-selenium-review-")
        command += [f"--user-data-dir={profile}", *CHROMIUM_FLAGS]
    try:
        subprocess.Popen(command + [address], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        if profile:
            shutil.rmtree(profile, ignore_errors=True)
        return None, None
    return name, profile


def run_review(config, sampleId, openBrowser=True, out=print):
    app = ReviewApp(config, sampleId)
    state = app.state()                 # fails here, before anything is served, if the protected-page list is unusable
    server, address = start_server(app)
    out(f"Review sample {sampleId}: {state['labeled']} of {state['items']} items labeled"
        + ("  [PROVISIONAL tables]" if config.provisional else ""))
    out("This page is for you alone, on this machine. Open it only in a private window with no extensions")
    out("and no built-in assistant; nothing shown there may be seen by an agentic LLM.")
    out(f"Address (valid until this window is closed): {address}")
    profile = None
    if openBrowser:
        name, profile = open_private_window(address)
        out(f"Opened a private window in {name}." if name else "No browser was found; open the address yourself.")
    out("Press Ctrl+C here to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        out("Stopped. Labels are in " + str(app.logPath))
    finally:
        server.server_close()
        app.close()
        if profile:
            shutil.rmtree(profile, ignore_errors=True)
    return 0
