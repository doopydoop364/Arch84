#!/usr/bin/env python3
"""The desktop's programs have a screen of their own, and every package is on the desktop or has a reason not to be."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "emu"))
from emu import BS, CLEAR, DOWN, ENTER, LEFT, RIGHT, UP, keys_for_text as T
import test_editor
from test_editor import shell
from test_packages import SRC, install

NOW = "sudo date -s '2026-12-30 09:50:00'"      # a Wednesday
# no icon: for the prompt, they work on what is typed after them or comes from a pipe
PROMPT = "ascii cc coreutils-extra cowfortune cowsay crun diffutils fortune fzf git git-http hashsums hello tldr tree util-linux-extra".split()


def run(pkg, line, *keys, setup=()):
    # -> what the screens said, the shell
    flat = []
    for k in keys:
        flat += T(k) if isinstance(k, str) else [k]
    sh, t, ti = shell(flat, True)
    install(sh, pkg)
    for s in setup:
        sh.execute(s)
    sh._esink = sh.errors = [""]
    pages = []
    real = t.paint

    def paint(rows):
        pages.append("\n".join("".join(x[0] for x in r).rstrip() for r in rows))
        return real(rows)
    t.paint = paint
    sh.execute(line)
    sh.flush_out()
    assert (sh.status, sh.errors, ti.keys) == (0, [""], []), (sh.status, sh.errors, ti.keys)
    return pages, sh


class ScreenTests(unittest.TestCase):
    def test_every_package_is_on_the_desktop_or_for_the_prompt(self):
        for p in sorted(os.listdir(SRC)):
            d = os.path.join(SRC, p, "root/usr/share/applications")
            self.assertNotEqual(os.path.isdir(d), p in PROMPT, p + ": give it an icon (docs/APPS.md), or add it to PROMPT here")
            for f in os.listdir(d) if os.path.isdir(d) else ():
                with open(os.path.join(d, f)) as h:
                    e = dict(ln.rstrip("\n").split("=", 1) for ln in h)
                self.assertTrue(os.path.isfile(os.path.join(SRC, p, "root/usr/bin", e["Exec"].split()[0])), f)

    def test_calc(self):
        p, sh = run("calc", "calc", "1/3+1/6", ENTER, "*4", ENTER, "1/0", ENTER, "deg", ENTER, CLEAR)
        self.assertRegex(p[-1], r"Calc  degrees\n(.*\n)*1/3\+1/6 +1/2 = 0.5\n\*4 +2\n1/0 +divide by zero\n")
        self.assertIn("ans 2 1", sh.vfs.read("/home/evo/.calc"))

    def test_units(self):
        p, sh = run("units", "units", "60 km/h in m/s", ENTER, "3 m in kg", ENTER, "3 blah", ENTER, CLEAR)
        self.assertRegex(p[-1], r"60 km/h in m/s +16.666667 m/s\n3 m in kg\n +they do not fit: m, kg\n3 blah +unknown unit: blah\n")
        p, sh = run("units", "const", DOWN, ENTER, ENTER, CLEAR)
        self.assertIn("gravity on Earth\n\n= 9.80665 m/s^2\n\nin Units: _g\n", p[2])

    def test_htop(self):
        from A84CD import JOBS

        class Job:
            def __init__(self, n, text, status=None, unit=None):
                self.n, self.text, self.status, self.unit = n, text, status, unit
                self.out = (None, None)

            def rest(self):
                pass

        JOBS[:] = [Job(1, "sleep 100"), Job(2, "true", 0), Job(3, "x", unit="timesyncd")]
        now = lambda ti, w: ti.keys.pop(0)          # (a calculator that says at once which key is down)
        q = mock.patch.object(test_editor.FakeTI, "get_key", now)
        q.start()
        self.addCleanup(q.stop)
        try:
            p, sh = run("htop", "htop", DOWN, DOWN, DOWN, UP, UP, CLEAR)
            self.assertIn("Tasks: 2  Up 0:00:0", p[0])
            self.assertIn("  PID S COMMAND\n   84 S -ash\n  101 R sleep 100\n  102 Z true\n    - S timesyncd", p[0])
            p, sh = run("htop", "htop", BS, CLEAR)
            self.assertIn("not a job", p[-1])
            p, sh = run("htop", "ps > o; htop", CLEAR)
            self.assertEqual(sh.vfs.read("/home/evo/o"), "  PID STAT COMMAND\n   84 S    -ash\n  101 R    sleep 100\n    - R    timesyncd\n")
        finally:
            JOBS[:] = []

    def test_solve(self):
        p, sh = run("solve", "solve", ENTER, "x+y=3, x-y=1", ENTER, ENTER, CLEAR, DOWN, LEFT, CLEAR)
        self.assertTrue([x for x in p if "\n  x = 2\n  y = 1\n" in x])
        self.assertIn("> x-y=1", p[-1])
        self.assertNotIn("x+y=3", p[-1])
        p, sh = run("solve", "solve", ENTER, "2x+", ENTER, ENTER, CLEAR, CLEAR)
        self.assertIn("> = solve", p[-1])

    def test_stats(self):
        p, sh = run("stats", "stats", ENTER, "3 5 8.5", ENTER, ENTER, CLEAR, CLEAR)
        self.assertIn("  mean    5.5\n", p[-2])
        p, sh = run("stats", "stats", ENTER, "1,2 2,4", ENTER, ENTER, CLEAR, DOWN, LEFT, UP, ENTER, CLEAR, CLEAR)
        self.assertTrue([x for x in p if "y = 2 x + 0" in x])
        self.assertTrue([x for x in p if "two points" in x])
        p, sh = run("stats", "stats", ENTER, "1,2 3", ENTER, CLEAR)
        self.assertIn("not both", p[-1])
        p, sh = run("stats", "stats", ENTER, "abc", ENTER, CLEAR)
        self.assertIn("a number is wrong", p[-1])

    def test_grades(self):
        p, sh = run("school", "school", DOWN, DOWN, ENTER, ENTER, "math", ENTER, ENTER, ENTER, "85 92:2", ENTER, DOWN, ENTER, "90", ENTER, CLEAR, CLEAR, CLEAR)
        self.assertTrue([x for x in p if x.startswith("math  89.67\n") and "for 90 the next one: 91" in x])
        self.assertEqual(sh.vfs.read("/home/evo/.grades"), "math|85 92:2\n")
        p, sh = run("school", "school", DOWN, DOWN, ENTER, ENTER, "x", ENTER, ENTER, ENTER, "a", ENTER, CLEAR, CLEAR, CLEAR)
        self.assertTrue([x for x in p if "not a grade" in x])
        p, sh = run("school", "school", DOWN, DOWN, ENTER, ENTER, CLEAR, CLEAR, setup=["echo 'x|1 b' > ~/.grades"])
        self.assertTrue([x for x in p if "a wrong number" in x])

    def test_timetable(self):
        p, sh = run("school", "school", DOWN, ENTER, ENTER, "8:00", ENTER, "math 204", ENTER, RIGHT, ENTER, "9:99", ENTER, CLEAR, CLEAR, setup=[NOW])
        self.assertTrue([x for x in p if x.startswith("Timetable  < wed >\n> 08:00 math 204\n")])
        self.assertTrue([x for x in p if "< thu >" in x and "looks like" in x])
        self.assertEqual(sh.vfs.read("/home/evo/.timetable"), "wed 08:00 math 204\n")
        p, sh = run("school", "school", DOWN, ENTER, ENTER, DOWN, ENTER, CLEAR, CLEAR, setup=[NOW, "echo 'Wed 8:00 math' > ~/.timetable"])
        self.assertEqual(sh.vfs.read("/home/evo/.timetable"), "")

    def test_homework(self):
        p, sh = run("school", "school", ENTER, ENTER, DOWN, ENTER, "math", ENTER, "it's p. 42", ENTER, DOWN, ENTER, CLEAR, CLEAR, setup=[NOW])
        self.assertTrue([x for x in p if ">  1 fri 01-01 math: it's p. 42" in x])
        self.assertTrue([x for x in p if ">  1 done      math: it's p. 42" in x])
        p, sh = run("school", "school", ENTER, DOWN, LEFT, DOWN, ENTER, CLEAR, CLEAR, setup=[NOW, "homework add fri math x > /dev/null"])
        self.assertIn("nothing to do", p[-2])
        p, sh = run("school", "school", ENTER, ENTER, CLEAR, CLEAR)     # no clock: it says so
        self.assertNotIn("Traceback", "".join(p))

    def test_plot(self):
        p, sh = run("plot", "plot", ENTER, "sin(x)", ENTER, DOWN, ENTER, "-5 5", ENTER, DOWN, CLEAR)
        self.assertIn("  window: -5 5\n> y = sin(x)\n", p[-1])
        self.assertEqual(sh.vfs.read("/home/evo/.plot"), "-5 5\nsin(x)\n")
        # what plot says is shown (here: the algebra is missing)
        p, sh = run("plot", "plot", DOWN, ENTER, CLEAR, CLEAR, setup=["printf '\\nsin(y)\\n' > ~/.plot"])
        self.assertTrue([x for x in p if "needs a newer Arch84" in x])
        p, sh = run("plot", "plot", DOWN, ENTER, DOWN, ENTER, "a b", ENTER, CLEAR)
        self.assertTrue([x for x in p if "first a function" in x])
        self.assertIn("two or four numbers", p[-1])

    def test_qr(self):
        p, sh = run("qr", "qr", "hello", ENTER, CLEAR, CLEAR)
        self.assertIn("Text or link:", p[-1])

    def test_password(self):
        import A84PF
        was = A84PF.rand
        self.addCleanup(setattr, A84PF, "rand", was)
        A84PF.rand = lambda n: os.urandom(n)
        p, sh = run("pwgen", "pwgen", DOWN, RIGHT, RIGHT, DOWN, ENTER, DOWN, ENTER, CLEAR)
        self.assertRegex(p[-1], r"length      < 14 >\n  \[ \] capitals\n> \[ \] digits\n  \[ \] signs\n\n  [a-z]{14}\n")

    def test_without_the_screen_as_before(self):
        # in a pipe or a script nothing asks
        p, sh = run("units", "const | wc -l > n")
        self.assertGreater(int(sh.vfs.read("/home/evo/n")), 40)


if __name__ == "__main__":
    unittest.main()
