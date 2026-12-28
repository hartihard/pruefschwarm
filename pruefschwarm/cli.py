"""Command line. Exit code 0: no findings, 1: findings, 2: something could not be checked."""

from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from .core import DEFAULT_WORKERS, ERROR, FAIL, PASS, TIMEOUT, Job, Result, run_jobs
from .files import jobs_for
from .guard import Guard

EXIT_OK, EXIT_FINDINGS, EXIT_INCOMPLETE = 0, 1, 2


def read_jobs(path: Path) -> list[Job]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("the job file must contain a list")
    return [Job(**entry) for entry in data]


def exit_code(results: list[Result]) -> int:
    statuses = {result.status for result in results}
    if statuses & {ERROR, TIMEOUT}:
        return EXIT_INCOMPLETE
    return EXIT_FINDINGS if FAIL in statuses else EXIT_OK


def as_text(results: list[Result], seconds: float) -> str:
    lines = []
    for result in results:
        if result.status != PASS:
            lines.append(f"{result.status:<8}{result.check:<12}{result.target}")
            lines += [f"{'':8}- {finding}" for finding in result.findings]
    counts = Counter(result.status for result in results)
    summary = ", ".join(f"{count} {status}" for status, count in sorted(counts.items()))
    return "\n".join([*lines, f"{len(results)} checks in {seconds:.1f}s: {summary or 'nothing to do'}"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pruefschwarm", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    check = commands.add_parser("check", help="find and check all files of a project")
    check.add_argument("root", type=Path)
    check.add_argument("--base", help="only files changed since this git revision, plus all HTML pages")
    run = commands.add_parser("run", help="run the jobs of a JSON file")
    run.add_argument("jobs", type=Path)
    run.add_argument("--root", type=Path, required=True, help="no check leaves this folder")
    for command in (check, run):
        command.add_argument("--json", action="store_true", help="output for programs and AI agents")
        command.add_argument("--workers", type=int, default=DEFAULT_WORKERS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    # Python prints warnings about odd but valid code, which would mix with the report.
    warnings.simplefilter("ignore", SyntaxWarning)
    started = time.monotonic()
    try:
        guard = Guard(args.root)
        jobs = jobs_for(guard.root, args.base) if args.command == "check" else read_jobs(args.jobs)
        results = run_jobs(jobs, guard, args.workers)
    except (OSError, ValueError, TypeError) as exc:
        print(f"pruefschwarm: {exc}", file=sys.stderr)
        return EXIT_INCOMPLETE
    if args.json:
        print(json.dumps([asdict(result) for result in results], indent=2, ensure_ascii=False))
    else:
        print(as_text(results, time.monotonic() - started))
    if not results and not (args.command == "check" and args.base):
        print("pruefschwarm: no files to check", file=sys.stderr)
        return EXIT_INCOMPLETE
    return exit_code(results)
