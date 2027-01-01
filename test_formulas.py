#!/usr/bin/env python3
"""formulas (repo/src/formulas): the formula sheet that solves for the missing value."""
import math
import os
import random
import sys
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(ROOT, "emu"), os.path.join(ROOT, "tools")]
from emu import BS, CLEAR, DOWN, ENTER, LEFT, UP, keys_for_text as T
import mkrepo
from test_editor import shell
from test_packages import install
from test_pipes import mk

DIR = os.path.join(ROOT, "repo/src/formulas/root/usr")
F = "/home/evo/formulas"


def read(name):
    with open(os.path.join(DIR, name), encoding="utf-8") as f:
        return f.read()


def program():
    # what does the calculating, without the sheet and the screen
    class sh:
        vfs = None
        resolve = str
    s = read("bin/formulas")
    m = {"sh": sh, "argv": []}
    exec(s[:s.index("# ---- the sheet")], m)
    return m


class SolveTests(unittest.TestCase):
    def setUp(self):
        self.m = program()

    def find(self, f, V, rad=False):
        # -> the answers for the one letter that is not in V. (Not as keywords: tools/bundle.py keeps every name that is one
        # somewhere, and all packages would come out longer)
        x, a, say = self.m["Formula"](f, rad, {}).find(V)
        return a

    def near(self, a, b):
        self.assertEqual(len(a), len(b), (a, b))
        for x, y in zip(a, b):
            self.assertAlmostEqual(x / y if y else x + 1, 1, 9, (a, b))

    def test_against_the_way_by_hand(self):
        r = math.sqrt
        rad = math.pi / 180
        for f, V, want in (
                ("E = m*v^2/2", {"E": 50, "m": 2}, [r(50), -r(50)]),
                ("T = 2*pi*sqrt(L/g)", {"T": 1.5, "g": 9.81}, [9.81 * (1.5 / 2 / math.pi) ** 2]),
                ("d = v*t+a*t^2/2", {"d": 5, "v": 15, "a": -9.81}, [(15 - r(225 - 98.1)) / 9.81, (15 + r(225 - 98.1)) / 9.81]),
                ("d = v^2*sin(2*q)/g", {"d": 30, "v": 20, "g": 9.81}, [math.asin(294.3 / 400) / rad / 2, 90 - math.asin(294.3 / 400) / rad / 2]),
                ("1/R = 1/a+1/b", {"R": 50, "b": 80}, [1 / (1 / 50 - 1 / 80)]),
                ("F = G*m*M/r^2", {"F": 1.98e20, "G": 6.674e-11, "m": 5.972e24, "M": 7.35e22}, [r(6.674e-11 * 5.972e24 * 7.35e22 / 1.98e20), -r(6.674e-11 * 5.972e24 * 7.35e22 / 1.98e20)]),
                ("P*V = n*R*T", {"P": 101.325, "n": 1, "R": 8.314, "T": 273.15}, [8.314 * 273.15 / 101.325]),
                ("pH = -log(H)", {"pH": 7.4}, [10 ** -7.4]),
                ("c^2 = a^2+b^2-2*a*b*cos(C)", {"a": 3, "b": 4, "c": 5}, [90]),
                ("c^2 = a^2+b^2-2*a*b*cos(C)", {"b": 4, "c": 5, "C": 60}, [2 + r(13), 2 - r(13)]),
                ("K = x^2/((a-x)*(b-x))", {"K": 0.5, "a": 1, "b": 2}, [r(4.25) - 1.5, -1.5 - r(4.25)]),
                ("V = 4/3*pi*r^3", {"V": 100}, [(75 / math.pi) ** (1 / 3)]),
                ("A = P*(1+r/n)^(n*t)", {"A": 200, "P": 100, "r": .05, "n": 12}, [math.log(2) / 12 / math.log(1 + .05 / 12)]),
                ("A = P*e^(k*t)", {"A": 50, "P": 100, "t": 5730}, [-math.log(2) / 5730]),
                ("L = l*sqrt(1-v^2/c^2)", {"L": .6, "l": 1, "c": 3e8}, [2.4e8, -2.4e8]),
                ("y = x^3-6*x^2+11*x", {"y": 6}, [1, 2, 3]),
                ("y = abs(x-1)", {"y": 3}, [4, -2]),
                ("F = k*x", {"F": 0, "k": 3}, [0]),
                ("0 = a+b", {"a": 0.1 + 0.2}, [-0.3]),
                ("x^3 = y", {"y": -27}, [-3]), ("x^(1/3) = y", {"y": 3}, [27]), ("2^x = y", {"y": 8}, [3]), ("x+sqrt(x) = y", {"y": 6}, [4])):
            self.near(self.find(f, V), want)

    def test_nothing_fits(self):
        for f, V in (("E = m*v^2/2", {"E": -50, "m": 2}), ("d = sin(q)", {"d": 1.2}), ("V = I*R", {"V": 12, "I": 0}), ("y = sqrt(x)", {"y": -1}), ("y = e^(x)", {"y": 0}),
                     ("x^2+x = y", {"y": -1}), ("1/x = y", {"y": 0})):
            self.assertEqual(self.find(f, V), [], f)
        for f, V in (("V = I*R", {"V": 0, "I": 0}), ("x-x = y", {"y": 0})):
            self.assertEqual(self.m["Formula"](f, False, {}).find(V)[2], "Any number fits.")

    def test_angles(self):
        self.near(self.find("y = sin(q)", {"y": .5}), [30, 150])
        self.near(self.find("y = sin(q)", {"y": .5}, True), [math.pi / 6, math.pi * 5 / 6])
        self.near(self.find("y = cos(q)", {"y": -.5}), [120])
        self.near(self.find("y = tan(q)", {"y": 1}), [45])
        self.assertEqual(self.find("y = cos(q)", {"q": 90.0}), [0])
        self.assertEqual(self.find("y = tan(q)", {"q": 90.0}), [])
        E = self.find("M = E-e*sin(E)", {"M": 1.0, "e": .5}, True)
        self.assertEqual(len(E), 1)
        self.assertAlmostEqual(E[0] - .5 * math.sin(E[0]), 1)

    def test_every_example_for_every_letter(self):
        # numbers for all letters but the first, that one is calculated: then each of them has to come out when it is left out
        rnd = random.Random(84)
        n = 0
        for s in read("share/formulas/example").split("\n"):
            w, z, s = s.partition(":")
            if w[:1] == "#" or not s.strip():
                continue
            f = self.m["Formula"](s.strip(), False, {"g": (9.81, "m/s^2")})
            f.above = {}
            for i in range(20):
                V = dict((x, rnd.uniform(2, 80) if x in ("angle", "A", "B", "C") else 10 ** rnd.uniform(-2, 3)) for x in f.names[1:])
                x, a, say = f.find(V)
                self.assertEqual(x, f.names[0])
                if not a:
                    continue
                V[x] = a[0]
                for x in f.names:
                    y, a, say = f.find(dict((k, V[k]) for k in V if k != x))
                    self.assertEqual(y, x)
                    # (180 - B has the same sine)
                    self.assertTrue([1 for r in a if abs(r - V[x]) <= 1e-5 * abs(V[x])] or "sin(" in s and [1 for r in a if abs(180 - r - V[x]) < 1e-3 or abs(90 - r - V[x]) < 1e-3], (s, x, V, a))
                    n += 1
        self.assertGreater(n, 2500)

    def test_a_change_of_temperature(self):
        # 5 C more is 5 K more, but 5 C itself is 278.15 K
        for n in ("dT", "DT", "deltaT", "\u0394T", "dTa"):
            self.assertTrue(self.m["change_of"](n), n)
        for n in ("T", "T1", "d", "dt", "D", "delta", "Td", "dew"):
            self.assertFalse(self.m["change_of"](n), n)

    def test_how_it_is_read(self):
        F, Bad = self.m["Formula"], self.m["Bad"]
        for f, names in (("vf = v0+a t", "vf v0 a t"), ("E = 1/2 m v^2", "E m v"), ("A = 2(l+w)", "A l w"), ("F = e*E", "F e E"), ("A = P*e^(r*t)", "A P r t"),
                         ("b^2 = a^2(1-e^2)", "b a e"), ("C = 2 pi r", "C r"), ("E = m\u00b7v\u00b2/2", "E m v"), ("x = -y", "x y")):
            self.assertEqual(F(f, False, {}).names, names.split(), f)
        self.assertEqual(self.find("E = 1/2 m v^2", {"m": 2, "v": 3}), [9])
        self.assertEqual(self.find("y = -x^2", {"x": 3}), [-9])
        self.assertEqual(self.find("y = 2^3^2+0*x", {"x": 1}), [512])
        for f, why in (("E = m*", "something is missing"), ("E", "a formula has one ="), ("a = b = c", "a formula has one ="), ("a = (b", ") is missing"), ("a = b)", "unexpected )"),
                       ("a = sin b", "sin needs ( )"), ("a = 1.2.3 b", "not a number: 1.2.3"), ("1 = 2", "no letter in it"), ("a = b, c in m", "what is this: c in m"),
                       ("a = b, hello", "what is this: hello"), ("a = b, b > x", "a number goes here: b > x"), ("a = b $ c", "unexpected $")):
            with self.assertRaises(Bad) as e:
                F(f, False, {})
            self.assertEqual(str(e.exception), why, f)


