"""Syntax of Python, JSON and JavaScript files. The checked code is never executed."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess

from ..core import FAIL, Job, Outcome, verdict
from ..guard import Guard

JS_KINDS = {".js": ("commonjs", "module"), ".mjs": ("module",), ".cjs": ("commonjs",)}
SUFFIXES = {".py", ".json", *JS_KINDS}


def javascript_error(source: bytes, kinds: tuple[str, ...], timeout: float) -> tuple[int, str] | None:
    """Return (line, message), or None if Node accepts the source as one of the kinds."""
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("node not found, JavaScript not checked")
    # NODE_OPTIONS could load foreign code through --require.
    env = {k: v for k, v in os.environ.items() if not k.startswith("NODE_")}
    errors = {}
    for kind in kinds:
        # Through stdin, because `node --check file.js` accepts some broken modules.
        done = subprocess.run([node, "--check", f"--input-type={kind}", "-"], input=source,
                              env=env, capture_output=True, timeout=timeout)
        if done.returncode == 0:
            return None
        errors[kind] = done.stderr.decode("utf-8", errors="replace")
    is_module = re.search(rb"^\s*(?:import|export)\b", source, re.MULTILINE)
    text = errors["module"] if is_module and "module" in errors else errors[kinds[0]]
    message = re.search(r"^SyntaxError: .*$", text, re.MULTILINE)
    if message is None:
        raise RuntimeError("node failed without reporting a syntax error")
    line = re.search(r"^\[stdin\]:(\d+)$", text, re.MULTILINE)
    return (int(line[1]) if line else 1), message[0]


def check_syntax(job: Job, guard: Guard) -> Outcome:
    path = guard.path(job.target)
    if not path.is_file():
        return Outcome(FAIL, ("file does not exist",))
    source = path.read_bytes()
    suffix = path.suffix.lower()
    if suffix == ".py":
        try:
            compile(source, str(path), "exec", dont_inherit=True)
        except SyntaxError as exc:
            return verdict([f"line {exc.lineno}: {exc.msg}"], language="python")
        return verdict([], language="python")
    if suffix == ".json":
        try:
            json.loads(source)
        except json.JSONDecodeError as exc:
            return verdict([f"line {exc.lineno}: {exc.msg}"], language="json")
        except UnicodeDecodeError as exc:
            return verdict([f"not valid text: {exc.reason}"], language="json")
        return verdict([], language="json")
    if suffix in JS_KINDS:
        kinds = JS_KINDS[suffix]
        error = javascript_error(source, kinds, job.timeout / len(kinds))
        return verdict([f"line {error[0]}: {error[1]}"] if error else [], language="javascript")
    raise ValueError(f"unsupported file type: {suffix or path.name}")
