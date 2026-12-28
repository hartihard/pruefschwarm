"""Groups similar errors of a log file. Known secret patterns are masked in the output."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Iterator

from ..core import FAIL, Job, Outcome, verdict
from ..guard import Guard

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_LINE_CHARS = 1000
MAX_TEXT_CHARS = 200
MAX_GROUPS = 5000
TOP_GROUPS = 20
OTHER = "(further different errors)"
TRACEBACK = "Traceback (most recent call last)"

# The first level in a line counts: "INFO last status: ERROR" is not an error.
_LEVEL = re.compile(r"\b(DEBUG|INFO|NOTICE|WARNING|WARN|ERROR|CRITICAL|FATAL)\b"
                    r"|\b(debug|info|warning|error|fatal)\s*:"
                    r"|\blevel=\"?(debug|info|warning|warn|error|critical|fatal)\b")
_ERRORS = {"ERROR", "CRITICAL", "FATAL"}
_WARNINGS = {"WARNING", "WARN"}

_SECRET_NAME = r"[\w-]*(?:password|passwd|secret|token|api[_-]?key|authorization|cookie)[\w-]*"
# The order matters: secrets first, single numbers last.
_REPLACEMENTS = (
    (re.compile(r"(://[^\s/:@]*:)[^\s/]+@"), r"\1<secret>@"),
    # These headers may hold several values, so the rest of the line goes.
    (re.compile(r"(?i)(\b(?:proxy-)?authorization|\b(?:set-)?cookie)([\"']?\s*[:=]).*"), r"\1\2 <secret>"),
    (re.compile(r"(?i)\b(?:bearer|basic)\s+\S+"), "<secret>"),
    (re.compile(rf"(?i)({_SECRET_NAME}[\"']?\s*[:=]\s*)(?:\"[^\"]*\"|'[^']*'|[^\s,;}}]+)"), r"\1<secret>"),
    (re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+"), "<mail>"),
    (re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|[+-]\d\d:?\d\d)?"), "<time>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
    # Long strings with a digit: keys, hashes, session ids.
    (re.compile(r"(?<![\w-])(?=[\w-]*\d)[\w-]{20,}"), "<id>"),
)
# Keeps an HTTP status, because 404 and 500 are different problems.
_NUMBER = re.compile(r"(?i)(\b(?:http|status|code)[\"'\s:=]{1,3}[1-5]\d\d\b)|\d+(?:[.,]\d+)*")


def level_of(line: str) -> str | None:
    match = _LEVEL.search(line)
    if match is None:
        return None
    level = next(group for group in match.groups() if group).upper()
    if level in _ERRORS:
        return "ERROR"
    return "WARNING" if level in _WARNINGS else None


def normalize(line: str) -> str:
    text = line.strip()
    for pattern, replacement in _REPLACEMENTS:
        text = pattern.sub(replacement, text)
    return _NUMBER.sub(lambda match: match[1] or "<n>", text)[:MAX_TEXT_CHARS]


def events(lines: Iterable[str]) -> Iterator[tuple[str, str]]:
    """Yield (level, line). A traceback counts as one error, named after its exception."""
    in_traceback = False
    for line in lines:
        if TRACEBACK in line:
            if in_traceback:
                yield "ERROR", TRACEBACK
            in_traceback = True
        elif in_traceback:
            if line.strip() and not line[0].isspace():
                in_traceback = False
                yield "ERROR", line
        elif level := level_of(line):
            yield level, line
    if in_traceback:
        yield "ERROR", TRACEBACK


def check_log(job: Job, guard: Guard) -> Outcome:
    path = guard.path(job.target)
    if not path.is_file():
        return Outcome(FAIL, ("file does not exist",))
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"file is larger than {MAX_FILE_BYTES // 1024 // 1024} MiB")
    groups: Counter[str] = Counter()
    warnings = 0
    with path.open(encoding="utf-8", errors="replace") as file:
        for level, line in events(text[:MAX_LINE_CHARS] for text in file):
            if level == "WARNING":
                warnings += 1
                continue
            text = normalize(line)
            groups[text if text in groups or len(groups) < MAX_GROUPS else OTHER] += 1
    findings = [f"{count}x {text}" for text, count in groups.most_common(TOP_GROUPS)]
    return verdict(findings, errors=groups.total(), warnings=warnings,
                   hidden_groups=max(0, len(groups) - TOP_GROUPS))
