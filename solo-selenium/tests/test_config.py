import pytest
import yaml

from conftest import write_project
from solo_selenium.config import ConfigError, load_config


def rewrite(project, fileName, change):
    path = project.projectDir / fileName
    content = yaml.safe_load(path.read_text(encoding="utf-8"))
    change(content)
    path.write_text(yaml.safe_dump(content), encoding="utf-8")


def test_loads_and_merges(project, release):
    assert project.dataRoot == release[0]
    assert project.workers == 1
    assert project.dataDir == project.projectDir / "data" / "provisional" and project.provisional
    assert load_config(project.projectDir).dataDir == project.projectDir / "data"
    assert project.numberingArtifacts == (("Data_Set_04", 31, "late-numbered files"),)


def test_missing_data_root_key_is_refused(project):
    rewrite(project, "config.local.yaml", lambda c: c.pop("dataRoot"))
    with pytest.raises(ConfigError, match="dataRoot"):
        load_config(project.projectDir)


def test_missing_local_file_is_refused(project):
    (project.projectDir / "config.local.yaml").unlink()
    with pytest.raises(ConfigError, match="config.local.yaml"):
        load_config(project.projectDir)


def test_data_root_path_need_not_exist_for_loading(tmp_path, release):
    config = write_project(tmp_path / "p", tmp_path / "no-such-release", release[1])
    assert not config.dataRoot.exists()


def test_data_dir_inside_data_root_is_refused(tmp_path, release):
    rawDir, manifestPath = release
    with pytest.raises(ConfigError, match="inside dataRoot"):
        write_project(tmp_path / "p", rawDir, manifestPath, dataDir=str(rawDir / "out"))
    with pytest.raises(ConfigError, match="inside dataRoot"):
        write_project(tmp_path / "q", rawDir, manifestPath, dataDir=str(rawDir))


def test_machine_settings_do_not_belong_in_committed_config(project):
    rewrite(project, "config.yaml", lambda c: c.update(workers=4))
    with pytest.raises(ConfigError, match="machine setting"):
        load_config(project.projectDir)


def test_unknown_key_and_wrong_type_are_refused(project):
    rewrite(project, "config.yaml", lambda c: c.update(surprise=1))
    with pytest.raises(ConfigError, match="unknown key"):
        load_config(project.projectDir)
    rewrite(project, "config.yaml", lambda c: (c.pop("surprise"), c.update(seed="abc")))
    with pytest.raises(ConfigError, match="wrong type"):
        load_config(project.projectDir)


def test_numbering_artifact_needs_a_reason(project):
    rewrite(project, "config.yaml", lambda c: c["numberingArtifacts"][0].update(reason=" "))
    with pytest.raises(ConfigError, match="reason"):
        load_config(project.projectDir)


def test_config_hash_ignores_machine_settings(project):
    before = project.configHash
    rewrite(project, "config.local.yaml", lambda c: c.update(workers=7))
    assert load_config(project.projectDir).configHash == before
    rewrite(project, "config.yaml", lambda c: c.update(seed=1))
    assert load_config(project.projectDir).configHash != before
