"""The apps in repo/src (files, notes, todo, calc) driven with key presses."""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "emu"), os.path.join(HERE, "tools")]
from emu import BS, CLEAR, DOWN, ENTER, LEFT, RIGHT, SECOND, UP, keys_for_text as T
from test_editor import shell
from test_packages import install


def play(line, *keys, setup=(), gfx=True):
    # -> (shell, terminal); every frame that was painted is in term.frames
    flat = []
    for k in keys:
        flat += T(k) if isinstance(k, str) else [k]
    sh, term, ti = shell(flat, gfx)
    install(sh, "files", "notes", "calc")
    frames = []
    old = term.paint

    def paint(rows):
        frames.append("\n".join(r if isinstance(r, str) else "".join(x[0] for x in r) for r in rows))
        old(rows)
    term.paint = paint
    term.frames = frames
    for s in setup:
        sh.execute(s)
    sh._esink = sh.errors = [""]
    sh.execute(line)
    sh.flush_out()
    term.left = len(getattr(ti, "keys", ()))
    return sh, term


SETUP = ["mkdir -p d/sub", "echo one > d/a.txt", "echo two > d/b.txt", "cd d"]


class FilesTests(unittest.TestCase):
    def test_looks_around_and_leaves(self):
        for gfx in (True, False):
            sh, t = play("files", DOWN, LEFT, CLEAR, setup=SETUP, gfx=gfx)
            self.assertEqual((sh.status, sh.errors), (0, [""]))
            self.assertIn("/home/evo/d", t.frames[-3 if gfx else 0] + t.frames[0])
            self.assertIn("> sub/", t.frames[0])
            self.assertIn("a.txt", t.frames[0])
            self.assertIn("> a.txt", t.frames[1])
            self.assertIn("> d/", t.frames[2])

    def test_opens_a_folder(self):
        sh, t = play("files", ENTER, CLEAR, setup=SETUP)
        self.assertIn("(nothing here)", t.frames[1])
        self.assertIn("/home/evo/d/sub", t.frames[1])

    def test_copy_rename_delete(self):
        sh, t = play("files", "a", RIGHT, DOWN, ENTER, BS, BS, BS, BS, BS, "c.txt", ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.read("/home/evo/d/c.txt"), "one\n", t.frames[-3:])
        sh, t = play("files", "b", RIGHT, DOWN, DOWN, ENTER, "2", ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "b.txt2", "sub"])
        sh, t = play("files", "b", RIGHT, DOWN, DOWN, DOWN, ENTER, DOWN, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "sub"])
        # "No" is the first answer
        sh, t = play("files", "b", RIGHT, DOWN, DOWN, DOWN, ENTER, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.listdir("/home/evo/d"), ["a.txt", "b.txt", "sub"])

    def test_asks_before_it_replaces(self):
        keys = ["a", RIGHT, DOWN, ENTER, BS, BS, BS, BS, BS, "b.txt", ENTER]
        sh, t = play("files", *keys, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.read("/home/evo/d/b.txt"), "two\n")
        sh, t = play("files", *keys, DOWN, ENTER, CLEAR, setup=SETUP)
        self.assertEqual(sh.vfs.read("/home/evo/d/b.txt"), "one\n")

    def test_not_a_folder_and_a_pipe(self):
        self.assertIn("Not a directory", play("files a.txt", setup=SETUP)[0].errors[0])


