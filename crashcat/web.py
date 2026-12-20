"""A local web page over the same state as the command line.

Report text comes from strangers' phones, so all of it is escaped. The server
listens on this computer only, and refuses requests that another web page open
in the same browser could make.
"""

import os
import tempfile
from html import escape
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

from .store import Issue, Store

_HOST = "127.0.0.1"
_PAGE_SIZE = 100
_MAX_UPLOAD = 200 * 1024 * 1024
_STATUSES = ("new", "ongoing", "back", "quiet")
_ASSETS = Path(__file__).with_name("static")
_TYPES = {"style.css": "text/css", "app.js": "text/javascript"}


class _Server(HTTPServer):
    # On Windows this option would let us share a port that another program is
    # already answering on, and the page would silently never appear.
    allow_reuse_address = os.name != "nt"


def serve(store: Store, port: int) -> None:
    try:
        server = make_server(store, port)
    except OSError as error:
        raise OSError(f"cannot use port {port} ({error.strerror}); "
                      "choose another with --port") from error
    print(f"Open http://{_HOST}:{server.server_port}  (Ctrl+C to stop)",
          flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def make_server(store: Store, port: int) -> HTTPServer:
    # One request at a time, so the store is never used by two at once.
    server = _Server((_HOST, port), _Handler)
    server.store = store
    server.summaries = []  # (file name, Summary) for files added here
    return server


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        url = urlsplit(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        name = url.path.removeprefix("/")
        if not self._is_local():
            self._send(403, "Forbidden")
        elif name in _TYPES:
            self._send(200, (_ASSETS / name).read_text("utf-8"), _TYPES[name])
        elif url.path == "/":
            self._send(200, _home(self.server.store, self.server.summaries))
        elif url.path == "/issue":
            page = _issue_page(self.server.store, query.get("id", ""),
                               query.get("page", "1"))
            if page:
                self._send(200, page)
            else:
                self._send(404, _layout("Not found", "<p>No such issue.</p>"))
        else:
            self._send(404, _layout("Not found", "<p>No such page.</p>"))

    def do_POST(self) -> None:
        url = urlsplit(self.path)
        # Browsers do not let another site set this header without asking.
        if not self._is_local() or self.headers.get("X-Crashcat") != "1":
            self._send(403, "Forbidden")
        elif url.path == "/reset":
            self.server.store.reset()
            self.server.summaries.clear()
            self._send(200, "ok")
        elif url.path == "/add":
            self._add(parse_qs(url.query).get("name", ["upload"])[0])
        else:
            self._send(404, "No such action")

    def _add(self, name: str) -> None:
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > _MAX_UPLOAD:
            self._send(413, "The file is too large")
            return
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "upload.txt"
            path.write_bytes(self.rfile.read(int(length)))
            summary = self.server.store.add_file(str(path), name)
        self.server.summaries.append((name, summary))
        self._send(200, "ok")

    def _is_local(self) -> bool:
        host = self.headers.get("Host", "").rsplit(":", 1)[0]
        return host in (_HOST, "localhost")

    def _send(self, code: int, body: str, kind: str = "text/html") -> None:
        data = body.encode("utf-8", errors="replace")
        self.send_response(code)
        self.send_header("Content-Type", f"{kind}; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Content-Security-Policy", "default-src 'self'")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args) -> None:
        pass  # keep the terminal quiet


def _layout(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · crashcat</title>
<link rel="stylesheet" href="/style.css"><script src="/app.js" defer></script>
</head><body>
<header><a class="brand" href="/">crashcat</a>
<div class="actions">
<label class="button primary">Add weekly files
<input id="files" type="file" accept=".txt" multiple hidden></label>
<button id="reset" class="button">Reset</button>
</div></header>
<p id="notice" role="status" hidden></p>
<main>{body}</main>
</body></html>"""


def _home(store: Store, summaries: list) -> str:
    issues = store.issues()
    if not issues:
        return _layout("Issues", """<div class="empty"><h1>No reports yet</h1>
<p>Add weekly report files to see the issues. Choose several at once and they
are read in name order.</p></div>""")
    counts = {s: sum(i.status == s for i in issues) for s in _STATUSES}
    filters = "".join(
        f'<button class="chip" data-filter="{s}">{s} <b>{counts[s]}</b></button>'
        for s in _STATUSES)
    body = f"""{_summaries(summaries)}
<div class="bar"><h1>{len(issues)} issues
<small>after {store.file_count()} file(s), most harmful now first</small></h1>
<div class="chips"><button class="chip on" data-filter="">all</button>
{filters}</div></div>
<table class="issues"><thead><tr><th>#</th><th>Issue</th><th>Status</th>
<th class="n">Users now</th><th class="n">Users</th><th class="n">Reports</th>
<th>Releases</th><th>First / last report (UTC)</th></tr></thead><tbody>
{"".join(_row(rank, issue) for rank, issue in enumerate(issues, 1))}
</tbody></table>"""
    return _layout("Issues", body)


def _summaries(summaries: list) -> str:
    if not summaries:
        return ""
    rows = "".join(
        f"<tr><td>{escape(name)}</td><td class='n'>{s.added:,}</td>"
        f"<td class='n'>{s.duplicates:,}</td><td class='n'>{s.invalid:,}</td>"
        "</tr>" for name, s in summaries)
    return f"""<table class="summary"><thead><tr><th>File processed</th>
<th class="n">Added</th><th class="n">Duplicates</th><th class="n">Invalid</th>
</tr></thead><tbody>{rows}</tbody></table>"""


def _row(rank: int, issue: Issue) -> str:
    link = "/issue?" + urlencode({"id": issue.id})
    return f"""<tr data-status="{issue.status}"><td class="rank">{rank}</td>
<td class="title"><a href="{escape(link)}">{escape(issue.title)}</a>
<code>{issue.id}</code></td>
<td>{_badge(issue.status)}</td>
<td class="n big">{issue.current_users:,}</td>
<td class="n">{issue.users:,}</td><td class="n">{issue.reports:,}</td>
<td>{escape(", ".join(issue.releases))}</td>
<td class="when">{issue.first_seen:%d %b %H:%M}<br>
{issue.last_seen:%d %b %H:%M}</td></tr>"""


def _badge(status: str) -> str:
    return f'<span class="badge {status}">{status}</span>'


def _issue_page(store: Store, issue_id: str, page: str) -> str | None:
    issue = next((i for i in store.issues() if i.id == issue_id), None)
    if issue is None:
        return None
    reports = store.reports(issue.id)[::-1]  # newest first
    pages = max(1, -(-len(reports) // _PAGE_SIZE))
    number = int(page) if page.isdecimal() and len(page) < 9 else 1
    number = min(max(number, 1), pages)
    shown = reports[(number - 1) * _PAGE_SIZE:number * _PAGE_SIZE]

    def link(to: int, text: str) -> str:
        if not 1 <= to <= pages:
            return f"<span class='button off'>{text}</span>"
        target = "/issue?" + urlencode({"id": issue.id, "page": to})
        return f"<a class='button' href='{escape(target)}#reports'>{text}</a>"

    rows = "".join(
        f"""<tr><td><details><summary><code>{escape(r.id)}</code></summary>
<pre>{escape(r.trace)}</pre></details></td>
<td>{r.time:%d %b %Y %H:%M}</td><td>{escape(r.release)}</td>
<td>{escape(r.user or "-")}</td><td>{escape(r.device)}</td>
<td>{"crashed" if r.crashed else "caught"}</td></tr>""" for r in shown)
    stats = "".join(
        f"<div class='stat'><b>{value}</b><span>{label}</span></div>"
        for label, value in (
            ("users in latest file", f"{issue.current_users:,}"),
            ("users in all", f"{issue.users:,}"),
            ("reports in all", f"{issue.reports:,}"),
            ("first report (UTC)", f"{issue.first_seen:%d %b %H:%M}"),
            ("last report (UTC)", f"{issue.last_seen:%d %b %H:%M}"),
            ("releases", escape(", ".join(issue.releases))),
        ))
    body = f"""<p><a href="/">&larr; All issues</a></p>
<h1>{escape(issue.title)}</h1>
<p>{_badge(issue.status)} <code>{issue.id}</code></p>
<div class="stats">{stats}</div>
<h2>Example stack trace</h2><pre>{escape(issue.example)}</pre>
<h2 id="reports">All {len(reports):,} reports, newest first</h2>
<table><thead><tr><th>Report (open for its trace)</th><th>Time (UTC)</th>
<th>Release</th><th>User</th><th>Device</th><th>Kind</th></tr></thead>
<tbody>{rows}</tbody></table>
<div class="pager">{link(number - 1, "Newer")}
<span>Page {number} of {pages}</span>{link(number + 1, "Older")}</div>"""
    return _layout(issue.title, body)
