"""timer (repo/src/timer): the digits are read back from the screen, with a clock that goes by itself."""
import types
import unittest

import A84FS
import time
from test_packages import install
from test_pipes import mk
from test_plot import CLEAR, PLUS, Screen

ENTER = 105
SEGMENTS = ("abcefg", "cf", "acdeg", "acdfg", "bcdf", "abdfg", "abdefg", "acf", "abcdefg", "abcdfg")


def read(s):
    # what the seven segments show, '' without any
    lit = {p for p, c in s.p.items() if c != (0, 0, 0) and p[1] < 142}
    cols = sorted({x for x, y in lit})
    r, start = "", None
    for x in range(321):
        if x in cols and start is None:
            start = x
        elif x not in cols and start is not None:
            r += glyph({p for p in lit if start <= p[0] < x}, start, x)
            start = None
    return r


def glyph(p, x0, x1):
    top, end = min(y for x, y in p), max(y for x, y in p) + 1
    if end - top < 20:
        return "."
    if x1 - x0 < 14 and (x0, (top + end) // 2) not in p and len({y for x, y in p}) < (end - top) * .8:
        return ":"
    w = (end - top) // 2
    if x1 - x0 < w - 2:
        return "1"
    mid = top + w
    at = {"a": (x0 + w // 2, top), "b": (x0, top + w // 2), "c": (x1 - 1, top + w // 2), "d": (x0 + w // 2, mid),
          "e": (x0, mid + w // 2), "f": (x1 - 1, mid + w // 2), "g": (x0 + w // 2, end - 1)}
    return str(SEGMENTS.index("".join(k for k in "abcdefg" if at[k] in p)))


class Quick(Screen):
    new = True

    def fill_rect(self, x, y, w, h):
        assert x >= 0 and y >= 0 and w > 0 and h > 0 and x + w <= 320 and y + h <= 210
        self.new = True
        self.p.update(dict.fromkeys([(i, j) for i in range(x, x + w) for j in range(y, y + h)], self.c))


class TimerTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "timer")
        self.now, self.seen, self.keys, self.waits = 5000, [], {}, 0
        for m, n, f in ((A84FS, "now_ms", lambda: self.now), (A84FS, "ms_since", lambda t: self.now - t), (time, "sleep", self.sleep)):
            self.addCleanup(setattr, m, n, getattr(m, n))
            setattr(m, n, f)

    def sleep(self, s):
        self.now += int(s * 1000)

    def key(self, wait):
        # keys: {milliseconds since the start: key}
        if self.s.new:
            self.s.new = False
            self.last = read(self.s) if self.s.p.get((0, 0)) == (0, 0, 0) else "flash"
        s = self.last
        if not self.seen or self.seen[-1][1] != s:
            self.seen.append((self.now - 5000, s))
        self.assertLess(self.now, 10 ** 8)
        if wait:
            self.waits += 1
            return ENTER
        for at in sorted(self.keys):
            if at <= self.now - 5000:
                return self.keys.pop(at)
        return 0

    def run_(self, line, keys=None):
        self.keys = keys or {}
        self.s = self.t.td = Quick()
        self.t.ti = types.SimpleNamespace(get_key=self.key)
        self.t.reset = lambda: None
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text

    def test_counts_down_and_flashes(self):
        self.assertEqual(self.run_("timer 12s", {13000: ENTER}), "")
        self.assertEqual([s for at, s in self.seen], ["0:%02d" % n for n in range(12, 0, -1)] + ["flash"])
        for at, s in self.seen[:-1]:
            self.assertLess(abs(at - (12 - int(s[2:])) * 1000), 60, s)
        self.assertIn("Time is up: 12s", self.s.texts)
        self.assertEqual(self.sh.status, 0)

    def test_every_digit_in_every_place(self):
        self.run_("timer 1:00:40", {81000: CLEAR})
        got = [s for at, s in self.seen]
        want = ["1:00:%02d" % n for n in range(40, -1, -1)] + ["59:%02d" % n for n in range(59, 19, -1)]
        self.assertEqual(got[:len(want)], want)
        self.assertEqual(self.sh.status, 1)

    def test_stop_and_go_on(self):
        self.run_("timer 5s", {2000: ENTER, 60000: ENTER, 63500: ENTER})
        self.assertEqual([s for at, s in self.seen], ["0:05", "0:04", "0:03", "0:02", "0:01", "flash"][:len(self.seen)])
        self.assertGreater(self.seen[-1][0], 62900)

    def test_nobody_there(self):
        self.run_("timer 1s")
        self.assertEqual(self.waits, 1)         # (then it waits for a key, and Arch84 can switch off)

    def test_stopwatch(self):
        out = self.run_("stopwatch", {1500: PLUS, 4000: PLUS, 5000: ENTER, 9000: ENTER, 10000: CLEAR}).split("\n")
        self.assertEqual([l.split() for l in out[:2]], [["Lap", "1", "0:01.5", "at", "0:01.5"], ["Lap", "2", "0:02.5", "at", "0:04.0"]])
        self.assertTrue(out[2].startswith("Total 0:06."), out)
        self.assertIn(("0:03.2"), [s for at, s in self.seen])

    def test_pomodoro(self):
        self.run_("pomodoro 2 1", {120500: ENTER, 181500: ENTER, 190000: CLEAR})
        s = [s for at, s in self.seen]
        self.assertEqual([s[0], s[121], s[-1][:3]], ["2:00", "1:00", "1:5"])
        for x in ("Work 1", "Break!", "Break", "Back to work!", "Work 2"):
            self.assertIn(x, self.s.texts)

    def test_the_app(self):
        # the desktop starts it without a time: choose, set the minutes, start; afterwards the choice is back
        import A84TK
        said, todo = [], [("right", 0), ("left", 0), ("enter", 0), ("enter", 1), ("clear", 0), ("left", 2), ("enter", 2), ("clear", 2)]

        def choose(ui, rows, i=0, foot="", keys="clear"):
            said.append(rows)
            return todo.pop(0)
        for n, f in (("ok", lambda ui: True), ("choose", choose), ("reset", lambda ui: None), ("close", lambda ui: None)):
            self.addCleanup(setattr, A84TK.App, n, getattr(A84TK.App, n))
            setattr(A84TK.App, n, f)
        self.t.translate, self.t.rows, self.t.cols = None, 11, 32
        self.run_("timer", {600500: CLEAR, 601000: PLUS, 602500: CLEAR, 603000: CLEAR})
        self.assertEqual(self.sh.status, 0)
        self.assertEqual([r[0] for r in said[:3]], ["Timer      10 min", "Timer      15 min", "Timer      10 min"])
        self.assertEqual([len(r) for r in said], [4, 4, 4, 4, 2, 4, 4, 4])
        self.assertIn("Pomodoro   20 min work", said[-1])
        self.assertIn("20:00", [s for at, s in self.seen])

    def test_wrong_times(self):
        for a in ("", "x", "1:75", "5x", "0", "10m5", "-p 0", "-p 1 2 3", "1:x"):
            self.assertIn("timer: 10 (minutes)", self.run_("timer " + a), a)
            self.assertEqual(self.sh.status, 2)

    def test_times(self):
        for a, s in (("10", "10:00"), ("1:30", "1:30"), ("90s", "1:30"), ("1h20m", "1:20:00")):
            self.seen, self.now = [], 5000
            self.run_("timer " + a, {100: CLEAR})
            self.assertEqual(self.seen[0][1], s)


if __name__ == "__main__":
    unittest.main()
