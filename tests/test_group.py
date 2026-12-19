import unittest

from crashcat.group import Grouper
from crashcat.score import pairwise
from crashcat.trace import parse_trace


def trace(error, *frames, line=1):
    return "\n".join([error] + [f"\tat {f}(File.kt:{line})" for f in frames])


NPE = "java.lang.NullPointerException"


class GroupingTest(unittest.TestCase):
    def assertSameIssue(self, first, second):
        grouper = Grouper()
        self.assertEqual(grouper.assign(first), grouper.assign(second))

    def assertDifferentIssues(self, first, second):
        grouper = Grouper()
        self.assertNotEqual(grouper.assign(first), grouper.assign(second))

    def test_line_numbers_and_message_values_are_ignored(self):
        self.assertSameIssue(
            trace(f"{NPE}: draft 12 gone", "com.ex.A.run", line=10),
            trace(f"{NPE}: draft 99 gone", "com.ex.A.run", line=14),
        )

    def test_wrapping_is_ignored(self):
        inner = trace(f"Caused by: {NPE}", "com.ex.A.run")
        outer = trace("java.lang.RuntimeException: wrapped", "android.os.H.go")
        self.assertSameIssue(trace(NPE, "com.ex.A.run"), f"{outer}\n{inner}")

    def test_shared_helper_with_different_callers_stays_apart(self):
        self.assertDifferentIssues(
            trace(NPE, "com.ex.Base.get", "com.ex.Profile.close"),
            trace(NPE, "com.ex.Base.get", "com.ex.Search.open"),
        )

    def test_sibling_methods_with_a_common_caller_are_joined(self):
        self.assertSameIssue(
            trace(NPE, "com.ex.Dao.update", "com.ex.Repo.save"),
            trace(NPE, "com.ex.Dao.insert", "com.ex.Repo.save"),
        )

    def test_recursion_depth_is_ignored(self):
        cycle = ["com.ex.Tree.visit", "com.ex.Tree.walk"]
        error = "java.lang.StackOverflowError"
        self.assertSameIssue(
            trace(error, *cycle * 4), trace(error, *cycle[::-1] * 9)
        )

    def test_without_app_code_the_message_separates(self):
        self.assertDifferentIssues(
            trace("java.io.IOException: reset", "java.net.S.read"),
            trace("java.io.IOException: refused", "java.net.S.read"),
        )

    def test_id_does_not_depend_on_what_was_read_before(self):
        other = trace(NPE, "com.ex.B.run")
        wanted = trace(NPE, "com.ex.A.run")
        later = Grouper()
        later.assign(other)
        self.assertEqual(Grouper().assign(wanted), later.assign(wanted))


class TraceTest(unittest.TestCase):
    def test_suppressed_exceptions_are_not_causes(self):
        text = "\n".join([
            "java.io.IOException: outer",
            "\tat com.ex.A.run(A.kt:1)",
            "\tSuppressed: java.io.IOException: cleanup",
            "\t\tat com.ex.B.close(B.kt:2)",
            "\tCaused by: java.lang.IllegalStateException",
            "\t\tat com.ex.C.x(C.kt:3)",
            "Caused by: java.lang.ArithmeticException",
            "\tat com.ex.D.y(D.kt:4)",
        ])
        self.assertEqual(
            [e.type for e in parse_trace(text)],
            ["java.io.IOException", "java.lang.ArithmeticException"],
        )


class ScoreTest(unittest.TestCase):
    def test_splitting_costs_recall_and_merging_costs_precision(self):
        split = pairwise(["a", "a"], [1, 2])
        merged = pairwise(["a", "b"], [1, 1])
        self.assertEqual((split.precision, split.recall), (1.0, 0.0))
        self.assertEqual((merged.precision, merged.recall), (0.0, 1.0))


if __name__ == "__main__":
    unittest.main()
