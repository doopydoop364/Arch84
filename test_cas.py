#!/usr/bin/env python3
"""cas (A84ZA): the algebra of cas84/core.py as a command of Arch84. The algebra itself: test_cas84.py."""
import os
import sys
import unittest
from unittest import mock

from test_arch84 import mk, run

HERE = os.path.dirname(os.path.abspath(__file__))


class Loader:
    # what the flash build does: cas84/core.py is the module CAS84C
    def find_spec(self, name, path=None, target=None):
        if name == "CAS84C":
            import importlib.util
            return importlib.util.spec_from_file_location(name, os.path.join(HERE, "cas84", "core.py"))


class Cas(unittest.TestCase):
    def setUp(self):
        L = Loader()
        sys.meta_path.insert(0, L)
        self.addCleanup(sys.meta_path.remove, L)
        self.sh, self.t = mk()

    def test_the_app(self):
        # started without a question on the screen: what to do, the expression, the answer
        sys.path.insert(0, os.path.join(HERE, "emu"))
        from emu import CLEAR, DOWN, ENTER, UP, keys_for_text as T
        from test_editor import shell
        for keys, want in (([ENTER] + T("x^2-9=0") + [ENTER, CLEAR, CLEAR], "x = 3"), ([DOWN, ENTER] + T("x^3") + [ENTER, CLEAR, CLEAR], "= 3x^2"),
                           ([DOWN, DOWN, ENTER] + T("x e^x") + [ENTER, CLEAR, CLEAR], "= exp(x)(x - 1)"), ([DOWN] * 3 + [ENTER] + T("x^2,0,1") + [ENTER, CLEAR, CLEAR], "1/3"),
                           ([DOWN] * 4 + [ENTER] + T("sin(x)/x,x,0") + [ENTER, CLEAR, CLEAR], "= 1"), ([ENTER] + T("x+") + [ENTER, CLEAR, CLEAR], "Algebra")):
            sh, t, ti = shell(list(keys), True)
            sh._esink = err = [""]
            seen = []
            real = t.paint
            t.paint = lambda rows: (seen.append("\n".join("".join(x[0] for x in r) for r in rows)), real(rows))
            sh.execute("cas")
            self.assertEqual((sh.status, err, ti.keys), (0, [""], []))
            self.assertIn(want, seen[-2], seen[-2])
        self.assertNotIn("CAS84C", sys.modules)

    def r(self, line):
        return run(self.sh, self.t, line)

    def test_one_question(self):
        self.assertEqual(self.r("cas x^2-9"), "= x^2 - 9\n= (x + 3)(x - 3)\n")
        self.assertIn("x = 2\nx = 3\n", self.r("cas 'x^2-5x+6=0'"))
        self.assertIn("= 3x^2\n", self.r("cas 'd(x^3)'"))
        self.assertNotIn("CAS84C", sys.modules)

    def test_what_starts_with_a_minus_is_a_question(self):
        self.assertIn("= -x\n", self.r("cas -x"))

    def test_steps(self):
        self.assertIn("Quadratic formula:\n", self.r("cas -s '2x^2=x+2'"))
        self.assertNotIn("Quadratic", self.r("cas '2x^2=x+2'"))         # the switch does not stay on

    def test_mistakes(self):
        out = self.r("cas 1/0; echo $?")
        self.assertIn("cas: divide by zero", out)
        self.assertTrue(out.endswith("1\n"), out)

    def test_from_a_pipe(self):
        self.assertEqual(self.r("echo 'd(x^2)' | cas | cat"), "= 2x\n")

    def test_the_prompt(self):
        asked = iter(["d(x^3)", "d(ans)", "", "steps", "x^2=4", "x+", "quit"])
        seen = []

        def ask(prompt):
            seen.append(prompt)
            return next(asked, None)
        self.sh.ask = ask
        out = self.r("cas; echo $?")
        for w in ("= 3x^2\n", "= 6x\n", "steps on\n", "x = 2", "cas: something is missing"):
            self.assertIn(w, out)
        self.assertTrue(out.endswith("0\n"), out)
        self.assertEqual(seen, ["cas> "] * 7)

    def test_without_the_algebra(self):
        sys.meta_path[0].find_spec = lambda *a, **k: None
        self.assertIn("cas: only in the native build", self.r("cas 1+1"))

    def test_pack_not_installed(self):
        import A84FS
        sys.meta_path[0].find_spec = lambda *a, **k: None
        with mock.patch.object(A84FS, "TI", mock.Mock(part=1)):
            self.assertIn("cas is not installed: pacman -S cas", self.r("cas 1+1"))

    def test_manual_not_installed(self):
        with mock.patch.dict(sys.modules, A84M1=None, A84M2=None, A84M3=None):
            self.assertIn("man is not installed: pacman -S man-db", self.r("man ls"))


if __name__ == "__main__":
    unittest.main()
