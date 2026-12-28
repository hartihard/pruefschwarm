"""Local services: does the port answer, does the URL return the expected status?"""

from __future__ import annotations

import socket
import urllib.error
import urllib.request

from ..core import Job, Outcome, verdict
from ..guard import Guard, check_local_host, check_local_url


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could lead to a host that the guard never saw."""

    def redirect_request(self, *args, **kwargs):
        return None


# The empty proxy list keeps local requests away from a proxy set in the environment.
_OPENER = urllib.request.build_opener(_NoRedirect, urllib.request.ProxyHandler({}))


def check_http(job: Job, guard: Guard) -> Outcome:
    url = check_local_url(job.target)
    expected = job.params.get("status", 200)
    try:
        with _OPENER.open(url, timeout=job.timeout) as response:
            status = response.status
    except urllib.error.HTTPError as exc:
        with exc:
            status = exc.code
    except OSError as exc:
        return verdict([f"no answer: {exc}"])
    return verdict([] if status == expected else [f"expected status {expected}, got {status}"], status=status)


def check_port(job: Job, guard: Guard) -> Outcome:
    host, _, port = job.target.rpartition(":")
    check_local_host(host.strip("[]"))
    try:
        with socket.create_connection((host.strip("[]"), int(port)), timeout=job.timeout):
            return verdict([])
    except OSError as exc:
        return verdict([f"no answer: {exc}"])
