import json
import subprocess
from pathlib import Path

import pytest

from pruefschwarm.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples"


def git(root, *args):
    identity = ["-c", "user.name=test", "-c", "user.email=test@example.org"]
    subprocess.run(["git", "-C", str(root), *identity, *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "old.py").write_text("def (\n")
    (tmp_path / "index.html").write_text('<a href="page.html">x</a>')
    (tmp_path / "page.html").write_text("")
    git(tmp_path, "init")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "start")
    return tmp_path


def targets(capsys, *args):
    code = main([*map(str, args), "--json"])
    return code, {r["target"]: r["status"] for r in json.loads(capsys.readouterr().out)}


def test_example_shows_every_planted_problem(capsys):
    code, found = targets(capsys, "check", EXAMPLES / "broken_shop")
    assert code == 1
    assert found.pop("prices.py") == "PASS"
    assert len(found) == 5 and set(found.values()) == {"FAIL"}


def test_job_file(capsys):
    code, found = targets(capsys, "run", EXAMPLES / "jobs.json", "--root", EXAMPLES / "broken_shop")
    assert code == 1 and len(found) == 2


def test_clean_project_ends_with_zero(tmp_path):
    (tmp_path / "a.py").write_text("x = 1\n")
    assert main(["check", str(tmp_path)]) == 0


def test_could_not_check_is_different_from_found_something(tmp_path):
    jobs = tmp_path / "jobs.json"
    jobs.write_text('[{"check": "nope", "target": "x"}]')
    assert main(["run", str(jobs), "--root", str(tmp_path)]) == 2
    assert main(["check", str(tmp_path / "missing")]) == 2


def test_folder_without_files_is_not_a_success(tmp_path):
    assert main(["check", str(tmp_path)]) == 2


def test_dependencies_and_symlinks_are_left_out(tmp_path, capsys):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "x.py").write_text("def (")
    (tmp_path / "a.py").write_text("")
    (tmp_path / "link.py").symlink_to("/etc/hostname")
    assert targets(capsys, "check", tmp_path) == (0, {"a.py": "PASS"})


def test_base_checks_changed_and_new_files(repo, capsys):
    (repo / "ümlaut.py").write_text("def (\n")
    assert targets(capsys, "check", repo, "--base", "HEAD")[1] == {
        "ümlaut.py": "FAIL", "index.html": "PASS", "page.html": "PASS"}


def test_base_finds_links_to_deleted_files(repo, capsys):
    (repo / "page.html").unlink()
    assert targets(capsys, "check", repo, "--base", "HEAD") == (1, {"index.html": "FAIL"})


@pytest.mark.parametrize("base", ["missing", "--output=trace"])
def test_invalid_base_is_reported(repo, base):
    assert main(["check", str(repo), f"--base={base}"]) == 2
    assert not (repo / "trace").exists()


def test_base_never_starts_programs_from_the_git_config(repo, tmp_path_factory, capsys):
    trace = tmp_path_factory.mktemp("outside") / "trace"
    (repo / ".gitattributes").write_text("*.py filter=evil\n")
    git(repo, "config", "filter.evil.clean", f"touch '{trace}'; cat")
    git(repo, "config", "core.fsmonitor", f"touch '{trace}'; false")
    (repo / "old.py").write_text("x = 1\n")
    assert targets(capsys, "check", repo, "--base", "HEAD")[1]["old.py"] == "PASS"
    assert not trace.exists()


def test_base_leaves_out_ignored_files_and_works_in_a_subfolder(repo, capsys):
    (repo / "sub").mkdir()
    (repo / "sub" / "same.py").write_text("x = 1\n")
    git(repo, "add", ".")
    git(repo, "commit", "-m", "sub")
    (repo / ".gitignore").write_text("ignored.py\n")
    (repo / "sub" / "ignored.py").write_text("")
    (repo / "sub" / "staged.py").write_text("")
    git(repo, "add", ".")
    assert targets(capsys, "check", repo / "sub", "--base", "HEAD") == (0, {"staged.py": "PASS"})
