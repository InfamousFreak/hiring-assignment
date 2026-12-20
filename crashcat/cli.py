"""Command-line interface: add weekly files, then look at the issues."""

import argparse
import sqlite3
import sys

from .parser import Report
from .store import Issue, Store
from .web import serve

_DEFAULT_DB = "crashcat.db"
_SAMPLE = 10  # reports listed by 'show'; 'reports' lists them all


def main(argv: list[str] | None = None) -> int:
    args = _arguments().parse_args(argv)
    # A console that cannot print a character from a report must not crash.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    try:
        store = Store(args.db)
        try:
            return args.run(store, args)
        finally:
            store.close()
    except (OSError, sqlite3.Error) as error:
        print(f"crashcat: {error}", file=sys.stderr)
        return 1


def _arguments() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="crashcat", description="Group crash reports into issues.")
    parser.add_argument(
        "--db", default=_DEFAULT_DB,
        help=f"file that holds the state (default: {_DEFAULT_DB})")
    commands = parser.add_subparsers(required=True, metavar="command")

    def command(name, run, help):
        sub = commands.add_parser(name, help=help, description=help)
        sub.set_defaults(run=run)
        return sub

    add = command("add", _add, "read weekly files, oldest first")
    add.add_argument("files", nargs="+")
    command("list", _list, "show the issues, most important first")
    command("show", _show, "show one issue").add_argument("issue")
    reports = command("reports", _reports, "show all reports of one issue")
    reports.add_argument("issue")
    reports.add_argument(
        "--traces", action="store_true", help="include each stack trace")
    command("reset", _reset, "forget every file read so far")
    command("serve", _serve, "open a web page on this computer").add_argument(
        "--port", type=int, default=8765)
    return parser


def _add(store: Store, args) -> int:
    for path in args.files:
        summary = store.add_file(path)
        print(f"\n=== {path} ===")
        print(f"Added {summary.added} reports to issues. "
              f"Skipped {summary.duplicates} duplicate and "
              f"{summary.invalid} invalid.\n")
        _list(store, args)
    return 0


def _list(store: Store, args) -> int:
    issues = store.issues()
    if not issues:
        print("No issues. Add a file with: crashcat add <file>")
    for rank, issue in enumerate(issues, 1):
        print(f"{rank:3}. {issue.id}  [{issue.status}]  {issue.title}")
        print(f"     {_totals(issue)}")
        print(f"     first {_time(issue.first_seen)}  "
              f"last {_time(issue.last_seen)}  "
              f"releases {', '.join(issue.releases)}")
    if issues:
        print("\nStack trace and reports of an issue: crashcat show <ID>")
    return 0


def _show(store: Store, args) -> int:
    issue = _find(store, args.issue)
    if issue is None:
        return 1
    print(f"{issue.id}  [{issue.status}]  {issue.title}")
    print(_totals(issue))
    print(f"first {_time(issue.first_seen)}  last {_time(issue.last_seen)}")
    print(f"releases {', '.join(issue.releases)}")
    print(f"\nExample stack trace (latest report):\n{issue.example}\n")
    reports = store.reports(issue.id)
    print(f"Latest {min(_SAMPLE, len(reports))} of {len(reports)} reports:")
    for report in reports[-_SAMPLE:]:
        print(_line(report))
    print(f"\nAll of them: crashcat reports {issue.id} [--traces]")
    return 0


def _reports(store: Store, args) -> int:
    issue = _find(store, args.issue)
    if issue is None:
        return 1
    for report in store.reports(issue.id):
        print(_line(report))
        if args.traces:
            print(f"{report.trace}\n")
    return 0


def _reset(store: Store, args) -> int:
    store.reset()
    print("Forgot every file. The next one starts from scratch.")
    return 0


def _serve(store: Store, args) -> int:
    serve(store, args.port)
    return 0


def _find(store: Store, wanted: str) -> Issue | None:
    for issue in store.issues():
        if issue.id.lower() == wanted.lower():
            return issue
    print(f"crashcat: no issue {wanted!r}", file=sys.stderr)
    return None


def _totals(issue: Issue) -> str:
    return (f"{issue.reports} reports, {issue.users} users in all; "
            f"{issue.current_reports} reports, {issue.current_users} users "
            "in the latest file")


def _line(report: Report) -> str:
    return (f"  {report.id}  {_time(report.time)}  {report.release}  "
            f"{report.user or '-'}  {report.device}  "
            f"{'crashed' if report.crashed else 'caught'}")


def _time(time) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC")
