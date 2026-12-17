from conftest import write_project
from solo_selenium.__main__ import main
from solo_selenium.environment_report import render_environment_report


def test_codebook_command_writes_the_codebook(project, capsys):
    assert main(["--provisional", "--projectDir", str(project.projectDir), "codebook"]) == 0
    text = (project.docsDir / "codebook.md").read_text(encoding="utf-8")
    assert "## files" in text and "## gaps" in text and "`excludeReason`" in text
    assert "3 (public)" in text


def test_layer0_through_the_command_line(tmp_path, release, capsys):
    unset = write_project(tmp_path / "unset", *release, manifestSha256=None)
    assert main(["--provisional", "--projectDir", str(unset.projectDir), "run", "layer0"]) == 2
    assert "manifestSha256:" in capsys.readouterr().out
    ready = write_project(tmp_path / "ready", *release)
    assert main(["--provisional", "--projectDir", str(ready.projectDir), "run", "layer0"]) == 0
    assert main(["--provisional", "--projectDir", str(ready.projectDir), "run", "layer0", "--check"]) == 0
    capsys.readouterr()
    assert main(["--provisional", "--projectDir", str(ready.projectDir), "layer0-counts"]) == 0
    assert capsys.readouterr().out.split()[0] == "27"
    assert main(["--provisional", "--projectDir", str(ready.projectDir), "run", "no-such-stage"]) == 2


def test_word_pilot_and_report_through_the_command_line(project, capsys):
    assert main(["--provisional", "--projectDir", str(project.projectDir), "word-pilot-report"]) == 2   # no run yet
    assert main(["--provisional", "--projectDir", str(project.projectDir), "run", "word-pilot"]) == 0
    assert main(["--provisional", "--projectDir", str(project.projectDir), "word-pilot-report"]) == 0
    assert (project.reportsDir / "word-pilot.md").is_file()


def test_environment_report_lists_machine_and_packages(project):
    text = render_environment_report(project)
    for expected in ("## Machine", "Logical cores", "## Software", "- Python: 3.", "| pymupdf |", "| pyarrow |",
                     "| duckdb |"):
        assert expected.lower() in text.lower()