class Prompt(unittest.TestCase):
    packed = False

    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "formulas", "units")
        if self.packed:
            self.sh.vfs.write("/usr/bin/formulas", mkrepo.smaller(read("bin/formulas")))

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text.replace("E:", "")

    def sheet(self, *lines):
        self.sh.vfs.write(F, "\n".join(lines) + "\n")

    def test_the_first_time(self):
        self.assertEqual(self.r("formulas kinetic E=50 m=2; echo $?"), "formulas: you have no ~/formulas yet. formulas -n makes one with examples\n1\n")
        self.assertIn("~/formulas has examples now", self.r("formulas -n"))
        self.assertEqual(self.r("cat formulas"), read("share/formulas/example"))
        self.sheet("a = b")
        self.assertIn("is there already", self.r("formulas -n"))
        self.assertEqual(self.sh.vfs.read(F), "a = b\n")
        self.sheet("")
        self.assertEqual(self.r("formulas | cat; formulas x=1"), "formulas: ~/formulas has no formula yet\nformulas: no formula with x\n")

    def test_examples(self):
        self.r("formulas -n")
        for line, out in (("kinetic E=50 m=2", "E = m*v^2/2\nv = 7.071068 m/s\nor -7.071068 m/s\n"), ("kinetic e=50 m=2", "E = m*v^2/2\nv = 7.071068 m/s\nor -7.071068 m/s\n"),
                          ("kinetic v='72 km/h' m='1500 g'", "E = m*v^2/2\nE = 300 J\n"), ("right a=3 c=5", "a^2+b^2 = c^2\nb = 4\n"),
                          ("ideal P='1 atm' n=1 T='0 C'", "P*V = n*R*T\nV = 22.41272 L\n"), ("heat m=10 c=4.18 dT='5 C'", "Q = m*c*dT\nQ = 209 J\n"), ("two resistors R=100 R1=50", "1/R = 1/R1+1/R2\nformulas: No R2 > 0 fits: -100\n"),
                          ("compound A=2000 P=1000 r=0.05 t=10", "A = P*(1+r/n)^(n*t)\nformulas: No n > 0 fits: -0.1\n"), ("compound A=2000 P=1000 r=0.05 n=12", "A = P*(1+r/n)^(n*t)\nt = 13.8918\n"),
                          ("heat m=10 c=4.18 dT='5 K'", "Q = m*c*dT\nQ = 209 J\n"), ("gas before P1=100 V1=2 T1='27 C' P2=200 V2=1", "P1*V1/T1 = P2*V2/T2\nT2 = 300.15 K\n"), ("weight W=98.1", "W = m*g\nm = 10 kg\n"), ("weight W=16.2 m=10", "W = m*g\ng = 1.62 m/s^2\n"),
                          ("weight W=16.2 g=1.62", "W = m*g\nm = 10 kg\n"), ("weight W=20 m=2 g=?", "W = m*g\ng = 10 m/s^2\n"), ("weight W=19.62 m=2 g=9.81", "W = m*g\ng = 9.81 m/s^2\n"),
                          ("right a=3 b=4 c=5", "a^2+b^2 = c^2\nIt fits.\n"), ("right a=3 b=4 c=6", "a^2+b^2 = c^2\nformulas: These do not fit together.\n"),
                          ("kinetic E=50", "E = m*v^2/2\nformulas: still missing: m, v\n"), ("kinetic E=-1 m=2", "E = m*v^2/2\nformulas: No v fits these numbers.\n"),
                          ("kinetic v='3 kg' m=1", "formulas: 3 kg is not in m/s\n"), ("slope m='3 kg'", "formulas: the sheet has no unit for m\n"),
                          ("kinetic v=1,5 m=1", "formulas: unexpected ,\n"), ("kinetic v= m=1", "formulas: something is missing\n"), ("kinetic q=3", "formulas: no formula with kinetic q\n"),
                          ("distance after v0=15 a=-9.81 d=5", "d = v0*t+a*t^2/2\nt = 0.380735 s\nor 2.677369 s\n"), ("energy m=2 v=3", "E = m*v^2/2\nE = 9 J\n"),
                          ("gravity F=1 m1=5.972e24 m2=1000", "F = 6.674e-11*m1*m2/r^2\nr = 6.31325e8 m\n")):
            self.assertEqual(self.r("formulas " + line), out, line)
        self.assertEqual(self.r("formulas kinetic E=-1 m=2 2> e; echo $?; formulas kinetic E=2 m=1 > e; echo $?; formulas -x 2> e; echo $?"), "E = m*v^2/2\n1\n0\n2\n")
        self.assertEqual(self.r("formulas m=2 v=3"), "formulas: which one?\n  momentum: p = m*v\n  kinetic energy: E = m*v^2/2\n  density: D = m/V\n")

    def test_finding(self):
        self.r("formulas -n")
        self.assertEqual(self.r("formulas | wc -l"), "40\n")
        self.assertEqual(self.r("formulas ENERGY"), "kinetic energy: E = m*v^2/2\nheight energy: E = m*g*h\n")
        self.assertEqual(self.r("formulas law cos"), "law of cosines: c^2 = a^2+b^2-2*a*b*cos(C)\n")
        self.assertEqual(self.r("formulas motion | head -n 1"), "speed: v = d/t\n")         # a heading
        self.assertEqual(self.r("formulas nosuch; echo $?"), "formulas: no formula with nosuch\n1\n")

    def test_the_sheet(self):
        self.sheet("# mine", "one: x = 2*q", "", "c = 5 in m", "E = m*v^2: energy", "two: y = c+q, q > 0", "three: z = c*q, c = 7", "bad: w = (", "rad", "turn: k = sin(j)", "deg", "back: k = sin(j)", "Head:", "a = b", "four: 2 r = d")
        self.assertEqual(self.r("formulas"), "one: x = 2*q\nenergy: E = m*v^2\ntwo: y = c+q\nthree: z = c*q\nbad: w = (\nturn: k = sin(j)\nback: k = sin(j)\na = b\nfour: 2 r = d\n")
        for line, out in (("two y=6", "q = 1\n"), ("two y=4", "formulas: No q > 0 fits: -1\n"), ("three z=14", "q = 2\n"), ("turn k=0.5", "j = 0.5235988\nor 2.617994\n"), ("back k=0.5", "j = 30\nor 150\n"),
                          ("four d=3", "r = 1.5\n"), ("head a=3", "b = 3\n")):
            self.assertEqual(self.r("formulas " + line).split("\n", 1)[1], out, line)
        self.assertEqual(self.r("formulas bad w=1"), "formulas: bad: w = (: something is missing\n")
        self.assertEqual(self.r("formulas two y=11 q=1"), "y = c+q\nc = 10 m\n")            # what the sheet knows gives way


