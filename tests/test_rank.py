from crashcat.title import titles

from .test_store import MOOD, SYNC, StoreCase, block


class RankTest(StoreCase):
    def order(self):
        return [issue.title.split()[0] for issue in self.store.issues()]

    def test_people_count_for_more_than_report_volume(self):
        self.add(*[block(f"a{n}", *MOOD, user="u_1") for n in range(5)],
                 block("b1", *SYNC, user="u_1"),
                 block("b2", *SYNC, user="u_2"))
        self.assertEqual(self.order()[0], "SocketTimeoutException")

    def test_a_crash_outweighs_a_few_caught_errors(self):
        caught = [block(f"b{n}", *SYNC, user=f"u_{n}").replace(
            "crashed: yes", "crashed: no") for n in range(3)]
        self.add(block("a1", *MOOD), *caught)
        self.assertEqual(self.order()[0], "IllegalArgumentException")

    def test_only_the_latest_file_counts(self):
        self.add(*[block(f"a{n}", *MOOD, user=f"u_{n}") for n in range(9)])
        self.add(block("b1", *SYNC))
        self.assertEqual(self.order(),
                         ["SocketTimeoutException", "IllegalArgumentException"])

    def test_title_says_what_where_and_why(self):
        self.add(block("a1", *MOOD))
        self.assertEqual(
            self.store.issues()[0].title,
            "IllegalArgumentException in MoodChart.drawAverage: "
            "Cannot round NaN value.")

    def test_shared_helper_titles_name_the_caller(self):
        traces = {
            key: "java.lang.NullPointerException\n"
                 "\tat com.ex.Base.get(B.kt:1)\n"
                 f"\tat com.ex.{key}.close(P.kt:2)"
            for key in ("Profile", "Search")
        }
        self.assertIn("(via Profile.close)", titles(traces)["Profile"])
        self.assertIn("(via Search.close)", titles(traces)["Search"])
