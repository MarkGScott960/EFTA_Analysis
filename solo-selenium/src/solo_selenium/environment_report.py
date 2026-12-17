"""Generate docs/environment-report.md: the machine and software that produce the data."""
import datetime
import importlib.metadata
import os
import platform
import shutil
import subprocess
import sys

from . import io as ssio


def _run(command, encoding="utf-8"):
    try:
        done = subprocess.run(command, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return (done.stdout or done.stderr).decode(encoding, errors="replace").replace("\x00", "").strip()


def _memory_bytes():
    if sys.platform == "win32":
        import ctypes

        class MemoryStatus(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong),
                        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
                        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
                        ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        status = MemoryStatus()
        status.dwLength = ctypes.sizeof(MemoryStatus)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
            return status.ullTotalPhys
        return None
    try:
        return os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    except (ValueError, OSError, AttributeError):
        return None


def _find_rscript():
    """Rscript on PATH, or else the newest version under Program Files\\R (Windows)."""
    found = shutil.which("Rscript")
    if found:
        return found
    base = os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "R")
    if os.path.isdir(base):
        for name in sorted(os.listdir(base), reverse=True):
            candidate = os.path.join(base, name, "bin", "Rscript.exe")
            if os.path.isfile(candidate):
                return candidate
    return "Rscript"


def _free_disk(path):
    probe = path
    while not os.path.exists(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return None
        probe = parent
    usage = shutil.disk_usage(probe)
    return usage.free, usage.total


def _license_of(dist):
    meta = dist.metadata
    value = meta.get("License-Expression") or ""
    if not value:
        classifiers = [c.split("::")[-1].strip() for c in meta.get_all("Classifier") or []
                       if c.startswith("License ::")]
        value = "; ".join(classifiers)
    if not value:
        value = " ".join((meta.get("License") or "").split())
        if len(value) > 80:
            value = value[:77] + "..."
    return value or "not stated in package metadata"


def render_environment_report(config):
    gigabyte = 1e9
    memory = _memory_bytes()
    lines = ["# Environment report", "",
             f"Generated {datetime.date.today().isoformat()} by `python -m solo_selenium environment-report`. "
             "Regenerate after any change to the machine or the lock files.", "",
             "## Machine", "",
             f"- Operating system: {platform.platform()}",
             f"- Processor: {platform.processor() or platform.machine()}",
             f"- Logical cores: {os.cpu_count()}",
             f"- RAM: {memory / gigabyte:.1f} GB" if memory else "- RAM: could not be read"]
    for label, path in (("data drive (dataRoot)", str(config.dataRoot)), ("repo drive", str(config.projectDir))):
        usage = _free_disk(path)
        lines.append(f"- Free disk, {label}: {usage[0] / gigabyte:,.1f} GB of {usage[1] / gigabyte:,.1f} GB"
                     if usage else f"- Free disk, {label}: path not reachable")
    gpu = _run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"])
    lines.append(f"- GPU visible: {'yes (' + '; '.join(gpu.splitlines()) + ')' if gpu else 'none seen by nvidia-smi'}. "
                 "Nothing in phase 0 uses a GPU.")
    lines.append(f"- Configured workers: {config.workers}")
    lines += ["", "## WSL distributions (`wsl -l -v`)", ""]
    wsl = _run(["wsl", "-l", "-v"], encoding="utf-16-le") if sys.platform == "win32" else None
    lines += ["```", wsl, "```"] if wsl else ["Not available on this machine, or WSL is not installed."]
    lines += ["", "## Software", "",
              f"- Python: {platform.python_version()} ({platform.python_implementation()}, {sys.executable})"]
    rVersion = _run([_find_rscript(), "--version"])
    lines.append(f"- R: {rVersion.splitlines()[0] if rVersion else 'Rscript not found on PATH or under Program Files'}")
    uvVersion = _run(["uv", "--version"])
    lines.append(f"- uv: {uvVersion or 'not found on PATH'}")
    lines += ["", "## Python packages in this environment", "",
              "| Package | Version | License (from package metadata) |", "|---|---|---|"]
    seen = {}
    for dist in importlib.metadata.distributions():
        name = dist.metadata.get("Name")
        if name:
            seen[name.lower()] = (name, dist.version, _license_of(dist))
    for key in sorted(seen):
        name, version, license_ = seen[key]
        lines.append(f"| {name} | {version} | {license_.replace('|', '/')} |")
    lines += ["", "PyMuPDF is AGPL or commercial, which is why this folder's code is AGPL-3.0. "
              "R packages and their versions are recorded in `renv.lock`.", ""]
    return "\n".join(lines)


def write_environment_report(config):
    path = config.docsDir / "environment-report.md"
    ssio.write_text_atomic(render_environment_report(config), path, config.dataRoot)
    return path
