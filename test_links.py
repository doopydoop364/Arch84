"""Symbolic links: compared with the real ln, cp, mv, rm, mkdir, cat, find and du, and kept by saving."""
import os
import random
import subprocess
import tempfile
import unittest

import A84CV
import A84CY
from A84FS import LINK, dtext
from A84KN import Kernel
from test_arch84 import mk, run

NAMES = ["a", "b", "l", "m", "d", "d/a", "d/l", "l/a", "m/b", "d/e", "l/l"]
TARGETS = ["a", "b", "l", "m", "d", "d/a", "d/e", "nope", "."]     # no "..": nothing can leave the folder


def lines(r, n):
    out = []
    for _ in range(n):
        p = r.choice(NAMES)
        q = r.choice(NAMES)
        out.append(r.choice((["ln", "-s", r.choice(TARGETS), q], ["ln", "-s", r.choice(TARGETS), q], ["ln", "-sfn", r.choice(TARGETS), q],
                             ["write", p], ["write", p], ["mkdir", p], ["mkdir", "-p", p], ["rm", p], ["rm", "-r", p], ["rmdir", p],
                             ["cp", p, q], ["cp", "-r", p, q], ["mv", p, q], ["mv", p, q])))
    return out


def real_tree(top):
    out = {}
    for d, ds, fs in os.walk(top):
        for n in ds + fs:
            p = os.path.join(d, n)
            k = os.path.relpath(p, top)
            out[k] = ("l", os.readlink(p)) if os.path.islink(p) else "d" if os.path.isdir(p) else ("f", subprocess.check_output(["cat", p], text=True))
    return out


def my_tree(vfs, top):
    out = {}
    stack = [(top, "")]
    while stack:
        p, k = stack.pop()
        for n, x in vfs.get(p).children.items():
            if n[0] == ".":
                continue
            out[k + n] = "d" if x.is_dir else ("l" if x.m == LINK else "f", dtext(x.data))
            if x.is_dir:
                stack.append((p + "/" + n, k + n + "/"))
    return out


class LinkTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()

    def r(self, cmd):
        return run(self.sh, self.t, cmd)

    def test_like_the_real_commands(self):
        for seed in range(150):
            r = random.Random(seed)
            self.setUp()
            done = []
            with tempfile.TemporaryDirectory() as top:
                for i, c in enumerate(lines(r, 25)):
                    done.append(" ".join(c))
                    if c[0] == "write":
                        real = subprocess.run(["sh", "-c", 'echo "$1" > "$2"', "sh", str(i), c[1]], cwd=top, capture_output=True)
                        self.r("echo " + str(i) + " > " + c[1])
                    else:
                        real = subprocess.run(c, cwd=top, capture_output=True, stdin=subprocess.DEVNULL)
                        self.r(" ".join(c))
                    if b"into itself" in real.stderr or b"will not create hard link" in real.stderr:
                        break           # the real one leaves half a copy behind
                    self.assertEqual(my_tree(self.sh.vfs, "/home/evo"), real_tree(top),
                                     str(seed) + ": " + "; ".join(done) + "\nreal: " + real.stderr.decode() + "mine: " + self.t.text[-200:]
                                     if hasattr(self.t, "text") else str(seed) + ": " + "; ".join(done) + "\nreal: " + real.stderr.decode())
                    if c[:2] != ["cp", "-r"]:       # (0 when it finds nothing to do)
                        self.assertEqual(self.sh.status != 0, real.returncode != 0, str(seed) + ": " + "; ".join(done))
                else:
                  for c in ("find . -type l", "find . -type f", "find . -type d"):
                      self.assertEqual(sorted(x for x in self.r(c).split("\n") if "/." not in x),
                                       sorted(subprocess.run(c.split(), cwd=top, capture_output=True, text=True).stdout.split("\n")), c)

    def test_follow_and_circles(self):
        self.r("mkdir -p x/y")
        self.r("echo hi > x/f")
        self.r("ln -s ../f x/y/up")
        self.r("ln -s /home/evo/x abs")
        self.r("ln -s c2 c1")
        self.r("ln -s c1 c2")
        self.assertEqual(self.r("cat abs/y/up"), "hi\n")
        self.assertIn("No such file", self.r("cat c1"))
        self.assertIn("Too many levels", self.r("echo a > c1"))
        self.assertEqual(self.r("readlink c1 abs"), "c2\n/home/evo/x\n")
        self.assertEqual(self.r("readlink -f abs/y/up"), "/home/evo/x/f\n")
        self.r("rm c1 c2")
        self.assertFalse(self.sh.vfs.islink("/home/evo/c1"))
        self.r("ln -s /proc/version v")
        self.assertIn("Arch84", self.r("cat v"))

    def test_removing_and_moving_never_touch_what_is_behind_it(self):
        self.r("mkdir d")
        self.r("echo 1 > d/f")
        self.r("ln -s d l")
        self.r("ln -s . d/round")
        self.assertIn("cannot copy a directory into itself", self.r("cp -r d l/new"))
        self.assertIn("Invalid argument", self.r("mv d l/new"))
        self.r("cp -r d e")
        self.assertEqual(self.r("readlink e/round"), ".\n")
        self.assertEqual(self.r("cd l; rm -r ../d; cd"), "rm: cannot remove '../d': refusing to remove cwd or /\n")
        self.r("rm -r l")
        self.assertEqual(self.r("cat d/f"), "1\n")
        self.r("rm -r d e")
        self.assertEqual(self.r("ls"), "")

    def test_shown(self):
        self.r("mkdir d")
        self.r("ln -s d l")
        self.r("ln -s nope n")
        self.assertIn("lrwxrwxrwx     1 ", self.r("ls -l"))
        self.assertIn(" l -> d\n", self.r("ls -l l"))
        self.assertIn(" n -> nope\n", self.r("ls -l"))
        self.assertEqual(self.r("ls n"), "n\n")
        self.assertEqual(self.r("ls -F | cat"), "d/\nl@\nn@\n")
        self.assertIn("symbolic link", self.r("stat n"))
        self.assertEqual(self.r("test -L n && test -h l && test -d l && echo y"), "y\n")
        self.assertEqual(self.r("test -e n || echo no"), "no\n")
        self.assertIn("only links with -s", self.r("ln d x"))
        self.r("chmod -R 700 .")
        self.assertTrue(self.sh.vfs.islink("/home/evo/l"))

    def test_saved(self):
        self.r("echo a > f")
        self.r("ln -s f l")
        self.sh.k.sync()
        k = Kernel(self.sh.k.storage)
        self.assertTrue(A84CV.same_tree(k.vfs, self.sh.vfs))
        self.assertEqual(k.vfs.read("/home/evo/l"), "a\n")
        self.assertTrue(k.vfs.islink("/home/evo/l"))


if __name__ == "__main__":
    unittest.main()
