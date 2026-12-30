"""plot (repo/src/plot): what is drawn, on a screen of 320 x 210 pixels."""
import math
import sys
import types
import unittest

from test_cas import Loader
from test_packages import install
from test_pipes import mk

LEFT, UP, RIGHT, DOWN, CLEAR, PLUS, MINUS = 24, 25, 26, 34, 45, 85, 75
BLUE, RED, WHITE = (90, 170, 255), (255, 110, 90), (255, 255, 255)


class Screen:
    def __init__(self):
        self.p, self.texts, self.c = {}, [], None

    def set_color(self, *c):
        self.c = c

    def dot(self, x, y):
        assert type(x) is int and type(y) is int and 0 <= x < 320 and 0 <= y < 210, (x, y)
        self.p[x, y] = self.c

    def fill_rect(self, x, y, w, h):
        assert x >= 0 and y >= 0 and w > 0 and h > 0
        for i in range(x, min(320, x + w)):
            for j in range(y, min(210, y + h)):
                self.dot(i, j)

    def draw_line(self, x, y, x2, y2):
        n = max(abs(x2 - x), abs(y2 - y), 1)
        for i in range(n + 1):
            self.dot(int(x + (x2 - x) * i / n + .5), int(y + (y2 - y) * i / n + .5))

    def draw_text(self, x, y, s):
        self.texts.append(s)


