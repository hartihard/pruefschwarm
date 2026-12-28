"""All checks by name. A check is one function: (Job, Guard) -> Outcome."""

from ..core import Check
from .database import check_database
from .file_hash import check_file_hash
from .html import check_html
from .log_summary import check_log
from .network import check_http, check_port
from .pytest_run import check_pytest
from .syntax import check_syntax

CHECKS: dict[str, Check] = {
    "syntax": check_syntax,
    "html": check_html,
    "log_summary": check_log,
    "file_hash": check_file_hash,
    "database": check_database,
    "http": check_http,
    "port": check_port,
    "pytest": check_pytest,
}
