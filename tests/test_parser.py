import unittest

from crashcat.parser import Invalid, Report, parse

VALID = """=== report r_1 ===
time: 2026-11-02T09:23:00Z
release: 4.1.0
user: u_1
device: Pixel 8 (Android 15)
crashed: yes

java.lang.IllegalStateException: boom
\tat com.example.Main.run(Main.kt:1)
"""


def results(text):
    return list(parse(text.splitlines(keepends=True)))


class ParserTest(unittest.TestCase):
    def test_reads_every_field(self):
        [report] = results(VALID)
        self.assertEqual(
            (report.id, report.release, report.user, report.crashed),
            ("r_1", "4.1.0", "u_1", True),
        )
        self.assertTrue(report.trace.startswith("java.lang.IllegalStateException"))

    def test_user_is_optional(self):
        [report] = results(VALID.replace("user: u_1\n", ""))
        self.assertIsNone(report.user)

    def test_each_required_part_is_checked(self):
        broken = {
            "header": VALID.replace("r_1 ", ""),
            "time": VALID.replace("time: 2026-11-02T09:23:00Z\n", ""),
            "unreadable time": VALID.replace("2026-11-02T09:23:00Z", "yesterday"),
            "release": VALID.replace("release: 4.1.0\n", ""),
            "empty device": VALID.replace("Pixel 8 (Android 15)", ""),
            "crashed": VALID.replace("crashed: yes\n", ""),
            "stack": VALID.split("\n\n")[0],
            "error page": VALID.split("\n\n")[0] + "\n\n<html>502</html>\n",
        }
        for name, text in broken.items():
            with self.subTest(name):
                [result] = results(text)
                self.assertIsInstance(result, Invalid)

    def test_a_cut_off_report_does_not_swallow_the_next(self):
        first, second = results("=== report r_0 ===\ntime: 2026-1\n" + VALID)
        self.assertIsInstance(first, Invalid)
        self.assertIsInstance(second, Report)

    def test_message_spanning_lines_stays_in_the_trace(self):
        text = VALID.replace("boom", 'HTTP 500\n{"error":"internal"}')
        [report] = results(text)
        self.assertIn('{"error":"internal"}', report.trace)

    def test_windows_line_endings(self):
        [report] = results(VALID.replace("\n", "\r\n"))
        self.assertEqual(report.device, "Pixel 8 (Android 15)")

    def test_empty_file(self):
        self.assertEqual(results(""), [])


if __name__ == "__main__":
    unittest.main()