class Packed(Prompt):
    # the same with the program as mkrepo.py makes it smaller
    packed = True


class ScreenTests(unittest.TestCase):
    def play(self, line, *keys, sheet=None):
        flat = []
        for k in keys:
            flat += T(k) if isinstance(k, str) else [k]
        self.sh, t, ti = shell(flat, True)
        install(self.sh, "formulas", "units")
        if sheet is not None:
            self.sh.vfs.write(F, sheet)
        self.sh._esink = err = [""]
        pages = []
        real = t.paint
        t.paint = lambda rows: (pages.append("\n".join("".join(x[0] for x in r).rstrip() for r in rows)), real(rows))
        self.sh.execute(line)
        self.sh.flush_out()
        self.assertEqual((self.sh.status, err, ti.keys), (0, [""], []))
        return [p for i, p in enumerate(pages) if p != pages[i - 1] or not i]

    def test_the_first_time(self):
        p = self.play("formulas", ENTER, CLEAR)
        self.assertIn("You have no sheet yet", p[0])
        self.assertIn("  Motion\n> speed: v = d/t\n", p[-1])
        self.assertEqual(self.sh.vfs.read(F), read("share/formulas/example"))
        self.play("formulas", DOWN, ENTER, CLEAR)
        self.assertEqual(self.sh.vfs.read(F), "")
        self.play("formulas", CLEAR)
        self.assertFalse(self.sh.vfs.exists(F))

    def test_a_formula(self):
        S = read("share/formulas/example")
        p = self.play("formulas kinetic", "50", ENTER, "2", ENTER, CLEAR, sheet=S)
        self.assertIn("kinetic energy\n  E = m*v^2/2\n> E = ?  in J\n  m = ?  in kg\n  v = ?  in m/s\n", p[0])
        self.assertIn("E = 50 J\n> m = ?  in kg\n", p[3])
        self.assertIn("  E = 50 J\n> m = 2 kg\n  v = 7.071068 m/s\n  or -7.071068 m/s\n", p[-1])
        # another number, a unit, and one cleared again
        p = self.play("formulas kinetic", DOWN, DOWN, ENTER, "72 km/h", ENTER, DOWN, "2", ENTER, LEFT, CLEAR, sheet=S)
        self.assertIn("  E = 400 J\n> m = 2 kg\n  v = 20 m/s\n", p[-2])
        self.assertIn("  E = ?  in J\n> m = ?  in kg\n  v = 20 m/s\n", p[-1])
        # what is wrong is said, and can be corrected
        p = self.play("formulas kinetic", "3 x", ENTER, BS, BS, ENTER, CLEAR, sheet=S)
        self.assertTrue([1 for x in p if "3 x is not in J" in x or "unknown unit: x" in x], p[-6:])
        self.assertIn("E = 3 J", p[-1])
        p = self.play("formulas kinetic", ".5", ENTER, "-1", ENTER, CLEAR, sheet=S)
        self.assertIn("No v fits these numbers.", p[-1])

    def test_the_constant_is_there(self):
        p = self.play("formulas weight", "98.1", ENTER, CLEAR, sheet=read("share/formulas/example"))
        self.assertIn("  g = 9.81 m/s^2", p[0])
        self.assertIn("  m = 10 kg\n", p[-1])

    def test_find_add_and_change(self):
        S = "one: a = b\ntwo: c = d\n"
        p = self.play("formulas", "/", "two", ENTER, CLEAR, CLEAR, sheet=S)
        self.assertIn("Formulas: two\n", p[-2])
        self.assertNotIn("one", p[-2])
        self.assertIn("one: a = b", p[-1])
        # a new one, first with a mistake
        self.play("formulas", UP, UP, ENTER, "x=2(y", ENTER, ")", ENTER, CLEAR, sheet=S)
        self.assertEqual(self.sh.vfs.read(F), S + "x=2(y)\n")
        # ENTER on the formula itself changes its line
        self.play("formulas one", UP, ENTER, "+1", ENTER, sheet=S)
        self.assertEqual(self.sh.vfs.read(F), "one: a = b+1\ntwo: c = d\n")

    def test_a_line_with_a_mistake(self):
        p = self.play("formulas", UP, UP, UP, ENTER, ")", ENTER, CLEAR, sheet="one: a = b\ntwo: c = (d\n")
        self.assertIn("two: c = (d)", p[-1])
        self.assertEqual(self.sh.vfs.read(F), "one: a = b\ntwo: c = (d)\n")


if __name__ == "__main__":
    unittest.main()
