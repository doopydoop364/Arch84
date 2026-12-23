"""less and history search on the calculator terminal, driven by keys."""
import sys
import os
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import importlib.util
from test_editor import shell
from A84LE import LineEditor
from A84LS import Text, folded

spec = importlib.util.spec_from_file_location("typetool", os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools", "type.py"))
TT = importlib.util.module_from_spec(spec)
spec.loader.exec_module(TT)


class LessTests(unittest.TestCase):
    def view(self, keys, text, cmd="less f", gfx=False):
        # the screen when the keys run out
        sh, term, ti = shell(TT.plan(keys), gfx)
        sh.vfs.write("/home/evo/f", text)
        sh.vfs.write("/home/evo/g", "other\n")
        frames = []
        real = term.paint
        def paint(rows):
            frames.append(["".join([x[0] for x in r]) if isinstance(r, list) else r for r in rows])
            real(rows)
        term.paint = paint
        self.st = None
        sh.execute(cmd)
        self.st = sh.status
        self.term = term
        return frames[-1] if frames else None

    N = "".join(["line %d\n" % i for i in range(1, 101)])

    def test_scrolling(self):
        h = shell([])[1].rows - 1
        first = lambda keys: self.view(keys, self.N)[0]
        self.assertEqual(first(""), "line 1")
        self.assertEqual(first("{down}{down}{up}"), "line 2")
        self.assertEqual(first(" "), "line %d" % (h + 1))
        self.assertEqual(first(" b"), "line 1")
        self.assertEqual(first("{pgdn}{pgdn}{pgup}"), "line %d" % (h + 1))
        self.assertEqual(first("{up}"), "line 1")
        self.assertEqual(self.view("G", self.N)[h - 1], "line 100")
        self.assertEqual(self.view("G{down}{down} ", self.N)[h - 1], "line 100")
        self.assertIn("(END)", self.view("G", self.N)[h])
        self.assertEqual(first("Gg"), "line 1")

    def test_a_short_text(self):
        for keys in ("", "{down}", " ", "G", "Gg"):
            s = self.view(keys, "a\nb\n")
            self.assertEqual(s[:3], ["a", "b", "~"], keys)
        self.assertEqual(self.view("", "")[0], "~")

    def test_quit_returns_to_the_shell(self):
        for k in ("q", "{clear}"):
            self.view(k, self.N)
            self.assertEqual(self.st, 0)

    def test_search(self):
        first = lambda keys: self.view(keys, self.N)[0]
        self.assertEqual(first("/line 5{enter}"), "line 5")
        self.assertEqual(first("/line 5{enter}n"), "line 50")
        self.assertEqual(first("/line 5{enter}nN"), "line 5")
        self.assertEqual(first("/e [37]1${enter}n"), "line 71")
        self.assertEqual(first("/LINE 2{enter}"), "line 1")          # a capital letter: exact
        self.assertIn("not found", self.view("/zebra{enter}", self.N)[-1])
        self.assertEqual(first(" ?line 2{enter}"), "line 2")
        self.assertIn("Unmatched", self.view("/a({enter}", self.N)[-1])
        self.assertEqual(first("/x{clear}{down}"), "line 2")
        self.assertIn("line 97", self.view("/line 97{enter}", self.N))

    def test_colours_the_match(self):
        self.view("/e 5{enter}", self.N, gfx=True)
        self.assertIn(("e 5", "y"), self.term.prev[0])

    def test_pipe_and_files(self):
        self.assertEqual(self.view("", self.N, "cat f | less")[0], "line 1")
        self.assertEqual(self.view("{right}", self.N, "less f g")[0], "other")
        self.assertEqual(self.view("{right}{left}", self.N, "less f g")[0], "line 1")
        self.assertIsNone(self.view("", self.N, "less nosuch"))
        self.assertEqual(self.st, 1)
        self.assertIsNone(self.view("", self.N, "less"))

    def test_big_text_keeps_a_window(self):
        reads = []
        def lines():
            reads.append(1)
            return iter(["row %d" % i for i in range(5000)])
        t = Text(lines, 30)
        for i in list(range(0, 5000, 7)) + [4999]:
            self.assertEqual(t.row(i), "row %d" % i)
            self.assertLess(len(t.rows), 300)
        self.assertIsNone(t.row(5000))
        self.assertEqual(t.total, 5000)
        self.assertEqual(t.row(4950), "row 4950")
        self.assertEqual(len(reads), 1)
        self.assertEqual(t.row(3), "row 3")
        self.assertEqual(len(reads), 2)

    def test_folds_at_spaces(self):
        self.assertEqual(list(folded("the quick brown fox", 10)), ["the quick", "brown fox"])
        self.assertEqual(list(folded("abcdefghijkl", 5)), ["abcde", "fghij", "kl"])
        self.assertEqual(list(folded("", 5)), [""])


class PacmanAsksTests(unittest.TestCase):
    def run_keys(self, keys, *cmds):
        sh, term, ti = shell(TT.plan(keys))
        v = sh.vfs
        for d in ("/tmp/p", "/tmp/p/usr", "/tmp/p/usr/bin"):
            v.mkdir(d)
        v.write("/tmp/p/usr/bin/hi", "echo hi\n")
        sh.execute("makepkg /tmp/p hi 1.0 test")
        for c in cmds:
            sh.execute(c)
        return sh, "\n".join(term.lines)

    def test_enter_and_y_install_n_does_not(self):
        for keys, there in (("{enter}", True), ("y{enter}", True), ("n{enter}", False), ("{clear}", False), ("", False)):
            sh, out = self.run_keys(keys, "pacman -Sy", "pacman -S hi")
            self.assertEqual(sh.vfs.isfile("/usr/bin/hi"), there, keys)
            self.assertIn("Packages (1): hi-1.0", out)
            self.assertFalse(sh.vfs.isfile("/var/lib/pacman/pacman.lock"))

    def test_noconfirm_and_removing(self):
        sh, out = self.run_keys("n{enter}y{enter}", "pacman -Sy", "pacman -S --noconfirm hi", "pacman -R hi")
        self.assertTrue(sh.vfs.isfile("/usr/bin/hi"))
        sh.execute("pacman -R hi")
        self.assertFalse(sh.vfs.isfile("/usr/bin/hi"))


class HistoryTests(unittest.TestCase):
    def test_search_finds_text_anywhere_and_goes_on_to_older_ones(self):
        ed = LineEditor(["cat notes", "ls /etc", "grep x notes", "pwd"], None)
        for c in "note":
            ed.feed(c)
        ed.feed("search")
        self.assertEqual(ed.buf, "grep x notes")
        ed.feed("search")
        self.assertEqual(ed.buf, "cat notes")
        ed.feed("search")
        self.assertEqual((ed.buf, ed.hint), ("cat notes", "not in the history"))
        ed.feed("x")
        self.assertEqual(ed.buf, "cat notesx")

    def test_up_still_means_begins_with(self):
        ed = LineEditor(["ls a", "echo ls"], None)
        ed.feed("l"); ed.feed("s")
        ed.feed("up")
        self.assertEqual(ed.buf, "ls a")


if __name__ == "__main__":
    unittest.main()
