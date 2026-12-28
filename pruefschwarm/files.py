"""Finds the files of a project and the matching check for each."""

from __future__ import annotations

import hashlib
import os
import subprocess
from collections.abc import Callable, Iterator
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
    """Only for commands that never convert file contents, because that can start programs."""
    command = ["git", "-C", str(root), "-c", "core.fsmonitor=false", *args]
    # Without lazy fetching a repository cannot make git contact a server of its choice.
    env = {**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_OPTIONAL_LOCKS": "0"}
    done = subprocess.run(command, env=env, capture_output=True, text=True, errors="surrogateescape",
                          timeout=GIT_TIMEOUT)
    if done.returncode:
        raise ValueError(f"git: {done.stderr.strip()}")
    return done.stdout


def _blob_id(path: Path, algorithm: str) -> str:
    """The id git gives to these exact bytes."""
    content = path.read_bytes()
    return hashlib.new(algorithm, b"blob %d\0" % len(content) + content).hexdigest()


def changed_since(root: Path, base: str) -> Callable[[Path], bool]:
    """Return a function that tells whether a file differs from the git revision or is new.

    `git diff` would run filter programs from the repository's own config, so the files are
    compared here. Files that git converts, for example line endings, may count as changed.
    """
    try:
        commit = _git(root, "rev-parse", "--verify", "--end-of-options", f"{base}^{{commit}}").strip()
    except ValueError as exc:
        raise ValueError(f"unknown revision {base!r} ({exc})") from exc
    old = {}
    for entry in _git(root, "ls-tree", "-r", "-z", commit).split("\0"):
        if entry:
            info, name = entry.split("\t", 1)
            old[Path(name)] = info.split()[2]
    listed = _git(root, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")
    ignored = {Path(name) for name in listed.split("\0") if name}
    algorithm = "sha256" if len(commit) == 64 else "sha1"

    def is_changed(path: Path) -> bool:
        if path in old:
            return _blob_id(root / path, algorithm) != old[path]
        return path not in ignored
    return is_changed


def jobs_for(root: Path, base: str | None = None) -> list[Job]:
    is_changed = (lambda path: True) if base is None else changed_since(root, base)
    jobs = []
    for path in project_files(root):
        check = check_for(path)
        # HTML pages always count: a deleted file breaks links in pages nobody touched.
        if check and (check == "html" or is_changed(path)):
            jobs.append(Job(check, str(path)))
    return jobs
