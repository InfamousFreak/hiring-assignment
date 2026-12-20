import tempfile
import unittest
from pathlib import Path

from crashcat.store import Store, Summary

MOOD = ("java.lang.IllegalArgumentException: Cannot round NaN value.",
        "com.ex.MoodChart.drawAverage")
SYNC = ("java.net.SocketTimeoutException: timeout", "com.ex.SyncClient.push")


def block(report_id, error, frame, user="u_1", release="4.1.0",
          time="2026-11-02T09:00:00Z"):
    lines = [f"=== report {report_id} ===", f"time: {time}",
             f"release: {release}"]
    if user:
        lines.append(f"user: {user}")
    lines += ["device: Pixel", "crashed: yes", "", error,
              f"\tat {frame}(F.kt:1)", ""]
    return "\n".join(lines) + "\n"


class StoreCase(unittest.TestCase):
    """A store in a temporary folder, shared by the tests that need one."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.store = self.open()

    def open(self):
        store = Store(str(self.folder / "state.db"))
        self.addCleanup(store.close)
        return store

    def add(self, *blocks, store=None):
        path = self.folder / "week.txt"
        path.write_text("".join(blocks), encoding="utf-8")
        return (store or self.store).add_file(path)

    def statuses(self):
        return {issue.id: issue.status for issue in self.store.issues()}


class StoreTest(StoreCase):
    def test_statuses_follow_the_assignment_example(self):
        weeks = [
            [block("r_01", *MOOD)],
            [block("r_02", *MOOD), block("r_03", *SYNC)],
            [block("r_04", *SYNC)],
            [block("r_05", *MOOD)],
        ]
        seen = []
        for week in weeks:
            self.add(*week)
            seen.append(self.statuses())
        mood = next(iter(seen[0]))
        sync = next(i for i in seen[1] if i != mood)
        self.assertEqual([s[mood] for s in seen],
                         ["new", "ongoing", "quiet", "back"])
        self.assertEqual([s.get(sync) for s in seen],
                         [None, "new", "ongoing", "quiet"])

    def test_totals_are_cumulative(self):
        self.add(block("r_1", *MOOD, time="2026-11-02T10:00:00+05:00"),
                 block("r_2", *MOOD, user=None))
        self.add(block("r_3", *MOOD, release="4.10.0",
                       time="2026-11-09T00:00:00Z"),
                 block("r_4", *MOOD, user="u_2", release="4.9.0"))
        [issue] = self.store.issues()
        self.assertEqual((issue.reports, issue.users), (4, 2))
        self.assertEqual(issue.releases, ["4.1.0", "4.9.0", "4.10.0"])
        self.assertEqual(issue.first_seen.isoformat(),
                         "2026-11-02T05:00:00+00:00")
        self.assertEqual(issue.last_seen.day, 9)
        self.assertEqual([r.id for r in self.store.reports(issue.id)],
                         ["r_1", "r_2", "r_4", "r_3"])

    def test_duplicates_and_invalid_reports_are_counted_not_stored(self):
        first = self.add(block("r_1", *MOOD), block("r_1", *MOOD),
                         "=== report r_2 ===\ntime: 2026\n")
        second = self.add(block("r_1", *MOOD), block("r_3", *MOOD))
        self.assertEqual(first, Summary(added=1, duplicates=1, invalid=1))
        self.assertEqual(second, Summary(added=1, duplicates=1, invalid=0))
        self.assertEqual(self.store.issues()[0].reports, 2)

    def test_state_survives_reopening(self):
        old = ("java.lang.IllegalStateException", "com.ex.Store.save\n"
               "\tat com.ex.Vm.type")
        new = ("java.lang.IllegalStateException", "com.ex.Repo.save\n"
               "\tat com.ex.Vm.type")
        frames = lambda name: name[1].replace("\n\tat", "(F.kt:1)\n\tat")
        self.add(block("r_1", old[0], frames(old)))
        reopened = self.open()
        self.add(block("r_2", new[0], frames(new), release="4.2.0"),
                 store=reopened)
        [issue] = reopened.issues()
        self.assertEqual((issue.reports, issue.status), (2, "ongoing"))

    def test_reset_forgets_everything(self):
        self.add(block("r_1", *MOOD))
        self.store.reset()
        self.assertEqual(self.store.issues(), [])
        self.assertEqual(self.add(block("r_1", *MOOD)).added, 1)
        self.assertEqual(list(self.statuses().values()), ["new"])


if __name__ == "__main__":
    unittest.main()