class NotesTests(unittest.TestCase):
    def test_todo(self):
        sh, t = play("todo", ENTER, "milk", ENTER, UP, ENTER, CLEAR)
        self.assertEqual(sh.vfs.read("/home/evo/.todo"), "x milk\n", t.frames)
        sh, t = play("todo add buy eggs; todo add x; todo done 2; todo rm 1; todo | cat")
        self.assertEqual(sh.vfs.read("/home/evo/.todo"), "x x\n")
        self.assertIn(" 1 [x] x", "\n".join(t.lines))
        self.assertIn("no number 9", play("todo done 9")[0].errors[0])

    def test_notes(self):
        two = ["mkdir notes", "echo hello > notes/greet", "echo milk > notes/shop"]
        sh, t = play("notes", CLEAR, setup=two)
        self.assertIn("> greet         hello", t.frames[0])
        self.assertIn("+ new note", t.frames[0])
        sh, t = play("notes MILK", CLEAR, setup=two)
        self.assertNotIn("greet", t.frames[0])
        sh, t = play("notes", RIGHT, DOWN, DOWN, ENTER, DOWN, ENTER, CLEAR, setup=two)
        self.assertEqual(sh.vfs.listdir("/home/evo/notes"), ["shop"])
        sh, t = play("notes", RIGHT, DOWN, ENTER, "2", ENTER, CLEAR, setup=two)
        self.assertEqual(sh.vfs.listdir("/home/evo/notes"), ["greet2", "shop"])
        sh, t = play("notes | cat", setup=two)
        self.assertIn("shop: milk", "\n".join(t.lines))


SUMS = r"""
1/3+1/6 | 1/2 = 0.5
2pi | 6.283185307
3(4+5) | 27
5! | 120
2^-3 | 1/8 = 0.125
-2^2 | -4
x=7/2 | x = 7/2 = 3.5
x x | 49/4 = 12.25
sqrt 2 | 1.414213562
sqrt(9/4) | 3/2 = 1.5
deg | angles in degrees
sin(30) | 0.5
cos 90 | 0
200*15% | 30
0.1+0.2 | 3/10 = 0.3
1e3+1 | 1001
2^3^2 | 512
2/3 | 2/3 ~ 0.6666666667
ans*3 | 2
(2+3 | 5
log 1000 | 3
30! | 265252859812191058636308480000000
atan 1 | 45
rad | angles in radians
sin(pi) | 0
floor(-2.5) | -3
round 2.5 | 3
abs(-3/4) | 3/4 = 0.75
1/0 | ! divide by zero
sqrt(-1) | ! not a real number
foo | ! unknown: foo
3+ | ! unfinished
9^9^9 | ! too large
1.5.2 | ! bad number
sin=3 | ! not a name for a variable: sin
2)3 | ! unexpected )
""".strip().split("\n")


class CalcTests(unittest.TestCase):
    def test_sums(self):
        sh, t = play("true")
        for line in SUMS:
            q, want = line.split(" | ")
            sh._sink = out = [""]
            sh._esink = err = [""]
            sh.execute("calc '" + q + "'")
            sh.flush_out()
            got = "".join(out[0]).strip() or "! " + "".join(err[0]).strip().replace("calc: ", "")
            self.assertEqual(got, want, q)

    def test_typed_and_piped(self):
        sh, t = play("calc", "1/4", ENTER, "+1", ENTER, CLEAR)
        text = "\n".join(t.lines)
        self.assertIn("1/4 = 0.25", text)
        self.assertIn("5/4 = 1.25", text)
        self.assertEqual(sh.vfs.read("/home/evo/.calc"), "ans 5 4\n")
        sh, t = play("printf '1+1\\n2^10\\n' | calc | cat")
        self.assertIn("2\n1024", "\n".join(t.lines))


class SmallerTests(unittest.TestCase):
    """tools/mkrepo.py packs programs without comments and spaces"""
    def test_no_part_to_compile_gets_longer(self):
        import A84PY
        import mkrepo
        n = 0
        for d, _, names in os.walk(os.path.join(HERE, "repo/src")):
            for name in names:
                with open(os.path.join(d, name), encoding="utf-8") as f:
                    old = f.read()
                new = mkrepo.smaller(old)
                if new == old:
                    continue
                n += 1
                longest = [max(len(x) for x in A84PY.parts(t.split("\n"))) for t in (new, old)]
                self.assertLess(len(new), len(old), name)
                self.assertLess(longest[0], longest[1], name)
                self.assertLessEqual(max(map(len, new.split("\n"))), 500, name)
        self.assertGreater(n, 20)

    def test_other_files_stay_as_they_are(self):
        import mkrepo
        for t in ("#!/bin/sh\n# a  comment\necho  a\n", "a = 1  # text\n", ""):
            self.assertEqual(mkrepo.smaller(t), t)


if __name__ == "__main__":
    unittest.main()
