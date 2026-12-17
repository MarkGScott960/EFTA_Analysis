"""Load and validate the run configuration.

config.yaml (committed) holds everything that defines a run. config.local.yaml
(git-ignored) holds only what differs by machine: dataRoot and workers. The loader
merges them, checks types, and refuses a layout in which a stage could write into
the raw release.
"""
import dataclasses
import hashlib
import json
from pathlib import Path

import yaml

PROJECT_DIR = Path(__file__).resolve().parents[2]
LOCAL_KEYS = {"dataRoot": str, "workers": int, "userAgent": str, "cookieFile": str}
OPTIONAL_LOCAL_KEYS = {"userAgent", "cookieFile"}
COMMITTED_KEYS = {
    "excludedSets": list,
    "manifestPath": str,
    "manifestSha256": (str, type(None)),
    "numberingArtifacts": list,
    "dataDir": str,
    "maxPagesPerFile": (int, type(None)),
    "seed": int,
    "filesPerPart": int,
    "maxErrorRate": (int, float),
    "layer0Expected": (dict, type(None)),
    "wordPilot": dict,
    "withdrawnCheck": (dict, type(None)),
    "listingProbe": (dict, type(None)),
    "objectsPilot": (dict, type(None)),
    "layer1": (dict, type(None)),
    "layer1MaxErrorRate": (int, float, type(None)),
    "layer1Derive": (dict, type(None)),
    "protectedPages": (dict, type(None)),
    "review": (dict, type(None)),
}
OPTIONAL_COMMITTED_KEYS = {"layer0Expected", "withdrawnCheck", "listingProbe", "objectsPilot",
                           "layer1", "layer1MaxErrorRate", "layer1Derive", "protectedPages", "review"}
PROVISIONAL_DIR = "provisional"
WITHDRAWN_KEYS = {"urlPattern": str, "robotsUrl": str, "pauseSeconds": (int, float),
                  "timeoutSeconds": (int, float), "pilotSize": int, "maxConsecutiveErrors": int}
WORD_PILOT_KEYS = ("perSet", "longPerSet", "runs", "runLength", "longFilePages",
                   "maxPagesPerFile", "expectedSampleSize")


class ConfigError(Exception):
    """The configuration is missing something or would be unsafe to run."""