class PlotTests(unittest.TestCase):
    def setUp(self):
        L = Loader()
        sys.meta_path.insert(0, L)
        self.addCleanup(sys.meta_path.remove, L)
        self.sh, self.t = mk()
        install(self.sh, "plot")

    def plot(self, line, *keys):
        keys = list(keys) + [CLEAR]
        s = self.t.td = Screen()
        self.bars = []
        self.t.ti = types.SimpleNamespace(get_key=lambda w: keys.pop(0), bar=self.bars.append)
        self.t.reset = lambda: self.bars.append("reset")
        self.t.text = ""
        self.sh.execute(line)
        self.assertEqual((self.t.text, keys), ("", []))
        self.assertEqual(self.bars[-2:], ["ARCH84", "reset"])
        self.assertNotIn("CAS84C", sys.modules)
        s.texts = [x for x in s.texts if x != "..."]
        return s

    def err(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text.replace("E:", "")

    def test_a_curve_is_where_it_belongs(self):
        s = self.plot("plot 'sin(x)' -5 5 -2 2")
        for i in range(0, 320, 2):
            y = (2 - math.sin(-5 + i / 32)) * 191 / 4
            self.assertTrue([1 for d in (-1, 0, 1) if s.p.get((i, round(y) + d)) == BLUE], i)
        self.assertLess(len([1 for c in s.p.values() if c == BLUE]), 700)
        self.assertEqual(s.texts, ["x -5 to 5  y -2 to 2"])
        self.assertEqual(self.bars[0], "plot sin(x)")

    def test_the_height_fits_itself(self):
        self.assertEqual(self.plot("plot x^2 0 10").texts, ["x 0 to 10  y -5 to 105"])
        self.assertEqual(self.plot("plot 7").texts, ["x -10 to 10  y 6.3 to 7.7"])
        self.assertEqual(self.plot("plot 'ln(x)' -5 -1").texts, ["x -5 to -1  y -1 to 1"])      # (nothing there)
        self.assertEqual(self.plot("plot 'cos(x)' -2pi 2pi").texts[0][:18], "x -6.283 to 6.283 ")

    def test_a_pole_is_no_line(self):
        s = self.plot("plot 1/x -3.01 3 -5 5")
        rows = [y for (x, y), c in s.p.items() if c == BLUE and x in (158, 159, 160, 161, 162)]
        self.assertFalse([y for y in rows if 40 < y < 150])
        lo, hi = self.plot("plot 1/x").texts[0].split("y ")[1].split(" to ")
        self.assertLess(float(hi) - float(lo), 10)
        self.plot("plot 'tan(x)' 'e^x' 'x^9' '10^30x'")

    def test_only_poles_are_cut(self):
        def high(line):
            lo, hi = self.plot(line).texts[0].split("y ")[1].split(" to ")
            return float(lo), float(hi)
        for f in ("1/x", "1/(x-0.03)", "tan(x)", "1/x^2", "1/(x^2-4)", "x+1/(x-3)"):
            lo, hi = high("plot '%s'" % f)
            self.assertLess(hi - lo, 60, f)
            self.assertGreater(hi - lo, .1, f)
        for f, top in (("e^(-x^2)", 1), ("3e^(-x^2)' 'sin(x)", 3), ("e^(-9x^2)", 1), ("e^(-900x^2)", 1), ("x^3", 1000), ("e^x", 22026)):
            lo, hi = high("plot '%s'" % f)
            self.assertTrue(top <= hi < 1.2 * top, (f, hi))
        self.sh.vfs.write("/home/evo/d", "1\n1\n1.1\n1\n1.2\n1\n1\n500\n1\n")
        self.assertGreater(high("plot -d d")[1], 500)

    def test_two_curves_and_trace(self):
        s = self.plot("plot 'y = x' '2x+1' 0 16 0 40", RIGHT, RIGHT, LEFT, LEFT, LEFT, DOWN, DOWN, UP)
        self.assertEqual(s.texts, ["x 0 to 16  y 0 to 40", "x 8  y 8", "x 8.2  y 8.2", "x 8  y 8", "x 7.8  y 7.8", "x 7.6  y 7.6",
                                   "x 8  y 17", "x 8  y 8", "x 8  y 17"])
        self.assertIn(RED, s.p.values())
        plain = self.plot("plot 'y = x' '2x+1' 0 16 0 40")
        s = self.plot("plot 'y = x' '2x+1' 0 16 0 40", RIGHT, RIGHT, DOWN)
        gone = [k for k in plain.p if k[1] < 192 and plain.p[k] != s.p[k]]          # only the mark is different
        self.assertTrue(gone and all(abs(x - 160) <= 5 and abs(y - 110) <= 5 for x, y in gone), gone)

    def test_the_mark_leaves_nothing_behind(self):
        # along the whole curve and back again, over grid, other curves, points and lines
        self.sh.vfs.write("/home/evo/d", "".join(["%d %d\n" % (x, x * 7 % 11) for x in range(-9, 10)]))
        for line in ("plot 'tan(x)' '3sin(5x)' -4 4 -5 5", "plot -d d 'x'", "plot -l -d d 'x' '-x/2'"):
            for down in range(3 if "-d d 'x'" in line else 2):
                there = self.plot(line, *[RIGHT] + [DOWN] * down).p
                s = self.plot(line, *[RIGHT] + [DOWN] * down + [RIGHT] * 9 + [LEFT] * 14 + [RIGHT] * 5)
                self.assertEqual({k: c for k, c in s.p.items() if k[1] < 192}, {k: c for k, c in there.items() if k[1] < 192}, (line, down))

    def test_trace_ends_at_the_edges(self):
        s = self.plot("plot x 0 10", *[RIGHT] * 60)
        self.assertEqual(s.texts[-1], "x 10  y 10")
        self.assertEqual(self.plot("plot x 0 10", *[LEFT] * 60).texts[-1], "x 0  y 0")

    def test_zoom(self):
        s = self.plot("plot x 0 8", PLUS, MINUS, MINUS)
        self.assertEqual([t.split("  ")[0] for t in s.texts], ["x 0 to 8", "x 2 to 6", "x 0 to 8", "x -4 to 12"])
        self.assertEqual(self.plot("plot x 0 8", *[RIGHT] * 41 + [PLUS]).texts[-1].split("  ")[0], "x 6 to 10")
        self.plot("plot 'x^2'", *[PLUS] * 40)
        self.plot("plot 'x^2'", *[MINUS] * 40)

    def test_data(self):
        self.sh.vfs.write("/home/evo/d", "t,v\n0,0\n5 10\n\n10;20\n")
        s = self.plot("plot -d d '2x'", DOWN, DOWN, RIGHT, RIGHT)
        self.assertEqual(s.texts, ["x -0.5 to 10.5  y -2.1 to 22.1", "x 5  y 10", "x 5  y 10", "x 10  y 20", "x 10  y 20"])
        s = self.plot("plot -d d")
        self.assertEqual(len([1 for c in s.p.values() if c == WHITE]), 27)
        s = self.plot("plot -l -d d")
        self.assertGreater(len([1 for c in s.p.values() if c == WHITE]), 300)
        self.assertEqual(self.bars[0], "plot d")
        self.assertEqual(self.plot("seq 3 5 | plot").texts[0], "x 0.9 to 3.1  y 2.9 to 5.1")
        self.assertEqual(self.plot("echo 4 | plot").texts[0], "x 0 to 2  y 3.6 to 4.4")

    def test_mistakes(self):
        self.t.td = Screen()
        self.assertIn("usage: ", self.err("plot"))
        self.assertIn("only x, not t", self.err("plot t^2"))
        self.assertIn("less than", self.err("plot x 5 1"))
        self.assertIn("less than", self.err("plot x 1 5 2 2"))
        self.assertIn("which function", self.err("plot 1 5"))
        self.assertIn("at most 4", self.err("plot x x x x x"))
        self.assertIn("no such file", self.err("plot -d nothing"))
        self.assertIn("no numbers", self.err("echo a | plot"))
        self.assertIn("plot: ", self.err("plot 'sin('"))
        self.assertIn("plot: ", self.err("plot 1/0"))
        L = sys.meta_path.pop(0)            # (a version without the algebra)
        self.assertEqual(self.err("plot x"), "plot: needs a newer Arch84: sudo pacman -Syu, then reboot\n")
        sys.meta_path.insert(0, L)
        del self.t.td
        self.assertIn("needs the calculator's screen", self.err("plot x"))
        self.assertNotIn("CAS84C", sys.modules)


if __name__ == "__main__":
    unittest.main()
