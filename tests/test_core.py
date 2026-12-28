import threading
import time

from pruefschwarm.core import Job, Outcome, run_jobs
from pruefschwarm.guard import Guard


def run(tmp_path, check, count=1, **options):
    jobs = [Job("demo", str(number), timeout=options.pop("timeout", 5)) for number in range(count)]
    return run_jobs(jobs, Guard(tmp_path), checks={"demo": check}, **options)


def test_hanging_check_ends_at_the_limit(tmp_path):
    started = time.monotonic()
    result = run(tmp_path, lambda job, guard: time.sleep(10), timeout=0.1)[0]
    assert result.status == "TIMEOUT"
    assert time.monotonic() - started < 3


def test_crash_is_an_error_and_not_a_pass(tmp_path):
    def crash(job, guard):
        raise KeyError("x")
    result = run(tmp_path, crash)[0]
    assert (result.status, result.findings) == ("ERROR", ("KeyError: 'x'",))


def test_unknown_check_is_an_error(tmp_path):
    assert run_jobs([Job("nope", "x")], Guard(tmp_path))[0].status == "ERROR"


def test_jobs_run_at_the_same_time_and_keep_their_order(tmp_path):
    # Passes only if all four jobs are active together.
    barrier = threading.Barrier(4, timeout=5)

    def meet(job, guard):
        barrier.wait()
        return Outcome("PASS")
    results = run(tmp_path, meet, count=4, workers=4)
    assert [(r.target, r.status) for r in results] == [(str(n), "PASS") for n in range(4)]
