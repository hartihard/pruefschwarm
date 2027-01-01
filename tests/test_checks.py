import hashlib
import http.server
import sqlite3
import threading

import pytest

from pruefschwarm.checks import syntax

# --- syntax ---


@pytest.mark.parametrize("name,content", [
    ("a.py", "x = 1\n"), ("a.json", "{}"), ("a.js", "const a = 1;"), ("m.js", "export const a = 1;"),
    ("m.mjs", "export const a = 1;"), ("c.cjs", "module.exports = 1;"),
])
def test_valid_files_pass(check, name, content):
    assert check("syntax", name, content).status == "PASS"


@pytest.mark.parametrize("name,content", [
    ("a.py", "x = 1\ndef (\n"), ("a.json", '{\n"a": }'), ("a.js", "const a = 1;\nconst b = ;\n"),
    ("m.js", "import a from 'x';\nconst b = ;\n"),
])
def test_broken_files_fail_with_the_line(check, name, content):
    result = check("syntax", name, content)
    assert result.status == "FAIL" and result.findings[0].startswith("line 2:")


def test_checked_code_is_never_executed(check, tmp_path, monkeypatch):
    trace = tmp_path / "trace"
    script = f"require('fs').writeFileSync({str(trace)!r}, 'x');"
    (tmp_path / "preload.cjs").write_text(script)
    monkeypatch.setenv("NODE_OPTIONS", f"--require {tmp_path / 'preload.cjs'}")
    assert check("syntax", "a.js", script).status == "PASS"
    assert check("syntax", "a.py", f"open({str(trace)!r}, 'w')").status == "PASS"
    assert not trace.exists()


def test_missing_node_is_not_a_pass(check, monkeypatch):
    monkeypatch.setattr(syntax.shutil, "which", lambda name: None)
    assert check("syntax", "a.js", "const a = 1;").status == "ERROR"


# --- html ---


def test_good_page_passes(check, tmp_path):
    (tmp_path / "b c.html").write_text("")
    page = ('<div id="a"><p>text<br><a href="b%20c.html?x=1#y">b</a><a href="#a">a</a><a href="/login">l</a>'
            '<a href="https://example.com">e</a><img src="data:image/png;base64,xx"></div><script>let a = 1;</script>')
    assert check("html", "index.html", page).findings == ()


@pytest.mark.parametrize("page,finding", [
    ("<div>\n<section>\n</div>", "line 2: <section> is never closed"),
    ("<div>", "line 1: <div> is never closed"),
    ("</div>", "line 1: </div> without a start tag"),
    ('<i id="a"></i><i id="a"></i>', 'line 1: id="a" already used in line 1'),
    ('<a href="gone.html">x</a>', "line 1: dead link: gone.html"),
    ('<img src="/gone.png">', "line 1: dead link: /gone.png"),
    ('<a href="../../x.html">x</a>', "line 1: link leaves the project: ../../x.html"),
    ('<a href="#gone">x</a>', "line 1: no element with id: #gone"),
    ("<script>\nlet a = ;\n</script>", "line 2: SyntaxError: Unexpected token ';'"),
])
def test_page_problems_are_found(check, page, finding):
    assert check("html", "index.html", page).findings == (finding,)


def test_public_folder_counts_as_top_level(check, tmp_path):
    (tmp_path / "public").mkdir()
    (tmp_path / "public" / "icon.svg").write_text("")
    assert check("html", "index.html", '<img src="/icon.svg">').status == "PASS"


def test_template_is_skipped_and_not_passed(check):
    assert check("html", "index.html", "{% if a %}<div>{% endif %}").status == "SKIPPED"


# --- log_summary ---


def test_similar_errors_are_counted_once(check):
    log = "".join(f"2026-01-01 10:00:0{n} ERROR order {n} lost\n" for n in range(3)) + "WARNING slow\nINFO ok\n"
    result = check("log_summary", "a.log", log)
    assert result.findings == ("3x <time> ERROR order <n> lost",)
    assert (result.details["errors"], result.details["warnings"]) == (3, 1)


def test_different_http_status_stays_different(check):
    assert len(check("log_summary", "a.log", "ERROR HTTP 404\nERROR HTTP 500\n").findings) == 2


def test_info_line_with_the_word_error_does_not_count(check):
    assert check("log_summary", "a.log", "INFO last status: ERROR fixed\n").status == "PASS"


def test_traceback_is_one_error(check):
    log = 'Traceback (most recent call last):\n  File "a.py", line 1\nValueError: bad 7\nINFO on\n'
    assert check("log_summary", "a.log", log).findings == ("1x ValueError: bad <n>",)


def test_cut_off_traceback_is_not_lost(check):
    assert check("log_summary", "a.log", "Traceback (most recent call last):\n  File").status == "FAIL"


