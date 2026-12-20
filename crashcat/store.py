"""Remember every file read so far, and summarise the issues in it.

Only the reports and the issue each was given are stored. Counts, dates and
statuses are worked out from those rows, so they cannot drift apart.
"""

import sqlite3
from dataclasses import dataclass
from datetime import datetime

from .group import Grouper
from .parser import Invalid, Report, parse
from .rank import harm
from .releases import release_order
from .title import titles

_SCHEMA = """
CREATE TABLE IF NOT EXISTS files (number INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY, file INTEGER, issue TEXT, time TEXT, release TEXT,
    user TEXT, device TEXT, crashed INTEGER, trace TEXT
);
CREATE INDEX IF NOT EXISTS reports_by_issue ON reports (issue, time);
"""


@dataclass(frozen=True)
class Summary:
    """What happened to the reports of one file."""

    added: int
    duplicates: int
    invalid: int


@dataclass(frozen=True)
class Issue:
    id: str
    title: str
    status: str  # new, ongoing, back or quiet
    reports: int
    users: int
    first_seen: datetime
    last_seen: datetime
    releases: list[str]
    example: str  # stack trace of the latest report
    current_reports: int  # this and the next two: the latest file only
    current_users: int
    current_crashed_users: int

    @property
    def harm(self) -> float:
        return harm(self.current_users, self.current_crashed_users)


class Store:
    def __init__(self, path: str) -> None:
        self._db = sqlite3.connect(path)
        self._db.executescript(_SCHEMA)
        self._load_grouper()
        self._seen_version = self._data_version()

    def close(self) -> None:
        self._db.close()

    def reset(self) -> None:
        """Forget every file read so far."""
        with self._db:
            self._db.execute("DELETE FROM reports")
            self._db.execute("DELETE FROM files")
        self._load_grouper()

    def add_file(self, path: str, name: str | None = None) -> Summary:
        """Read one weekly file. Either all of it is stored or none of it."""
        # The web server stays open while the command line may add files.
        if self._data_version() != self._seen_version:
            self._load_grouper()
            self._seen_version = self._data_version()
        fresh: dict[str, Report] = {}
        duplicates = invalid = 0
        with open(path, encoding="utf-8-sig", errors="replace") as lines:
            for result in parse(lines):
                if isinstance(result, Invalid):
                    invalid += 1
                elif result.id in fresh or self._has_report(result.id):
                    duplicates += 1
                else:
                    fresh[result.id] = result

        reports = list(fresh.values())
        try:
            issues = self._grouper.group(reports)
            with self._db:
                number = self.file_count() + 1
                self._db.execute(
                    "INSERT INTO files VALUES (?, ?)", (number, name or str(path)))
                self._db.executemany(
                    "INSERT INTO reports VALUES (?,?,?,?,?,?,?,?,?)",
                    [_row(r, number, i) for r, i in zip(reports, issues)])
        except BaseException:
            self._load_grouper()  # forget what the failed file taught it
            raise
        return Summary(len(reports), duplicates, invalid)

    def file_count(self) -> int:
        return self._db.execute("SELECT COUNT(*) FROM files").fetchone()[0]

    def issues(self) -> list[Issue]:
        """Every issue, most harmful now first.

        Counts and dates cover all files. Status and ranking follow the latest
        one, so quiet issues come last, those that hurt most people first.
        """
        latest = self.file_count()
        releases: dict[str, list[str]] = {}
        for issue, release in self._db.execute(
                "SELECT DISTINCT issue, release FROM reports"):
            releases.setdefault(issue, []).append(release)

        rows = self._db.execute(
            """SELECT issue, COUNT(*), COUNT(DISTINCT user),
                      MIN(time), MAX(time), MIN(file),
                      MAX(file = :latest), MAX(file = :latest - 1),
                      SUM(file = :latest),
                      COUNT(DISTINCT CASE WHEN file = :latest THEN user END),
                      COUNT(DISTINCT CASE WHEN file = :latest AND crashed
                                          THEN user END)
               FROM reports GROUP BY issue ORDER BY issue""",
            {"latest": latest}).fetchall()
        examples = {row[0]: self._latest_trace(row[0]) for row in rows}
        names = titles(examples)
        found = [
            Issue(
                id=issue,
                title=names[issue],
                status=_status(first_file == latest, current, previous),
                reports=count,
                users=users,
                first_seen=datetime.fromisoformat(first),
                last_seen=datetime.fromisoformat(last),
                releases=sorted(releases[issue], key=release_order),
                example=examples[issue],
                current_reports=now,
                current_users=now_users,
                current_crashed_users=now_crashed,
            )
            for (issue, count, users, first, last, first_file, current,
                 previous, now, now_users, now_crashed) in rows
        ]
        return sorted(found, key=lambda i: (
            -i.harm, -i.current_reports, -i.users, -i.reports, i.id))

    def reports(self, issue: str) -> list[Report]:
        """All reports of one issue, oldest first."""
        rows = self._db.execute(
            """SELECT id, time, release, user, device, crashed, trace
               FROM reports WHERE issue = ? ORDER BY time, id""", (issue,))
        return [
            Report(id, datetime.fromisoformat(time), release, user, device,
                   bool(crashed), trace)
            for id, time, release, user, device, crashed, trace in rows
        ]

    def _data_version(self) -> int:
        """Changes when another connection writes to the database."""
        return self._db.execute("PRAGMA data_version").fetchone()[0]

    def _load_grouper(self) -> None:
        self._grouper = Grouper()
        for trace, release, issue in self._db.execute(
                "SELECT trace, release, issue FROM reports ORDER BY rowid"):
            self._grouper.restore(trace, release, issue)

    def _has_report(self, report_id: str) -> bool:
        query = "SELECT 1 FROM reports WHERE id = ?"
        return self._db.execute(query, (report_id,)).fetchone() is not None

    def _latest_trace(self, issue: str) -> str:
        return self._db.execute(
            "SELECT trace FROM reports WHERE issue = ? "
            "ORDER BY time DESC, id LIMIT 1", (issue,)).fetchone()[0]


def _status(first_time: bool, in_current: bool, in_previous: bool) -> str:
    if not in_current:
        return "quiet"
    if first_time:
        return "new"
    return "ongoing" if in_previous else "back"


def _row(report: Report, file: int, issue: str) -> tuple:
    # The parser gives UTC, so sorting this text sorts the times.
    return (report.id, file, issue, report.time.isoformat(), report.release, report.user,
            report.device, report.crashed, report.trace)
