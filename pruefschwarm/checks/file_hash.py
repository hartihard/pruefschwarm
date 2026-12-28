"""Compares a file with a known SHA-256 checksum."""

from __future__ import annotations

import hashlib

from ..core import FAIL, Job, Outcome, verdict
from ..guard import Guard


def check_file_hash(job: Job, guard: Guard) -> Outcome:
    expected = job.params.get("sha256")
    if not isinstance(expected, str):
        raise ValueError("params.sha256 is required")
    path = guard.path(job.target)
    if not path.is_file():
        return Outcome(FAIL, ("file does not exist",))
    with path.open("rb") as file:
        actual = hashlib.file_digest(file, "sha256").hexdigest()
    return verdict([] if actual == expected.lower() else ["checksum differs"], sha256=actual)
