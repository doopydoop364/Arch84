"""tools/release_check.py: what counts as an answer of the calculator (without one).
Run: python3 test_release_check.py"""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import release_check as r


class Answers(unittest.TestCase):
    def ask(self, *shown):
        """shown: what the screen says after each time the test is typed"""
        c = object.__new__(r.Calc)
        c.name, c.good, c.bad, c.wait, c.typed = "t", "PASS", "FAIL", "WAIT", 0
        with tempfile.TemporaryDirectory() as c.dir:
            open(c.dir + "/out.png", "w").close()

            def type_(line, secs=1):
                c.typed += "if " in line
                c.now = "WAIT" if "echo WAIT" in line else shown[c.typed - 1]
            c.type, c.word, c.at_prompt = type_, lambda: c.now, lambda: c.now != "busy"
            clock = iter(range(10 ** 6))
            with mock.patch.object(r.time, "sleep", lambda s: None), mock.patch.object(r.time, "time", lambda: next(clock)), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                got = c.answer("true", 30)
        return got, c.typed, out.getvalue()

    def test_pass_and_fail_count_at_once(self):
        self.assertEqual(self.ask("PASS"), (True, 1, ""))
        self.assertEqual(self.ask("FAIL"), (False, 1, ""))

    def test_a_broken_line_is_typed_once_more_and_it_says_so(self):
        got, n, said = self.ask("syntax error", "PASS")
        self.assertEqual((got, n), (True, 2))
        self.assertIn("typed once more", said)
        self.assertEqual(self.ask("syntax error", "FAIL")[:2], (False, 2))

    def test_only_once(self):
        self.assertEqual(self.ask("syntax error", "syntax error", "PASS")[:2], (None, 2))

    def test_what_hangs_is_not_asked_again(self):
        self.assertEqual(self.ask("busy", "PASS"), (None, 1, ""))


if __name__ == "__main__":
    unittest.main()
