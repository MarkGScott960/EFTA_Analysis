"""Shared fixtures. Everything is synthetic and lives in pytest's temporary folders."""
import shutil
import sys
from pathlib import Path

import pytest
import yaml

TESTS_DIR = Path(__file__).resolve().parent
REPO_DIR = TESTS_DIR.parent
sys.path.insert(0, str(TESTS_DIR))
sys.path.insert(0, str(TESTS_DIR / "fixtures"))

from make_fixtures import make_fixtures  # noqa: E402

from solo_selenium import io as ssio  # noqa: E402
from solo_selenium.config import load_config  # noqa: E402

FIXTURE_EXPECTED = {
    "filesRows": 27,
    "includedRows": 21,
    "gapPagesBySet": {"Data_Set_01": 2},
    "numberingArtifactPagesBySet": {"Data_Set_04": 29},
    "overlapRows": 1,
    "consecutiveNumberOverlapRows": 1,
    "betweenSetsPages": 4,
}


DERIVE_SETTINGS = {"hasTextMinChars": 20, "alphaWordMinLetters": 2, "alphaWordMaxLetters": 15,
                   "fullPageImageMinCoverage": 0.8, "standardDrawingMinAreaShare": 0.5, "lightFillMinLuminance": 500}


@pytest.fixture(scope="session")
def release(tmp_path_factory):
    """The synthetic release: (rawDir, manifestPath). Built once; treated as read-only."""
    return make_fixtures(tmp_path_factory.mktemp("release"))


def write_project(projectDir, rawDir, manifestPath, **overrides):
    """A throwaway project folder with its own config and data folder; returns its Config."""
    projectDir = Path(projectDir)
    projectDir.mkdir(parents=True, exist_ok=True)
    if not (projectDir / "schemas").exists():
        shutil.copytree(REPO_DIR / "schemas", projectDir / "schemas")
    if not (projectDir / "reference").exists():
        shutil.copytree(REPO_DIR / "reference", projectDir / "reference")
    committed = {
        "excludedSets": ["Data_Set_00"],
        "manifestPath": str(manifestPath),
        "manifestSha256": ssio.sha256_file(manifestPath),
        "numberingArtifacts": [{"dataSet": "Data_Set_04", "afterFileId": 31, "reason": "late-numbered files"}],
        "dataDir": "data",
        "maxPagesPerFile": None,
        "seed": 20261215,
        "filesPerPart": 4,
        "maxErrorRate": 0.5,
        "layer0Expected": FIXTURE_EXPECTED,
        "wordPilot": {"perSet": 2000, "longPerSet": 200, "runs": 150, "runLength": 10,
                      "longFilePages": 20, "maxPagesPerFile": 300, "expectedSampleSize": 23},
        "layer1": {"pagesPerPart": 5, "storeWordFontSize": True, "storeChars": True, "storePdfObjects": True},
        "layer1MaxErrorRate": 0.5,
        "layer1Derive": dict(DERIVE_SETTINGS),
        "protectedPages": {"definitionVersion": 0, "minWordBoxCoverage": None, "minAlphaWordShare": None},
    }
    local = {"dataRoot": str(rawDir), "workers": 1}
    for key, value in overrides.items():
        (local if key in ("dataRoot", "workers", "userAgent", "cookieFile") else committed)[key] = value
    (projectDir / "config.yaml").write_text(yaml.safe_dump(committed), encoding="utf-8")
    (projectDir / "config.local.yaml").write_text(yaml.safe_dump(local), encoding="utf-8")
    # Tests run provisional: a throwaway folder has no commit, and nothing here is a layer table.
    return load_config(projectDir, provisional=True)


@pytest.fixture
def project(tmp_path, release):
    rawDir, manifestPath = release
    return write_project(tmp_path / "project", rawDir, manifestPath)


def snapshot(folder):
    """{relative path: sha256} for every file under a folder."""
    folder = Path(folder)
    return {str(p.relative_to(folder)): ssio.sha256_file(p) for p in sorted(folder.rglob("*")) if p.is_file()}
