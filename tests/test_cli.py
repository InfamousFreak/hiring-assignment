import contextlib
import io

from crashcat.cli import main

from .test_store import MOOD, StoreCase, block


class CliTest(StoreCase):
    def run_cli(self, *args):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = main(["--db", str(self.folder / "cli.db"), *args])
        return code, out.getvalue()

    def week(self, text):
        path = self.folder / "week.txt"
        path.write_bytes(text.encode("utf-8", errors="surrogateescape"))
        return str(path)

    def test_add_show_and_reset(self):
        code, out = self.run_cli("add", self.week(block("r_1", *MOOD)))
        self.assertEqual(code, 0)
        self.assertIn("Added 1 reports", out)
        issue = next(word for word in out.split() if word.startswith("CR-"))
        for command in ("show", "reports"):
            code, out = self.run_cli(command, issue)
            self.assertIn("r_1", out)
        self.run_cli("reset")
        self.assertIn("No issues", self.run_cli("list")[1])

    def test_mistakes_are_reported_without_a_traceback(self):
        self.assertEqual(self.run_cli("add", "no-such-file.txt")[0], 1)
        self.assertEqual(self.run_cli("show", "CR-nothing")[0], 1)

    def test_hostile_input_does_not_crash(self):
        head = ("=== report {} ===\ntime: {}\nrelease: {}\ndevice: d\n"
                "crashed: yes\n\n")
        frame = "\tat com.ex.A.run(A.kt:1)\n"
        time = "2026-11-02T00:00:00Z"
        cases = {
            "frames only": head.format(1, time, "1") + frame,
            "starts suppressed":
                head.format(1, time, "1") + "Suppressed: x\n" + frame,
            "impossible time":
                head.format(1, "0001-01-01T00:00:00+05:00", "1") + frame,
            "huge release": head.format(1, time, "9" * 5000) + frame,
            "huge message": head.format(1, time, "1")
                + "a.Error: " + "x" * 300_000 + "\n" + frame,
            "binary": "\x00\udcff\udcfe\n=== report x ===\n\x00",
            "empty": "",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.run_cli("reset")
                self.assertEqual(self.run_cli("add", self.week(text))[0], 0)
