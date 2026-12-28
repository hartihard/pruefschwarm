"""Finds the files of a project and the matching check for each."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

from .checks.syntax import SUFFIXES as SYNTAX_SUFFIXES
from .core import Job

IGNORED_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build"}
HTML_SUFFIXES = {".html", ".htm"}
# These files allow comments, which plain JSON does not.
JSON_WITH_COMMENTS = ("tsconfig", "jsconfig")
GIT_TIMEOUT = 30


def check_for(path: Path) -> str | None:
    suffix = path.suffix.lower()
    if suffix in HTML_SUFFIXES:
        return "html"
    if suffix == ".log":
        return "log_summary"
    if suffix == ".json" and path.name.startswith(JSON_WITH_COMMENTS):
        return None
    return "syntax" if suffix in SYNTAX_SUFFIXES else None


def project_files(root: Path) -> Iterator[Path]:
    """Yield relative paths. Symbolic links are left out, they may lead anywhere."""
    for folder, dirs, names in os.walk(root):
        dirs[:] = sorted(name for name in dirs if name not in IGNORED_DIRS)
        for name in sorted(names):
            path = Path(folder, name)
            if not path.is_symlink():
                yield path.relative_to(root)


def _git(root: Path, *args: str) -> str:
    # Without these settings a repository could start its own programs through git.
    command = ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args]
    done = subprocess.run(command, capture_output=True, text=True, errors="surrogateescape",
                          timeout=GIT_TIMEOUT)
    if done.returncode:
        raise ValueError(f"git: {done.stderr.strip()}")
    return done.stdout


def changed_files(root: Path, base: str) -> set[Path]:
    """Files that differ from the git revision, including new ones git does not track yet."""
    commit = _git(root, "rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}").strip()
    changed = _git(root, "diff", "--name-only", "--relative", "--no-ext-diff", "--no-textconv", "-z", commit, "--")
    new = _git(root, "ls-files", "--others", "--exclude-standard", "-z")
    return {Path(name) for name in (changed + new).split("\0") if name}


def jobs_for(root: Path, base: str | None = None) -> list[Job]:
    changed = None if base is None else changed_files(root, base)
    jobs = []
    for path in project_files(root):
        check = check_for(path)
        # HTML pages always count: a deleted file breaks links in pages nobody touched.
        if check and (changed is None or path in changed or check == "html"):
            jobs.append(Job(check, str(path)))
    return jobs
