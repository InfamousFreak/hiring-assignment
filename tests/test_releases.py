import unittest
from datetime import datetime, timezone

from crashcat.group import Grouper
from crashcat.parser import Report
from crashcat.releases import release_order

NPE = "java.lang.NullPointerException"
STATE = "java.lang.IllegalStateException: Draft 1 already committed"


def report(release, error, *frames):
    trace = "\n".join([error] + [f"\tat {f}(F.kt:1)" for f in frames])
    time = datetime(2026, 11, 2, tzinfo=timezone.utc)
    return Report("r", time, release, None, "d", True, trace)


def ids(*files):
    """Group several files in order and return every issue ID."""
    grouper = Grouper()
    return [issue for file in files for issue in grouper.group(file)]


class SuccessionTest(unittest.TestCase):
    def assertOneIssue(self, *files):
        self.assertEqual(len(set(ids(*files))), 1)

    def assertTwoIssues(self, *files):
        self.assertEqual(len(set(ids(*files))), 2)

    def test_renamed_method(self):
        self.assertOneIssue(
            [report("1.0", STATE, "com.ex.Store.autosave", "com.ex.Vm.type")],
            [report("2.0", STATE, "com.ex.Repo.persist", "com.ex.Vm.type")],
        )

    def test_every_package_moved(self):
        self.assertOneIssue(
            [report("1.0", NPE, "com.ex.old.A.run", "com.ex.old.B.go")],
            [report("2.0", NPE, "com.ex.fresh.A.run", "com.ex.fresh.B.go")],
        )

    def test_null_check_rewritten(self):
        self.assertOneIssue(
            [report("1.0", NPE, "com.ex.Sync.merge")],
            [report("2.0",
                    "java.lang.IllegalArgumentException: "
                    "Required value was null.",
                    "com.ex.Sync.merge")],
        )

    def test_old_method_still_in_use_is_not_a_rename(self):
        old = report("1.0", STATE, "com.ex.Store.save", "com.ex.Vm.type")
        new = report("2.0", STATE, "com.ex.Repo.save", "com.ex.Vm.type")
        still = report("2.0", STATE, "com.ex.Store.save", "com.ex.Vm.type")
        self.assertTwoIssues([old], [still, new])

    def test_different_message_is_not_a_rename(self):
        self.assertTwoIssues(
            [report("1.0", STATE, "com.ex.Store.save", "com.ex.Vm.type")],
            [report("2.0", "java.lang.IllegalStateException: Closed",
                    "com.ex.Repo.save", "com.ex.Vm.type")],
        )

    def test_one_odd_release_line_is_ignored(self):
        old = report("4.2", STATE, "com.ex.Store.save", "com.ex.Vm.type")
        new = report("4.3", STATE, "com.ex.Repo.save", "com.ex.Vm.type")
        damaged = report("4", STATE, "com.ex.Repo.save", "com.ex.Vm.type")
        self.assertOneIssue([old] * 60, [new] * 60 + [damaged])

    def test_releases_compare_by_number(self):
        self.assertLess(release_order("4.9.1"), release_order("4.10.0"))


if __name__ == "__main__":
    unittest.main()
