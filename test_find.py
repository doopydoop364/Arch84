"""find compared with the real one: same files, same status."""
import os
import subprocess
import tempfile
import unittest

import A84FS
from test_arch84 import mk, run

DIRS = ["d", "d/e", "d/e/f", "empty", "x y"]
FILES = {"a.txt": 5, "B.TXT": 600, "d/c.py": 0, "d/e/one": 1024, "d/e/f/deep.txt": 1025, "x y/s p": 3, "[z]": 1, ".h": 2}
LINKS = {"l": "d", "d/ln": "../a.txt", "dead": "nope"}
CASES = r'''
find
find .
find d
find d empty
find d/ -name '*'
find . -name '*.txt'
find . -iname '*.txt'
find . -name '[a-c]*'
find . -name '\[z\]'
find . -name .h
find . -name .
find . -path './d/e*'
find . -type f
find . -type d
find . -type l
find l
find . -maxdepth 1
find . -maxdepth 0
find . -mindepth 2
find . -mindepth 1 -maxdepth 2 -type d
find . -empty
find . -type f -empty
find . -type f -size 0
find . -type f -size +1
find . -type f -size -2
find . -type f -size 2k
find . -type f -size +4c
find . -type f -size 5c
find . -name a.txt -o -name one
find . -type f -name '*.txt' -o -type d -name 'e*'
find . -type f \( -name '*.txt' -o -name one \)
find . ! -type f
find . -not -name '*.*' -type f
find . -type f -a ! -name '*.txt'
find . -name e -prune
find . -name e -prune -o -print
find . -name e -prune -o -type f -print
find . -true -name one
find . -false -o -name one
find . -type f -perm 644
find . -perm -600 -type d
find . -type f -exec echo got {} \;
find . -name '*.txt' -exec echo a {}b \;
find . -type f -exec false \; -print
find . -type f -exec true \; -print
find nope
find d nope
find . -bogus
find . -name
find . \( -name a
find . -name a \)
find . -maxdepth x
find . -name '*.txt' -print -print
find . -newer d/c.py
find . -mmin -5 -type f
find . -mtime 0 -type f
find . -mmin +100
find d -depth
find . -name 'x y'
find . -name '*.txt' | wc -l
find . -name '*.txt' -delete; find .
find d -delete; find .
find d -name e -delete; find d
find . -type d -empty -delete; find .
find . -type f -name '*.txt' -exec rm {} \; ; find .
find . -type d -name e -exec rm -r {} \; -prune ; find .
find . -type f -exec chmod 600 {} + ; find . -perm 600
'''


def real(code):
    with tempfile.TemporaryDirectory() as top:
        for d in DIRS:
            os.mkdir(os.path.join(top, d))
        for f, n in FILES.items():
            with open(os.path.join(top, f), "w") as h:
                h.write("x" * n)
            os.chmod(os.path.join(top, f), 0o644)
        for d in DIRS:
            os.chmod(os.path.join(top, d), 0o755)
        for f, t in LINKS.items():
            os.symlink(t, os.path.join(top, f))
        os.utime(os.path.join(top, "d/c.py"), (0, 0))
        p = subprocess.run(["bash", "--norc", "-c", code], cwd=top, capture_output=True, text=True, stdin=subprocess.DEVNULL,
                           env={"PATH": os.environ["PATH"], "LC_ALL": "C"}, timeout=10)
        return p.stdout, p.returncode


def ours(code):
    sh, t = mk()
    v = sh.vfs
    v.clk = 220000000 - A84FS.mono_s()
    for n in v.listdir(sh.cwd):
        v.remove(sh.cwd + "/" + n)
    for d in DIRS:
        v.mkdir(sh.cwd + "/" + d)
    for f, n in FILES.items():
        v.write(sh.cwd + "/" + f, "x" * n)
    for f, a in LINKS.items():
        v.write(sh.cwd + "/" + f, a)
        v.get(sh.cwd + "/" + f, False).m = A84FS.LINK
    v.get(sh.cwd + "/d/c.py").t = 1
    v.get(sh.cwd).t = v.get(sh.cwd + "/a.txt").t
    sh._sink = box = [""]
    sh.execute(code)
    sh.flush_out()
    d = box[0]
    return (d if isinstance(d, str) else "".join(d)), sh.status, t.text


class FindTests(unittest.TestCase):
    def test_like_the_real_one(self):
        bad = []
        for c in CASES.strip().split("\n"):
            w = real(c)
            g = ours(c)
            if sorted(w[0].split("\n")) != sorted(g[0].split("\n")) or bool(w[1]) != bool(g[1]):
                bad.append("%s\n   real: %r\n   ours: %r" % (c, w, g))
        self.assertEqual(bad, [], "\n" + "\n".join(bad))

    def test_the_order_of_depth(self):
        sh, t = mk()
        run(sh, t, "mkdir -p d/e; touch d/e/f d/a")
        self.assertEqual(run(sh, t, "find d -depth"), "d/a\nd/e/f\nd/e\nd\n")
        self.assertEqual(run(sh, t, "find d"), "d\nd/a\nd/e\nd/e/f\n")
        self.assertEqual(run(sh, t, "find d -name e -quit -o -print"), "d\nd/a\n")

    def test_no_clock(self):
        sh, t = mk()
        self.assertIn("clock is not set", run(sh, t, "find . -mmin -5"))


if __name__ == "__main__":
    unittest.main()
