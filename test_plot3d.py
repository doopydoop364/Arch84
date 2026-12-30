#!/usr/bin/env python3
"""plot3d (A84QB). The drawing itself is C: native/mpflash/tools/test_net3d.py."""
import struct
import sys
import types
import unittest

import A84QB
from test_arch84 import mk, run
from test_cas import Loader


class Plot(unittest.TestCase):
    def setUp(self):
        L = Loader()
        sys.meta_path.insert(0, L)
        self.addCleanup(sys.meta_path.remove, L)
        self.drawn = []
        self.old = sys.modules.get("ti_graphics")
        m = sys.modules["ti_graphics"] = types.ModuleType("ti_graphics")
        m.net = lambda b, *a: self.drawn.append((bytes(b),) + a)
        self.addCleanup(lambda: sys.modules.update(ti_graphics=self.old) if self.old else sys.modules.pop("ti_graphics"))
        self.sh, self.t = mk()
        self.texts = []
        self.bars = []

    def plot(self, args, *keys):
        keys = list(keys) + [45]
        td = types.SimpleNamespace(set_color=lambda *a: None, fill_rect=lambda *a: None, draw_text=lambda x, y, s: self.texts.append(s))
        t = types.SimpleNamespace(td=td, ti=types.SimpleNamespace(get_key=lambda w: keys.pop(0), bar=self.bars.append), reset=lambda: self.bars.append("reset"))
        old, self.sh.term = self.sh.term, t
        try:
            self.assertEqual(A84QB.cmd_plot3d(self.sh, args), 0)
        finally:
            self.sh.term = old

    def z(self, k=0):
        b = self.drawn[k][0]
        return struct.unpack("<%dh" % (len(b) // 2), b)

    def test_heights(self):
        self.plot(["-n", "2", "z = x + 3y", "-1", "1"])
        self.assertEqual(self.drawn[0][1], 3)
        self.assertEqual(self.z(), (-1000, -750, -500, -250, 0, 250, 500, 750, 1000))        # x first, y from the front
        self.assertEqual(self.texts, ["z -4 to 4"])
        self.assertEqual(self.bars, ["z = x+3y", "ARCH84", "reset"])
        self.assertNotIn("CAS84C", sys.modules)

    def test_keys(self):
        self.plot(["x"], 26, 24, 25, 34, 34, 34, 34, 34, 34)
        self.assertEqual(self.drawn[0][2:], (886, 512, 886, 512))           # 30 degrees each
        self.assertEqual(self.drawn[1][2:4], (784, 658))                    # 40
        self.assertEqual(self.drawn[2], self.drawn[0])
        self.assertEqual(self.drawn[3][4:], (784, 658))
        self.assertEqual(self.drawn[-1][4:], (1024, 0))                     # not from below

    def test_enter_turns_by_itself(self):
        self.plot(["x"], 105, 0, 0, 26)
        self.assertEqual(len({d[2:4] for d in self.drawn}), 5)

    def test_only_poles_are_cut(self):
        def shown(f, n=20):
            self.plot(["-n", str(n), f])
            lo, hi = self.texts[-1][2:].split(" to ")
            return float(lo), float(hi)
        for f, top in (("e^(-x^2-y^2)", 1), ("2e^(-2x^2-2y^2)", 2), ("x^2-y^2", 9)):
            self.assertEqual(shown(f)[1], top)
        for f in ("1/(x-0.1)", "1/(y-0.1)", "1/(x^2+y^2)", "1/(xy)", "-1/(x^2+y^2)"):       # (10 to 44 at the pole)
            lo, hi = shown(f, 40)
            self.assertLess(hi - lo, 12, f)

    def test_a_flat_one_a_hole_and_a_pole(self):
        self.plot(["7"])
        self.assertEqual(set(self.z()), {0})
        self.plot(["-n", "4", "sqrt(x)"])
        self.assertEqual(self.z(1)[:5], (-32768, -32768, -1000, self.z(1)[3], 1000))
        self.plot(["-n", "40", "1/x"])
        z = self.z(2)[:41]
        self.assertEqual(z[20], -32768)
        self.assertGreater(z[0] - z[19], 100)       # the far part is not flat

    def test_mistakes(self):
        t = self.sh.term
        t.td = t.ti = None
        self.addCleanup(lambda: (delattr(t, "td"), delattr(t, "ti")))
        r = lambda line: self.said(line)
        self.assertEqual(r("plot3d"), (2, A84QB.USAGE))
        self.assertEqual(r("plot3d x 3 1"), (2, A84QB.USAGE))
        self.assertEqual(r("plot3d x 3 b"), (2, A84QB.USAGE))
        self.assertEqual(r("plot3d x+a"), (1, "plot3d: only x and y, not a"))
        self.assertEqual(r("plot3d 1/0"), (1, "plot3d: divide by zero"))
        self.assertEqual(r("plot3d x+"), (1, "plot3d: something is missing"))
        self.assertEqual(r("plot3d ln(-1-x^2)"), (1, "plot3d: no values there"))

    def said(self, line):
        out = []
        old, self.sh.err = self.sh.err, out.append
        try:
            return A84QB.cmd_plot3d(self.sh, line.split()[1:]), "".join(out)
        finally:
            self.sh.err = old

    def test_as_a_command_without_the_screen(self):
        self.assertIn("plot3d: needs the calculator's screen", run(self.sh, self.t, "plot3d 'x^2-y^2'"))


if __name__ == "__main__":
    unittest.main()
