"""CAS84 (cas84/), the algebra program for the Python App. python3 test_cas84.py"""
import os
import random
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def source(*names):
    out = ""
    for n in names:
        with open(os.path.join(HERE, "cas84", n + ".py")) as f:
            out += f.read()
    return out


C = types.SimpleNamespace()
exec(compile(source("core"), "core.py", "exec"), C.__dict__)


class AnswerTests(unittest.TestCase):
    KNOWN = {
        "x^2-5x+6=0": ["x = 2", "x = 3"],
        "x^3-6x^2+11x-6=0": ["x = 1", "x = 2", "x = 3"],
        "1/x+1/(x+1)=1": ["x = (sqrt(5) + 1)/2 ~ 1.618034"],
        "sqrt(x+3)=x+1": ["x = 1"],
        "x^2+2x+5=0": ["no real solution", "x = -1 +- 2i"],
        "2^x=8": ["x = ln(8)/ln(2) ~ 3"],
        "x+y=3,x-y=1": ["x = 2", "y = 1"],
        "v=pi r^2 h, r": ["r = sqrt(pi hv)/(pi h)"],
        "x^2-9": ["= (x + 3)(x - 3)"],
        "sqrt(8)+1/sqrt(2)": ["= 5sqrt(2)/2 ~ 3.5355339"],
        "d(x^3)": ["= 3x^2"],
        "int(x^2,0,3)": ["= 9"],
        "int(ln(x))": ["= x ln(x) - x"],
        "int(e^(-x^2),0,1)": ["~ 0.74682413"],
        "lim(sin(x)/x,x,0)": ["= 1"],
        "lim((1+1/x)^x,x,inf)": ["~ 2.71828"],
        "sum(k^2,k,1,10)": ["= 385"],
        "x^2<4": ["-2 < x < 2"],
        "(x-1)/(x+2)>=0": ["x < -2", "or x >= 1"],
        "x=x": ["always true"],
        "sin(x)=1/2": ["x = pi/6 ~ 0.52359878", "x = 5pi/6 ~ 2.6179939"],
        "x e^(-x)=0": ["x = 0"],
        "det([1,2;3,4])": ["= -2"],
        "inv([1,2;3,4])": ["[ -2,  1 ]", "[ 3/2,  -1/2 ]"],
        "[1,2;3,4]*[5;6]": ["[ 17 ]", "[ 39 ]"],
        "inv([1,2;2,4])": ["? no inverse: det is 0"],
        "tangent(x^2,3)": ["y = 6x - 9"],
        "taylor(sin(x),0,5)": ["= x - x^3/6 + x^5/120"],
        "study(x^3-3x)": ["max (-1, 2)", "min (1, -2)", "inflection (0, 0)"],
        "prime(360)": ["2^3 * 3^2 * 5"],
        "lcm(12,18)": ["= 36"],
        "1/0": ["? divide by zero"],
        "x+": ["? something is missing"],
    }

    def test_known_answers(self):
        for steps in (False, True):
            C.STEPS[0] = steps
            for q in self.KNOWN:
                got = C.answer(q)
                for want in self.KNOWN[q]:
                    self.assertIn(want, got, q)
        C.STEPS[0] = False

    def test_steps(self):
        C.STEPS[0] = True
        try:
            got = [t[1:] for t in C.answer("2x^2=x+2") if t[0] in "\2\3"]
            self.assertIn("Quadratic formula:", got)
            self.assertIn("a = 2, b = -1, c = -2", got)
            self.assertIn("b^2 - 4ac = 1 + 16 = 17", got)
            self.assertTrue([t for t in C.answer("d(x^2 sin(3x))") if "Product" in t])
            self.assertTrue([t for t in C.answer("int(x e^x)") if "parts" in t])
        finally:
            C.STEPS[0] = False
        self.assertFalse([t for t in C.answer("2x^2=x+2") if t[0] in "\2\3"])

    def test_what_is_shown_reads_back_the_same(self):
        # a sin(b) is not asin(b), l n is not ln
        R = random.Random(1)
        L = "abcdglnopqrstuvxyz"
        at = {c: .3 + .07 * i for i, c in enumerate(L)}
        for k in range(600):
            def piece():
                q = R.random()
                return "%s(%s)" % (R.choice(("sin", "cos", "ln", "exp", "sqrt", "atan", "abs")), R.choice(L)) if q < .4 else \
                    "pi" if q < .5 else "(%s+%s)" % (R.choice(L), R.choice(L)) if q < .6 else R.choice(L)
            s = "*".join(["3"] + [piece() for i in range(R.randint(1, 4))]) + "/" + R.choice(L)
            C.FUN.clear()
            v = C.read(s)
            for how in (C.show, C.factored):
                self.assertAlmostEqual(C.value(C.read(how(v)), at), C.value(v, at), 6, s)

    def test_against_sympy(self):
        try:
            import sympy as S
        except ImportError:
            self.skipTest("no sympy")
        R = random.Random(2)
        x = S.Symbol("x")

        def poly(d):
            return "+".join("(%d)*x**%d" % (R.randint(-6, 6), i) for i in range(d + 1))
        for k in range(25):
            s = R.choice(("(%s)*(%s)" % (poly(2), poly(2)), "(%s)/(x**2+3)" % poly(3), "(%s)*sin(2*x+1)" % poly(2), "exp(x)*cos(3*x)"))
            C.FUN.clear()
            a, e = C.read(s), S.sympify(s)
            for mine, true in ((a, e), (C.diff(a, "x"), S.diff(e, x)), (C.diff(C.integral(a, "x"), "x"), e)):
                for p in (.37, 1.3, -.83):
                    w = float(true.evalf(subs={x: p}))
                    self.assertLess(abs(C.value(mine, {"x": p}) - w), 1e-6 * (1 + abs(w)), s)


