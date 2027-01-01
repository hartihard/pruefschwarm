"""Runs selected pytest tests. The only check that executes code of the project."""

from __future__ import annotations

import os
import subprocess
import sys

from ..core import Job, Outcome, verdict
from ..guard import Guard

NO_TESTS_COLLECTED = 5
TESTS_FAILED = 1
MAX_OUTPUT_CHARS = 4000


def check_pytest(job: Job, guard: Guard) -> Outcome:
    file, separator, name = job.target.partition("::")
    path = guard.path(file)
    done = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", f"{path}{separator}{name}"],
        cwd=guard.root, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True, text=True, errors="replace", timeout=job.timeout,
    )
    output = (done.stdout + done.stderr)[-MAX_OUTPUT_CHARS:]
    if done.returncode == NO_TESTS_COLLECTED:
        raise RuntimeError("no tests found")
    if done.returncode == TESTS_FAILED and not done.stdout.strip():
        # Python itself also ends with code 1, for example when pytest or one of its packages is missing.
        raise RuntimeError(f"pytest could not start: {done.stderr.strip()[-300:]}")
    if done.returncode not in (0, TESTS_FAILED):
        raise RuntimeError(f"pytest stopped with exit code {done.returncode}: {output.strip()[-300:]}")
    return verdict(["tests failed"] if done.returncode else [], output=output)