@dataclasses.dataclass(frozen=True)
class Config:
    projectDir: Path
    dataRoot: Path
    dataDir: Path
    manifestPath: Path
    manifestSha256: str | None
    excludedSets: tuple
    numberingArtifacts: tuple
    maxPagesPerFile: int | None
    seed: int
    filesPerPart: int
    maxErrorRate: float
    layer0Expected: dict | None
    wordPilot: dict
    withdrawnCheck: dict | None
    workers: int
    userAgent: str | None
    cookieFile: Path | None
    committed: dict
    configHash: str
    provisional: bool = False       # True: every output goes under data/provisional (tests and trials)

    def stage_config_hash(self, keys):
        """Hash of the committed settings a stage declares as defining its output."""
        subset = {key: self.committed.get(key) for key in sorted(keys)}
        canonical = json.dumps(subset, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return hashlib.sha256(canonical.encode("ascii")).hexdigest()

    @property
    def schemasDir(self):
        return self.projectDir / "schemas"

    @property
    def reportsDir(self):
        # A provisional run must never replace a committed report.
        return (self.dataDir / "reports") if self.provisional else (self.projectDir / "reports")

    @property
    def referenceDir(self):
        return self.projectDir / "reference"

    @property
    def provenanceDir(self):
        """Committed copies of finished run records (hashes and counts only)."""
        return (self.dataDir / "provenance-runs") if self.provisional else (self.projectDir / "provenance" / "runs")

    @property
    def docsDir(self):
        return self.projectDir / "docs"

    @property
    def runsDir(self):
        return self.dataDir / "runs"


def is_inside(child, parent):
    """True when child is parent or lies under it (after resolving both)."""
    child = Path(child).resolve()
    parent = Path(parent).resolve()
    return child == parent or parent in child.parents


def _read_yaml(path, label):
    try:
        with open(path, encoding="utf-8") as handle:
            content = yaml.safe_load(handle)
    except FileNotFoundError:
        raise ConfigError(f"{label} not found: {path}") from None
    if content is None:
        content = {}
    if not isinstance(content, dict):
        raise ConfigError(f"{label} must be a mapping of keys to values: {path}")
    return content


def _check_types(content, spec, label, optional=()):
    for key in content:
        if key not in spec:
            raise ConfigError(f"{label}: unknown key '{key}'")
    for key, expected in spec.items():
        if key not in content:
            if key in optional:
                continue
            raise ConfigError(f"{label}: required key '{key}' is missing")
        value = content[key]
        if isinstance(value, bool) or not isinstance(value, expected):
            raise ConfigError(f"{label}: key '{key}' has the wrong type ({type(value).__name__})")


def _resolve(projectDir, value):
    path = Path(value)
    return path if path.is_absolute() else (projectDir / path)


def load_config(projectDir=None, configPath=None, localPath=None, provisional=False):
    """Return a validated Config. Raises ConfigError with a plain message otherwise.

    provisional=True moves every output (tables, run records, reports) under
    data/provisional, so a trial or a test can never be mistaken for a layer table.
    """
    projectDir = Path(projectDir).resolve() if projectDir else PROJECT_DIR
    configPath = Path(configPath) if configPath else projectDir / "config.yaml"
    localPath = Path(localPath) if localPath else projectDir / "config.local.yaml"

    committed = _read_yaml(configPath, "config.yaml")
    for key in LOCAL_KEYS:
        if key in committed:
            raise ConfigError(f"config.yaml: '{key}' is a machine setting and belongs in config.local.yaml")
    _check_types(committed, COMMITTED_KEYS, "config.yaml", OPTIONAL_COMMITTED_KEYS)

    local = _read_yaml(localPath, "config.local.yaml (copy config.local.example.yaml and edit it)")
    if "dataRoot" not in local or not str(local.get("dataRoot") or "").strip():
        raise ConfigError("config.local.yaml: required key 'dataRoot' is missing")
    local.setdefault("workers", 1)
    _check_types(local, LOCAL_KEYS, "config.local.yaml", OPTIONAL_LOCAL_KEYS)
    if local["workers"] < 1:
        raise ConfigError("config.local.yaml: 'workers' must be at least 1")

    for item in committed["excludedSets"]:
        if not isinstance(item, str):
            raise ConfigError("config.yaml: 'excludedSets' must be a list of data set names")
    artifacts = []
    for item in committed["numberingArtifacts"]:
        if (not isinstance(item, dict) or set(item) != {"dataSet", "afterFileId", "reason"}
                or not isinstance(item["dataSet"], str) or not isinstance(item["afterFileId"], int)
                or not isinstance(item["reason"], str) or not item["reason"].strip()):
            raise ConfigError("config.yaml: each 'numberingArtifacts' entry needs dataSet, "
                              "afterFileId (a number), and a non-empty reason")
        artifacts.append((item["dataSet"], item["afterFileId"], item["reason"].strip()))
    if len({(a[0], a[1]) for a in artifacts}) != len(artifacts):
        raise ConfigError("config.yaml: 'numberingArtifacts' lists the same place twice")
    wordPilot = committed["wordPilot"]
    for key in WORD_PILOT_KEYS:
        if not isinstance(wordPilot.get(key), int) or isinstance(wordPilot.get(key), bool):
            raise ConfigError(f"config.yaml: 'wordPilot.{key}' must be a whole number")
    if set(wordPilot) != set(WORD_PILOT_KEYS):
        raise ConfigError("config.yaml: 'wordPilot' has unknown keys")
    withdrawn = committed.get("withdrawnCheck")
    if withdrawn is not None:
        _check_types(withdrawn, WITHDRAWN_KEYS, "config.yaml withdrawnCheck")
        if "{setNumber}" not in withdrawn["urlPattern"] or "{fileName}" not in withdrawn["urlPattern"]:
            raise ConfigError("config.yaml: withdrawnCheck.urlPattern needs {setNumber} and {fileName}")
        if withdrawn["pauseSeconds"] < 0 or withdrawn["pilotSize"] < 1:
            raise ConfigError("config.yaml: withdrawnCheck.pauseSeconds or pilotSize is out of range")
    objects = committed.get("objectsPilot")
    if objects is not None:
        whole = lambda values: isinstance(values, list) and values and all(isinstance(v, int) and v > 0 for v in values)
        if (set(objects) != {"maxPagesPerFile", "renderPagesPerFile", "renderDpi", "renderSets"}
                or not isinstance(objects["maxPagesPerFile"], int) or objects["maxPagesPerFile"] < 1
                or not isinstance(objects["renderPagesPerFile"], int) or objects["renderPagesPerFile"] < 0
                or not whole(objects["renderDpi"]) or not whole(objects["renderSets"])):
            raise ConfigError("config.yaml: objectsPilot needs maxPagesPerFile, renderPagesPerFile, "
                              "renderDpi (a list), and renderSets (a list of set numbers)")
    listing = committed.get("listingProbe")
    if listing is not None:
        if (set(listing) != {"urlPattern", "setNumber", "pages"} or not isinstance(listing["urlPattern"], str)
                or "{setNumber}" not in listing["urlPattern"] or "{page}" not in listing["urlPattern"]
                or not isinstance(listing["setNumber"], int) or not isinstance(listing["pages"], list)
                or not 1 <= len(listing["pages"]) <= 5 or not all(isinstance(p, int) for p in listing["pages"])):
            raise ConfigError("config.yaml: listingProbe needs urlPattern (with {setNumber} and {page}), "
                              "setNumber, and a list of 1 to 5 page numbers")
    cookieFile = Path(local["cookieFile"]) if local.get("cookieFile") else None
    if cookieFile is not None and not cookieFile.is_absolute():
        raise ConfigError("config.local.yaml: 'cookieFile' must be an absolute path")
    if committed["filesPerPart"] < 1:
        raise ConfigError("config.yaml: 'filesPerPart' must be at least 1")
    if not 0 <= committed["maxErrorRate"] <= 1:
        raise ConfigError("config.yaml: 'maxErrorRate' must be between 0 and 1")
    if committed["maxPagesPerFile"] is not None and committed["maxPagesPerFile"] < 1:
        raise ConfigError("config.yaml: 'maxPagesPerFile' must be null or at least 1")
    sha = committed["manifestSha256"]
    if sha is not None and (len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha)):
        raise ConfigError("config.yaml: 'manifestSha256' must be null or 64 lowercase hex characters")

    dataRoot = Path(local["dataRoot"])
    if not dataRoot.is_absolute():
        raise ConfigError("config.local.yaml: 'dataRoot' must be an absolute path")
    dataDir = _resolve(projectDir, committed["dataDir"])
    if is_inside(dataDir, dataRoot):
        raise ConfigError(f"dataDir ({dataDir}) is inside dataRoot ({dataRoot}). "
                          "The raw release is read-only; outputs must live elsewhere.")
    if is_inside(dataRoot, dataDir):
        raise ConfigError(f"dataRoot ({dataRoot}) is inside dataDir ({dataDir}). Keep them apart.")
    if provisional:
        dataDir = dataDir / PROVISIONAL_DIR
    rate = committed.get("layer1MaxErrorRate")
    if rate is not None and not 0 <= rate <= 1:
        raise ConfigError("config.yaml: 'layer1MaxErrorRate' must be between 0 and 1")

    canonical = json.dumps(committed, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return Config(
        projectDir=projectDir,
        dataRoot=dataRoot,
        dataDir=dataDir,
        manifestPath=_resolve(projectDir, committed["manifestPath"]),
        manifestSha256=sha,
        excludedSets=tuple(committed["excludedSets"]),
        numberingArtifacts=tuple(artifacts),
        maxPagesPerFile=committed["maxPagesPerFile"],
        seed=committed["seed"],
        filesPerPart=committed["filesPerPart"],
        maxErrorRate=float(committed["maxErrorRate"]),
        layer0Expected=committed.get("layer0Expected"),
        wordPilot=dict(wordPilot),
        withdrawnCheck=dict(withdrawn) if withdrawn else None,
        workers=local["workers"],
        userAgent=(local.get("userAgent") or "").strip() or None,
        cookieFile=cookieFile,
        committed=committed,
        configHash=hashlib.sha256(canonical.encode("ascii")).hexdigest(),
        provisional=bool(provisional),
    )


def require_data_root(config):
    """For stages that open PDFs: the raw release has to be reachable."""
    if not config.dataRoot.is_dir():
        raise ConfigError(f"dataRoot does not exist or is not a folder: {config.dataRoot}")
