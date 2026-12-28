import pytest

from pruefschwarm import Job, run_jobs
from pruefschwarm.guard import Guard


@pytest.fixture
def check(tmp_path):
    """Run one check against a file or target inside tmp_path."""
    def run(name, target, content=None, timeout=20.0, **params):
        if content is not None:
            file = tmp_path / target
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(content, encoding="utf-8")
        return run_jobs([Job(name, str(target), params, timeout)], Guard(tmp_path))[0]
    return run