class ScreenTests(unittest.TestCase):
    def app(self, keys=()):
        D = types.ModuleType("ti_draw")
        self.texts = []
        test = self

        def fill(x, y, w, h):
            test.assertTrue(w > 1 and h > 1 and x >= -1 and y >= -1 and x + w <= 320 and y + h <= 240, (x, y, w, h))
            test.assertTrue(all(isinstance(v, int) for v in (x, y, w, h)))
        self.screen = {}

        def paint(x, y, w, h):
            fill(x, y, w, h)            # the calculator leaves out the first row and column
            for j in range(y + 1, y + h):
                for i in range(x + 1, x + w, 40):
                    test.screen[i // 40, j] = 1
        D.fill_rect = paint
        D.set_color = lambda r, g, b: None
        D.draw_text = lambda x, y, t: self.texts.append(t)
        T = types.ModuleType("ti_system")
        q = list(keys)
        T.get_key = lambda n: q.pop(0) if q else 45
        T.disp_clr = lambda: None
        old = {n: sys.modules.get(n) for n in ("ti_draw", "ti_system")}
        sys.modules.update({"ti_draw": D, "ti_system": T})
        try:
            G = {"__name__": "cas"}
            exec(compile(source("core", "ui"), "cas", "exec"), G)
        finally:
            for n in old:
                if old[n] is None:
                    del sys.modules[n]
                else:
                    sys.modules[n] = old[n]
        self.G = G
        return G["App"]()

    def test_typed_with_the_keys(self):
        app = self.app([32, 61, 75, 74, 105])       # x ^2 - 9 enter
        app.run()
        self.assertEqual(app.old, ["x^2-9"])

    def test_any_keys_draw_inside_the_screen(self):
        codes = [k for k in self.app().run.__globals__["KEYS"]] + [21, 31, 23, 24, 25, 26, 34, 105, 105, 22, 11, 12, 13, 14, 15]
        for seed in range(12):
            R = random.Random(seed)
            app = self.app([R.choice(codes) for i in range(400)])
            app.run()

    def test_the_key_of_the_bridge_changes_nothing(self):
        # tools/a84bridge.py presses stat (33) to keep the calculator awake: also after 2nd, in a menu and in help
        app = self.app([32, 33, 21, 33, 61, 33, 11, 33, 92, 33, 74, 33, 15, 33, 92, 33, 45, 33, 105])
        app.run()
        self.assertEqual(app.old, ["xsqrt(=9"])
        # the bridge knows the screen by these colours
        sys.path.insert(0, os.path.join(HERE, "tools"))
        try:
            import a84bridge
        finally:
            sys.path.pop(0)
        short = tuple((r >> 3) << 11 | (g >> 2) << 5 | b >> 3 for r, g, b in (self.G["BAR"], self.G["BACK"]))
        self.assertEqual(short, a84bridge.CAS84_COLOURS)

    def test_no_row_keeps_what_was_there(self):
        app = self.app([45])
        app.bar()
        app.paint()
        rows = {j for i, j in self.screen}
        self.assertEqual(set(range(210)) - rows, set())
        self.assertIn((0, 0), self.screen)

    def test_help_and_menus_fit_the_screen(self):
        self.app()
        self.assertLessEqual(len(self.G["HELP"]), 13)
        self.assertLessEqual(max(map(len, self.G["HELP"])), 31)
        for name, items in self.G["MENUS"]:
            self.assertLessEqual(max([len(t) for t, w in items or (("", ""),)]), 28)

    def test_clear_asks_once_before_the_end(self):
        app = self.app()
        app.paint()
        app.s, app.at = "x", 1
        self.assertTrue(app.key(45))
        self.assertEqual(app.s, "")
        self.assertTrue(app.key(45))
        self.assertIn("clear again: end", self.texts)
        self.assertTrue(app.key(32))
        self.assertTrue(app.key(45) and app.key(45))
        self.assertFalse(app.key(45))
        app = self.app()
        app.paint()
        app.key(21)
        self.assertFalse(app.key(22))

    def test_scrolling_stops_at_both_ends(self):
        app = self.app()
        for i in range(8):
            app.s = "x+%d" % i
            app.enter()
        app.paint()
        tops = []
        for i in range(12):
            app.key(21)
            app.key(25)
            tops.append(app.off)
        self.assertEqual(tops[-1], tops[-2])
        self.assertGreater(tops[-1], 0)
        for i in range(12):
            app.key(21)
            app.key(34)
        self.assertEqual(app.off, 0)

    def test_the_built_program_runs(self):
        sys.path.insert(0, os.path.join(HERE, "cas84"))
        try:
            import build
            t = {}
            exec(compile(build.program(), "CAS84D", "exec"), t)
        finally:
            sys.path.pop(0)
        self.app()
        g = {}
        parts = t["_T"][1:]
        with_mods = {"ti_draw": types.ModuleType("ti_draw"), "ti_system": types.ModuleType("ti_system")}
        sys.modules.update(with_mods)
        try:
            for p in reversed(parts):
                exec(p, g)
        finally:
            for n in with_mods:
                del sys.modules[n]
        self.assertIn("App", g)
        self.assertLess(len(build.STARTER), 600)


if __name__ == "__main__":
    unittest.main()