def test_secrets_are_masked(check):
    log = ('ERROR a@example.org password=HiddenA token: abcxyz\nERROR Authorization: Bearer eyJhb.J9\n'
           'ERROR db postgres://shop:HiddenB@db/shop\nERROR Cookie: a=HiddenC; b=HiddenD\n'
           'ERROR Authorization: Digest user="x", response="HiddenE"\n'
           'ERROR key sk-ABCDEFGHIJKLMNOPQRST1\nERROR {"api_key": "shorty"}\n')
    text = str(check("log_summary", "a.log", log).findings)
    for secret in ("a@example.org", "HiddenA", "HiddenB", "HiddenC", "HiddenD", "HiddenE", "abcxyz", "eyJhb", "ABCDEFG", "shorty"):
        assert secret not in text


# --- file_hash, database, pytest ---


def test_file_hash(check):
    good = hashlib.sha256(b"x").hexdigest()
    assert check("file_hash", "a.txt", "x", sha256=good).status == "PASS"
    assert check("file_hash", "a.txt", "y", sha256=good).status == "FAIL"
    assert check("file_hash", "a.txt", "x").status == "ERROR"


@pytest.fixture
def database(tmp_path):
    connection = sqlite3.connect(tmp_path / "a.db")
    connection.executescript("CREATE TABLE t (a); INSERT INTO t VALUES (1);")
    connection.close()
    return tmp_path / "a.db"


def test_database_queries(check, database):
    assert check("database", database).status == "PASS"
    query = {"sql": "SELECT count(*) FROM t", "expected": 1}
    assert check("database", database, queries=[query]).status == "PASS"
    assert check("database", database, queries=[{**query, "expected": 2}]).status == "FAIL"
    assert check("database", database, queries=[{"sql": "PRAGMA table_info(t)"}]).status == "PASS"


@pytest.mark.parametrize("sql", [
    "DELETE FROM t", "WITH x AS (SELECT 1) DELETE FROM t", "ATTACH 'other.db' AS o", "PRAGMA journal_mode=WAL",
])
def test_database_refuses_everything_but_reading(check, database, sql):
    before = database.read_bytes()
    result = check("database", database, queries=[{"sql": sql}])
    assert result.status == "ERROR" and "not authorized" in result.findings[0]
    assert database.read_bytes() == before


def test_pytest_runs_only_the_named_test(check):
    tests = "def test_good(): pass\ndef test_bad(): assert 0\n"
    assert check("pytest", "test_x.py::test_good", None).status == "ERROR"
    check("syntax", "test_x.py", tests)
    assert check("pytest", "test_x.py::test_good").status == "PASS"
    assert check("pytest", "test_x.py::test_bad").status == "FAIL"
    assert check("pytest", "test_x.py").status == "FAIL"


def test_file_without_tests_is_not_a_pass(check):
    assert check("pytest", "test_x.py", "").status == "ERROR"


# --- network ---


@pytest.fixture
def server():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response({"/ok": 200, "/moved": 302}.get(self.path, 404))
            self.send_header("Location", "http://example.com/")
            self.end_headers()

        def log_message(self, *args):
            pass
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler) as running:
        threading.Thread(target=running.serve_forever, daemon=True).start()
        yield f"127.0.0.1:{running.server_port}"
        running.shutdown()


def test_http_and_port(check, server):
    assert check("port", server).status == "PASS"
    assert check("http", f"http://{server}/ok").status == "PASS"
    assert check("http", f"http://{server}/gone").status == "FAIL"
    assert check("http", f"http://{server}/gone", status=404).status == "PASS"


def test_redirect_is_reported_and_not_followed(check, server):
    assert check("http", f"http://{server}/moved").details["status"] == 302


def test_foreign_hosts_are_blocked(check):
    assert check("http", "http://example.com/").status == "ERROR"
    assert check("port", "example.com:80").status == "ERROR"


@pytest.mark.parametrize("name,target", [
    ("syntax", "a.py"), ("html", "a.html"), ("log_summary", "a.log"), ("database", "a.db"),
])
def test_missing_file_fails(check, name, target):
    assert check(name, target).status == "FAIL"


@pytest.mark.parametrize("name", ["syntax", "html", "log_summary", "file_hash", "database", "pytest"])
def test_every_file_check_uses_the_guard(check, name):
    result = check(name, "/etc/hostname", sha256="0")
    assert result.status == "ERROR" and "Blocked" in result.findings[0]


def test_pytest_that_cannot_start_is_an_error_and_not_a_failed_test(check):
    check("syntax", "test_x.py", "def test_good(): pass\n")
    check("syntax", "pytest.py", "import missing_package\n")  # shadows the real pytest and crashes on start
    result = check("pytest", "test_x.py")
    assert result.status == "ERROR"
    assert "pytest could not start" in result.findings[0] and "missing_package" in result.findings[0]
