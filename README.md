# pruefschwarm

Small, deterministic checks for AI-written code. They run in parallel and use no LLM.

*Prüfschwarm* is German for "swarm of checkers". [Deutsche Kurzfassung](#deutsche-kurzfassung)

AI agents deliver code quickly and like to report that everything works. This tool takes a first look
before a human does: broken syntax, dead links, unclosed tags, repeated errors in a log. The same input
gives the same answer, and it costs no tokens.

## Try it

You need Python 3.11 or newer, and Node.js to check JavaScript. There are no other dependencies.
From a copy of this repository:

```console
$ python3 -m pruefschwarm check examples/broken_shop
FAIL    syntax      cart.js
        - line 2: SyntaxError: Unexpected token ';'
FAIL    html        index.html
        - line 8: id="cart" already used in line 7
        - line 7: <div> is never closed
        - line 5: dead link: contact.html
        - line 5: no element with id: #offers
FAIL    syntax      orders.py
        - line 2: '[' was never closed
FAIL    syntax      settings.json
        - line 3: Illegal trailing comma before end of object
FAIL    log_summary shop.log
        - 2x <time> ERROR payment <n> failed for <mail>, token=<secret>
        - 1x <time> ERROR upstream answered with status 502
6 checks in 0.3s: 5 FAIL, 1 PASS
```

The wording of syntax errors depends on your Python and Node version.

## Use it

```bash
python3 -m pruefschwarm check path/to/project              # everything
python3 -m pruefschwarm check path/to/project --base main  # changes since main, plus all HTML pages
python3 -m pruefschwarm check path/to/project --json       # for scripts and AI agents
python3 -m pruefschwarm run examples/jobs.json --root examples/broken_shop
```

| Exit code | Meaning |
|---|---|
| 0 | nothing found |
| 1 | problems found |
| 2 | something could not be checked |

Code 2 is separate on purpose. If Node.js is missing or a check crashes, that must not look like a pass.

## Checks

| Name | What it does | Runs with |
|---|---|---|
| `syntax` | Python, JSON and JavaScript | `check`, `run` |
| `html` | tag structure, duplicate ids, dead local links, inline scripts | `check`, `run` |
| `log_summary` | groups similar errors, masks common secret patterns | `check`, `run` |
| `file_hash` | compares a SHA-256 checksum | `run` |
| `database` | SQLite integrity or your own SELECT queries | `run` |
| `http` | status code of a local URL | `run` |
| `port` | does a local port answer? | `run` |
| `pytest` | runs selected tests | `run` |

## How it works

A check is one function that takes a job and returns an outcome. A thread pool runs the jobs. Each job has a
time limit, and a crash or a hang becomes a result of its own. To add a check, write the function and register
it in `pruefschwarm/checks/__init__.py`.

- **Files:** no check reads a target outside the given folder, also not through symbolic links.
- **Network:** only localhost and private IP addresses. Redirects are not followed.
- **SQLite:** the file is opened read-only, and SQLite itself refuses every statement that is not a read.
- **Your code:** only `pytest` executes it. Use that check only for projects you trust.

## Limits

- It does not find logic errors. It complements tests, linters and review and replaces none of them.
- HTML templates (Jinja and similar) are skipped and reported as `SKIPPED`.
- Links without a file extension, such as `/login`, are treated as server routes and not checked.
- Secret masking works with patterns. Read a summary before you share it.
- For broad linting across many languages, use something like [MegaLinter](https://megalinter.io).

## Tests

```bash
pip install -e ".[test]"
pytest
```

## How it was made

I needed this for my own software, which I build with the help of AI agents. The idea, the requirements and the
acceptance are mine. The code was written with AI assistance (Claude).

An earlier private version had real bugs, for example a folder check that also accepted
`/data/shop-private` when only `/data/shop` was allowed. Each of them now has a test.

## Deutsche Kurzfassung

Prüfschwarm schaut sich an, was KI-Agenten abliefern, bevor ein Mensch es tut: kaputte Syntax, tote Links,
offene HTML-Tags, gehäufte Fehler im Log. Die Prüfungen laufen gleichzeitig, brauchen keine KI und kosten
keine Tokens. Was nicht geprüft werden konnte, gilt nie als bestanden.

Ausprobieren: `python3 -m pruefschwarm check examples/broken_shop`

Entstanden ist das Werkzeug für meine eigene Software. Idee, Anforderungen und Abnahme sind von mir, der Code
entstand mit KI-Hilfe (Claude).

## License

[MIT](LICENSE). Copyright 2026 Daniel Hartmann, [HMS – Hartmann Management Software](https://hms-hartmann.de)
