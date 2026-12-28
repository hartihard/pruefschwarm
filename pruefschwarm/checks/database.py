"""SQLite: integrity check, or own SELECT queries with an expected first value."""

from __future__ import annotations

import sqlite3
import time

from ..core import FAIL, Job, Outcome, verdict
from ..guard import Guard

ALLOWED_ACTIONS = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION,
                   sqlite3.SQLITE_RECURSIVE}
ALLOWED_PRAGMAS = {"quick_check", "integrity_check", "foreign_key_check", "table_info", "index_list"}
STEPS_BETWEEN_TIME_CHECKS = 10_000


def _authorize(action: int, name: str | None, *_: object) -> int:
    """SQLite asks this for every action of a statement, so tricks in the SQL text do not help."""
    allowed = action in ALLOWED_ACTIONS or (
        action == sqlite3.SQLITE_PRAGMA and (name or "").lower() in ALLOWED_PRAGMAS)
    return sqlite3.SQLITE_OK if allowed else sqlite3.SQLITE_DENY


def check_database(job: Job, guard: Guard) -> Outcome:
    path = guard.path(job.target)
    if not path.is_file():
        return Outcome(FAIL, ("file does not exist",))
    queries = job.params.get("queries") or [{"sql": "PRAGMA quick_check", "expected": "ok"}]
    deadline = time.monotonic() + job.timeout
    connection = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)
    try:
        connection.set_authorizer(_authorize)
        connection.set_progress_handler(lambda: time.monotonic() > deadline, STEPS_BETWEEN_TIME_CHECKS)
        findings = []
        for query in queries:
            row = connection.execute(query["sql"]).fetchone()
            value = row[0] if row else None
            if "expected" in query and value != query["expected"]:
                findings.append(f"{query['sql']}: expected {query['expected']!r}, got {value!r}")
        return verdict(findings, queries=len(queries))
    finally:
        connection.close()
