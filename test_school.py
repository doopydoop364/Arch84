"""The programs of solve, stats and chem: answers known beforehand."""
import random
import re
import unittest
from fractions import Fraction

from test_packages import install
from test_pipes import mk


class SchoolTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "solve", "stats", "chem")

    def r(self, line):
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text

    def test_linear(self):
        self.assertEqual(self.r("solve 2x+3=7"), "2x = 4\nx = 2\n")
        self.assertEqual(self.r("solve '3(x-1) = x/2 + 4'"), "(5/2)x = 7\nx = 14/5 = 2.8\n")
        self.assertEqual(self.r("solve 3x=1"), "3x = 1\nx = 1/3 ~ 0.3333333\n")
        self.assertEqual(self.r("solve 0.5y=2"), "(1/2)y = 2\ny = 4\n")
        self.assertEqual(self.r("solve x=x"), "always true\n")
        self.assertEqual(self.r("solve x=x+1"), "never true\n")

    def test_square(self):
        self.assertEqual(self.r("solve 'x^2-5x+6=0'"),
                         "x^2 - 5x + 6 = 0\nD = b^2 - 4ac = 1\nx = (5 +- 1) / 2\nx = 2\nx = 3\n")
        self.assertIn("x = (1 +- sqrt 5) / 2\nx ~ -0.618034\nx ~ 1.618034\n", self.r("solve 'x^2=x+1'"))
        self.assertIn("x = +-2 sqrt 2\n", self.r("solve 'x^2=8'"))
        self.assertIn("x = 1 +- sqrt 2\n".replace("1 +- sqrt 2", "(1 +- sqrt 2)"), self.r("solve 'x^2-2x-1=0'"))
        self.assertIn("no real solution", self.r("solve 'x^2+1=0'"))
        self.assertEqual(self.r("solve '(x-3)^2=0'").split("\n")[-2:], ["x = 3", ""])
        self.assertIn("only up to x^2", self.r("solve 'x^3=8'"))

    def test_square_random(self):
        rnd = random.Random(84)
        for i in range(60):
            p, q = [Fraction(rnd.randint(-9, 9), rnd.randint(1, 5)) for j in "ab"]
            a = Fraction(rnd.choice([-3, -1, 1, 2, 5]), rnd.choice([1, 2]))
            t = self.r("solve '(%s)(x-(%s))(x-(%s))=0'" % (a, p, q))
            self.assertEqual([Fraction(m) for m in re.findall(r"^x = (-?\d+(?:/\d+)?)(?: [=~].*)?$", t, re.M)], sorted({p, q}), t)

    def test_system(self):
        self.assertEqual(self.r("solve x+y=3 x-y=1").split("so:\n")[1], "x = 2\ny = 1\n")
        self.assertIn("no solution", self.r("solve x+y=1 x+y=2"))
        self.assertIn("many solutions:\nx = -y + 1\n", self.r("solve x+y=1, 2x+2y=2"))
        self.assertIn("so:\nx = 2\ny = 1\n", self.r("printf 'x+y=3\\nx-y=1\\n' | solve"))
        rnd = random.Random(7)
        for i in range(40):
            n = rnd.choice([2, 3])
            want = [Fraction(rnd.randint(-9, 9), rnd.randint(1, 3)) for j in range(n)]
            m = [[rnd.randint(-5, 5) for j in range(n)] for k in range(n)]
            d = m[0][0] * m[1][1] - m[0][1] * m[1][0] if n == 2 else sum(
                m[0][j] * (m[1][(j + 1) % 3] * m[2][(j + 2) % 3] - m[1][(j + 2) % 3] * m[2][(j + 1) % 3]) for j in range(3))
            if d == 0 or any(not any(row) for row in m) or n == 3 and any(sum(map(bool, c)) == 0 for c in zip(*m)):
                continue
            eq = ["%s=%s" % ("+".join("(%d)%s" % (c, x) for c, x in zip(row, "xyz")), sum(c * w for c, w in zip(row, want))) for row in m]
            t = self.r("solve " + " ".join("'" + e + "'" for e in eq))
            got = dict(re.findall(r"^([xyz]) = (-?\d+(?:/\d+)?)(?: [=~].*)?$", t.split("so:\n")[1], re.M))
            self.assertEqual({k: Fraction(v) for k, v in got.items()}, dict(zip("xyz", want)), (eq, t))

    def test_what_is_not_an_equation(self):
        for q, want in (("2x+=3", "unfinished"), ("2x)=3", "unexpected )"), ("1/x=2", "below a /"), ("(x+1=2", "missing )"), ("x/0=1", "divide by zero"),
                        ("x=1=2", "more than one ="), ("xy=1", "several unknowns"), ("x+=", "unfinished")):
            self.assertIn(want, self.r("solve '" + q + "'"), q)
            self.assertEqual(self.r("solve '" + q + "' 2> /dev/null; echo $?"), "1\n")

    def test_stats(self):
        t = self.r("stats 2 4 4 4 5 5 7 9")
        for ln in ("n       8", "mean    5", "Sx      2.13808994", "sigma   2", "Q1      4", "median  4.5", "Q3      6", "max     9"):
            self.assertIn(ln + "\n", t)
        self.assertIn("Q1      1.5\nmedian  3\nQ3      4.5\n", self.r("seq 5 | stats"))
        self.assertIn("median  7\n", self.r("stats 7"))
        self.assertEqual(self.r("stats -l 0,1 1,3 2,5"), "y = 2 x + 1\nslope   2\nat 0    1\nr       1\n")
        self.assertIn("not a number", self.r("stats 1 b"))
        self.assertIn("not points", self.r("stats -l 1 2"))
        self.assertIn("two points", self.r("stats -l 1,2 1,3"))

    def test_element(self):
        self.assertEqual(self.r("element Fe"), "Fe  Iron  number 26\nmass 55.845 g/mol\nperiod 4, group 8\nelectronegativity 1.83\n")
        self.assertEqual(self.r("element fe"), self.r("element 26"))
        self.assertEqual(self.r("element iron"), self.r("element 26"))
        for z, want in ((1, "period 1, group 1"), (2, "period 1, group 18"), (5, "period 2, group 13"), (17, "period 3, group 17"),
                        (30, "period 4, group 12"), (55, "period 6, group 1"), (60, "period 6, lanthanide"), (72, "period 6, group 4"),
                        (79, "period 6, group 11"), (86, "period 6, group 18"), (92, "period 7, actinide"), (118, "period 7, group 18")):
            self.assertIn(want + "\n", self.r("element %d" % z))
        self.assertIn("no such element", self.r("element Xx"))

    def test_molar(self):
        self.assertIn("H2O: 18.015 g/mol\n", self.r("molar H2O"))
        self.assertIn("Ca(OH)2: 74.092 g/mol\n", self.r("molar 'Ca(OH)2'"))
        self.assertIn("C6H12O6: 180.156 g/mol\n", self.r("molar C6H12O6"))
        self.assertIn("CuSO4.5H2O: 249.687 g/mol\n", self.r("molar CuSO4.5H2O"))
        self.assertIn("\n9 g = 0.49958 mol\n", self.r("molar H2O 9g"))
        self.assertIn("\n2 mol = 36.03 g\n", self.r("molar H2O 2mol"))
        for q, want in (("h2o", "capital"), ("Xx2", "no element"), ("'Ca(OH'", "missing )"), ("H2O 5", "an amount")):
            self.assertIn(want, self.r("molar " + q))


if __name__ == "__main__":
    unittest.main()
