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
                c.now = "> " if c.stuck else "WAIT" if "echo WAIT" in line else shown[c.typed - 1]
                c.stuck = c.now == "> "         # the shell waits for the rest of the line, whatever is typed, until CLEAR

            def tool(*a):
                if a[-2:] == ("--key", "15"):
                    c.stuck = False
            c.stuck, c.tool = False, tool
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

    def test_a_line_that_was_left_open_is_ended_first(self):
        self.assertEqual(self.ask("> ", "PASS")[:2], (True, 2))

    def test_only_once(self):
        self.assertEqual(self.ask("syntax error", "syntax error", "PASS")[:2], (None, 2))

    def test_what_hangs_is_not_asked_again(self):
        self.assertEqual(self.ask("busy", "PASS"), (None, 1, ""))


class Online(unittest.TestCase):
    def wait(self, *answers):
        """answers: what the web site says each time, a number is an HTTP error -> how often it was asked"""
        left = list(answers)

        def get(url, timeout):
            x = left.pop(0)
            if isinstance(x, int):
                raise r.urllib.error.HTTPError(url, x, "", {}, io.BytesIO())
            return io.BytesIO(x.encode())
        with mock.patch.object(r.urllib.request, "urlopen", get), mock.patch.object(r.time, "sleep", lambda s: None):
            r.online("1.abc", "native-testing")
        return len(answers) - len(left)

    def test_it_waits_for_a_folder_that_is_not_there_yet(self):
        self.assertEqual(self.wait(404, "arch84\t0\t0.old\t1\tnative-testing\n", "arch84\t0\t1.abc\t1\tnative-testing\n"), 3)

    def test_other_errors_stop_it(self):
        with self.assertRaises(r.urllib.error.HTTPError):
            self.wait(500)


if __name__ == "__main__":
    unittest.main()
