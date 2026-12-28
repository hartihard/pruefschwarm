"""Runs jobs in parallel and turns every ending, also a crash or a hang, into a result."""

from __future__ import annotations

import subprocess
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from .guard import Guard

PASS, FAIL, ERROR, TIMEOUT, SKIPPED = "PASS", "FAIL", "ERROR", "TIMEOUT", "SKIPPED"
DEFAULT_WORKERS = 8
# Lets a check stop its own child process before the outer limit applies.
GRACE_SECONDS = 0.5


@dataclass(frozen=True)
class Job:
    check: str
    target: str
    params: dict[str, Any] = field(default_factory=dict)
    timeout: float = 30.0


@dataclass(frozen=True)
class Outcome:
    """What a check reports: FAIL means a problem, ERROR means it could not look."""

    status: str
    findings: tuple[str, ...] = ()
    details: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class Result:
    check: str
    target: str
    status: str
    findings: tuple[str, ...]
    details: dict[str, Any]
    duration_ms: int


Check = Callable[[Job, Guard], Outcome]


def verdict(findings: Iterable[str], **details: Any) -> Outcome:
    """PASS without findings, otherwise FAIL."""
    found = tuple(findings)
    return Outcome(FAIL if found else PASS, found, details)


def _run_check(check: Check, job: Job, guard: Guard) -> Outcome:
    try:
        return check(job, guard)
    except subprocess.TimeoutExpired:
        return Outcome(TIMEOUT, (f"no result after {job.timeout:g}s",))
    except Exception as exc:  # A broken check must never look like a pass.
        return Outcome(ERROR, (f"{type(exc).__name__}: {exc}",))


def run_job(job: Job, guard: Guard, checks: dict[str, Check]) -> Result:
    started = time.monotonic()
    check = checks.get(job.check)
    if check is None:
        outcome = Outcome(ERROR, (f"unknown check: {job.check}",))
    else:
        outcomes: list[Outcome] = []
        # Python cannot kill a thread. A daemon thread at least never blocks us or the exit.
        thread = threading.Thread(
            target=lambda: outcomes.append(_run_check(check, job, guard)), daemon=True)
        thread.start()
        thread.join(job.timeout + GRACE_SECONDS)
        outcome = outcomes[0] if outcomes else Outcome(
            TIMEOUT, (f"no result after {job.timeout:g}s",))
    duration = round((time.monotonic() - started) * 1000)
    return Result(job.check, job.target, outcome.status, outcome.findings, outcome.details, duration)


def run_jobs(jobs: Iterable[Job], guard: Guard, workers: int = DEFAULT_WORKERS,
             checks: dict[str, Check] | None = None) -> list[Result]:
    """Run all jobs and return the results in the order of the jobs."""
    if checks is None:
        from .checks import CHECKS as checks
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda job: run_job(job, guard, checks), jobs))
