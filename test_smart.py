#!/usr/bin/env python3
"""Smart notes (A84QA): the answers beside the lines, in `edit` and with `cas -n`."""
import sys
import unittest

import A84EV
import A84QA
from test_arch84 import mk, run
from test_cas import Loader
from A84ED import Editor


class Base(unittest.TestCase):
    def setUp(self):
        L = Loader()
        sys.meta_path.insert(0, L)
        self.addCleanup(sys.meta_path.remove, L)
        import CAS84C
        self.addCleanup(sys.modules.pop, "CAS84C", None)
        self.C = CAS84C
        self.n = A84QA.Note(CAS84C)

    def a(self, *lines):
        return self.n.answers(list(lines))


class Answers(Base):
    def test_names_and_questions(self):
        self.assertEqual(self.a("My garden", "width = 5", "height = 2width", "area = width*height", "area/3 =", "width ="),
                         ["", "", "= 10", "= 50", "= 50/3 ~ 16.666667", "= 5"])

    def test_text_stays_text(self):
        for t in ("due = friday", "a lot of words", "=", "", "= 5", "x^2 = 9 = y", "2 + 2", "buy milk (2)", "call bob =", "slope = d(x^3)"):
            self.assertEqual(self.a(t), [""], t)

    def test_letters_without_a_value(self):
        self.assertEqual(self.a("f = (x+1)^2", "f - 1 =", "x = 3", "f ="), ["= x^2 + 2x + 1", "= x^2 + 2x", "", "= x^2 + 2x + 1"])

    def test_decimals_and_percent(self):
        self.assertEqual(self.a("price = 19.99", "3price =", "price*20% =", "0.1+0.2 ="), ["", "= 59.97", "= 3.998", "= 0.3"])

    def test_a_name_is_a_value_not_letters(self):
        self.assertEqual(self.a("a = 2+1", "b = -a^2", "2a^2 =", "a b ="), ["= 3", "= -9", "= 18", "= -27"])

    def test_the_last_value_counts(self):
        self.assertEqual(self.a("n = 1", "n = n + 1", "n ="), ["", "= 2", "= 2"])

    def test_mistakes(self):
        self.assertEqual(self.a("a = 1/0", "a + 1 =", "9^99999 =", "2+ ="), ["? divide by zero", "", "? power too large", "? something is missing"])

    def test_sums_do_not_grow_without_end(self):
        r = self.a("a = 9^60", "b = a^60", "c = b^60", "c^60 =")
        self.assertTrue(all(len(t) < 4000 for t in r))
        self.assertIn("? too long", r)

    def test_only_what_changed_is_worked_out_again(self):
        done = []
        work = self.n.work
        self.n.work = lambda s: done.append(s) or work(s)
        lines = ["x = 5+0", "y = 7+0", "x^2 =", "y^2 ="]
        self.n.answers(lines)
        self.assertEqual(len(done), 4)
        del done[:]
        lines[0] = "x = 6+0"
        self.assertEqual(self.n.answers(lines)[2], "= 36")
        self.assertEqual([t.strip() for t in done], ["6+0", "(6)^2"])


class Term:
    # as much of the calculator's terminal as `edit` uses
    cols = 32
    rows = 12
    mod = ""
    up = False

    def __init__(self, keys, gfx=True):
        self.keys = list(keys)
        self.seen = []
        if gfx:
            self.td = 1

    def reset(self):
        pass

    def power(self):
        return False

    def paint(self, rows):
        self.seen.append(rows)

    def read_key(self):
        return self.keys.pop(0)

    def translate(self, k):
        return k


class InTheEditor(Base):
    def edit(self, line, keys):
        sh, t = mk()
        sh.vfs.write("/home/evo/a.calc", "x = 5\nx^2 =\n")
        sh.vfs.write("/home/evo/a.txt", "x = 5\nx^2 =\n")
        term = Term(keys)
        sh.term, old = term, sh.term
        try:
            code = A84EV.cmd_edit(sh, line.split())
        finally:
            sh.term = old
        self.assertEqual(code, 0)
        return sh, [["".join([p[0] for p in r]) for r in s] for s in term.seen]

    END = ["clear", "w", "q", "enter"]

    def test_beside_the_line_and_not_in_the_file(self):
        sh, seen = self.edit("/home/evo/a.calc", ["end", "0"] + self.END)
        self.assertEqual(seen[0][1].split(), ["x^2", "=", "=", "25"])
        self.assertEqual(seen[2][1].split(), ["x^2", "=", "=", "2500"])
        self.assertEqual(sh.vfs.read("/home/evo/a.calc"), "x = 50\nx^2 =\n")
        self.assertTrue(all(len(r) <= 32 for s in seen for r in s), seen)
        self.assertNotIn("CAS84C", sys.modules)

    def test_other_files_only_with_c(self):
        self.assertNotIn("25", self.edit("/home/evo/a.txt", self.END)[1][0][1])
        self.assertIn("25", self.edit("-c /home/evo/a.txt", self.END)[1][0][1])

    def test_a_long_answer_is_shown_below(self):
        ed = Editor("a", ["(x+1)^9 ="], 32, 10)
        ed.msg = ""
        t = Term([])
        A84EV.paint(ed, t, self.n)
        rows = ["".join([p[0] for p in r]) for r in t.seen[0]]
        self.assertEqual(rows[0].strip(), "(x+1)^9 =")
        self.assertIn("= x^9 + 9x^8", rows[11])
        self.assertEqual((rows[11].strip()[-2:], len(rows[11])), ("..", 32))


class Printed(Base):
    def test_cas_n(self):
        sh, t = mk()
        run(sh, t, "printf 'tea\\na = 2*3\\na/4 =\\n' > n")
        self.assertEqual(run(sh, t, "cas -n n"), "tea\na = 2*3  = 6\na/4 =  = 1.5\n")
        self.assertIn("cas: nothing: ", run(sh, t, "cas -n nothing"))


if __name__ == "__main__":
    unittest.main()
