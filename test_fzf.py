"""fzf and fh (repo/src/fzf): what fits and what comes first, against the real fzf; and picking with keys."""
import os
import shutil
import subprocess
import unittest

from test_apps import BS, CLEAR, DOWN, ENTER, RIGHT, UP
from emu import keys_for_text
from test_editor import shell
from test_packages import install
from test_pipes import mk

HERE = os.path.dirname(os.path.abspath(__file__))
K = {c: keys_for_text(c)[-1:] if c.isalpha() else keys_for_text(c) for c in "abcdefghijklmnopqrstuvwxyz1234567890 .!'^"}
FILES = "docs/notes.txt docs/Notes-old.txt src/main.c src/makefile README.md homework/math/page12.txt homework/english.txt music.txt a b/a.py b/ab.py".split()


def keys(*a):
    # letters without ALPHA: fzf switches the lock on
    out = []
    for x in a:
        out += [x] if isinstance(x, int) else sum([K[c] for c in x], [])
    return out


class FzfTests(unittest.TestCase):
    def pick(self, line, *a, setup=(), first=""):
        # first: typed at the prompt before, with ALPHA
        sh, t, ti = shell(keys(*a), True)
        install(sh, "fzf")
        for s in setup:
            sh.execute(s)
        self.pages = []
        real = t.paint

        def paint(rows):
            self.pages.append("\n".join("".join(x[0] for x in r).rstrip() for r in rows))
            return real(rows)
        t.paint = paint
        t.lines = ["before"]
        sh.execute(line)
        sh.flush_out()
        self.assertEqual(ti.keys, [])
        self.assertEqual(t.mod, "")
        return sh, "\n".join(x if isinstance(x, str) else "".join(y[0] for y in x) for x in t.lines)

    @unittest.skipUnless(shutil.which("fzf"), "the real fzf is not here")
    def test_the_same_lines_as_the_real_one(self):
        sh, t = mk()
        install(sh, "fzf")
        with open(os.path.join(HERE, "docs/manpages.txt"), encoding="utf-8") as f:
            words = sorted({w for w in f.read().split() if w.isascii() and len(w) > 2 and "\x1b" not in w})[::7]
        lists = {"files": FILES, "words": words}
        for name in lists:
            sh.vfs.write("/tmp/" + name, "\n".join(lists[name]) + "\n")
            for q in ("a", "nt", "txt", "home txt", "mk", "M", "No", "'math", "^src", ".txt$", "!txt", "^src !main", "ab", "le e", "zzzz", "no$", "^a", "o t", "ma"):
                want = subprocess.run(["fzf", "-f", q], input="\n".join(lists[name]) + "\n", capture_output=True, text=True, env={"PATH": os.environ["PATH"], "HOME": "/nonexistent"}).stdout.split("\n")
                t.text = ""
                sh.execute("fzf -f " + '"' + q.replace("$", "\\$") + '" < /tmp/' + name)
                got = t.text.split("\n")
                self.assertEqual(sorted(got), sorted(want), (name, q))
                if len(want) > 1 and name == "files":
                    self.assertEqual(got[0], want[0], (name, q))

    def test_pick(self):
        l = "printf 'one\\ntwo\\nthree\\n' | fzf"
        self.assertEqual(self.pick(l, ENTER)[1], "before\none")
        self.assertEqual(self.pick(l, DOWN, ENTER)[1], "before\ntwo")
        self.assertEqual(self.pick(l, UP, ENTER)[1], "before\nthree")
        self.assertEqual(self.pick(l, "th", ENTER)[1], "before\nthree")
        self.assertEqual(self.pages[0], "> _\n> one\n  two\n  three\n\n\n\n\n\n\n3/3"[:len(self.pages[0])])
        self.assertIn("> th_\n> three\n", self.pages[-1])
        self.assertEqual(self.pick(l, "x", BS, "tw", ENTER)[1], "before\ntwo")
        sh, out = self.pick(l, CLEAR)
        self.assertEqual((sh.status, out), (130, "before"))
        sh, out = self.pick(l, "xyz", ENTER)
        self.assertEqual((sh.status, out), (1, "before"))

    def test_several(self):
        self.assertEqual(self.pick("printf '1\\n2\\n3\\n' | fzf -m", RIGHT, DOWN, RIGHT, ENTER)[1], "before\n1\n3")

    def test_files_and_command_substitution(self):
        sh, out = self.pick("cat \"$(fzf)\"", "ab", ENTER, setup=["mkdir -p d/e .h; echo hi > d/e/ab.txt; echo no > d/x; echo s > .h/ab"])
        self.assertEqual(out, "before\nhi")
        self.assertEqual(self.pages[0].split("\n")[1:3], ["> d/e/ab.txt", "  d/x"])

    def test_without_a_question(self):
        self.assertEqual(self.pick("printf 'one\\ntwo\\n' | fzf -1 -q tw")[1], "before\ntwo")
        self.assertEqual(self.pick("printf 'one\\ntwo\\n' | fzf -0 -q zz")[0].status, 1)
        self.assertIn("usage", self.pick("fzf a b")[1])

    def test_history(self):
        for text, a, want in (("", (ENTER,), "ls -l"), ("ech", (ENTER,), "echo 1"), ("", ("ca", ENTER), "cat x")):
            sh, t, ti = shell(keys(*a), True)
            install(sh, "fzf")
            sh.k.history[:] = ["echo 1", "cat x", "ls -l", "fh"]
            sh.execute("fh " + text)
            sh.flush_out()
            self.assertEqual((sh.then, sh.vfs.exists("/tmp/.fh")), (want, False))


if __name__ == "__main__":
    unittest.main()
