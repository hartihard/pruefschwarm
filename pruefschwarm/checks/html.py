"""Static HTML pages: tag structure, duplicate ids, dead local links, inline scripts."""

from __future__ import annotations

from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

from ..core import FAIL, SKIPPED, Job, Outcome, verdict
from ..guard import Blocked, Guard
from .syntax import javascript_error

# Only tags whose end tag is required. <p> or <li> may stay open in valid HTML.
STRICT_TAGS = {
    "a", "article", "aside", "button", "div", "footer", "form", "h1", "h2", "h3", "h4", "h5", "h6",
    "header", "label", "main", "nav", "ol", "section", "select", "span", "table", "textarea", "ul",
}
SCRIPT_KINDS = {"": "commonjs", "text/javascript": "commonjs", "application/javascript": "commonjs",
                "module": "module"}
LINK_ATTRIBUTES = ("href", "src", "action")


class Page(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.findings: list[str] = []
        self.links: list[tuple[int, str]] = []
        self.scripts: list[tuple[int, str, str]] = []
        self.ids: dict[str, int] = {}
        self._open: list[tuple[str, int]] = []
        self._script_kind: str | None = None

    @property
    def line(self) -> int:
        return self.getpos()[0]

    def _read_attributes(self, attributes: dict[str, str | None]) -> None:
        element_id = attributes.get("id")
        if element_id in self.ids:
            self.findings.append(f'line {self.line}: id="{element_id}" already used in line {self.ids[element_id]}')
        elif element_id:
            self.ids[element_id] = self.line
        self.links += [(self.line, value) for name in LINK_ATTRIBUTES if (value := attributes.get(name))]

    def handle_startendtag(self, tag, attrs) -> None:
        self._read_attributes(dict(attrs))

    def handle_starttag(self, tag, attrs) -> None:
        attributes = dict(attrs)
        self._read_attributes(attributes)
        if tag in STRICT_TAGS:
            self._open.append((tag, self.line))
        if tag == "script" and "src" not in attributes:
            self._script_kind = SCRIPT_KINDS.get((attributes.get("type") or "").lower())

    def handle_data(self, data) -> None:
        if self._script_kind and data.strip():
            self.scripts.append((self.line, self._script_kind, data))

    def handle_endtag(self, tag) -> None:
        if tag == "script":
            self._script_kind = None
        if tag not in STRICT_TAGS:
            return
        if all(name != tag for name, _ in self._open):
            self.findings.append(f"line {self.line}: </{tag}> without a start tag")
            return
        while (last := self._open.pop())[0] != tag:
            self._report_open(*last)

    def finish(self) -> None:
        self.close()
        for tag, line in self._open:
            self._report_open(tag, line)

    def _report_open(self, tag: str, line: int) -> None:
        self.findings.append(f"line {line}: <{tag}> is never closed")


def _link_problem(link: str, page: Path, ids: dict[str, int], guard: Guard) -> str | None:
    try:
        parts = urlsplit(link.strip())
    except ValueError:
        return f"invalid link: {link}"
    if parts.scheme or parts.netloc:
        return None  # Other websites are out of scope.
    target = unquote(parts.path)
    if not target:
        anchor = unquote(parts.fragment)
        return None if not anchor or anchor == "top" or anchor in ids else f"no element with id: #{anchor}"
    if target.startswith("/"):
        if not Path(target).suffix:
            return None  # Probably a server route such as /login, which files cannot answer.
        # Tools such as Vite serve the folder "public" as the top level of the site.
        places = [guard.root / target.lstrip("/"), guard.root / "public" / target.lstrip("/")]
    else:
        places = [page.parent / target]
    try:
        return None if any(guard.path(place).exists() for place in places) else f"dead link: {link}"
    except Blocked:
        return f"link leaves the project: {link}"


def check_html(job: Job, guard: Guard) -> Outcome:
    path = guard.path(job.target)
    if not path.is_file():
        return Outcome(FAIL, ("file does not exist",))
    source = path.read_text(encoding="utf-8", errors="replace")
    if "{%" in source or "{{" in source:
        return Outcome(SKIPPED, ("template, not plain HTML",))
    page = Page()
    page.feed(source)
    page.finish()
    findings = list(page.findings)
    for line, link in page.links:
        problem = _link_problem(link, path, page.ids, guard)
        if problem:
            findings.append(f"line {line}: {problem}")
    for line, kind, code in page.scripts:
        error = javascript_error(code.encode(), (kind,), job.timeout / len(page.scripts))
        if error:
            findings.append(f"line {line + error[0] - 1}: {error[1]}")
    return verdict(findings, links=len(page.links), scripts=len(page.scripts))
