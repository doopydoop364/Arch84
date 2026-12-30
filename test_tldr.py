"""tldr (repo/src/tldr): each example is run, in a home folder made for it."""
import os
import unittest

from test_packages import SRC, install
from test_pipes import mk, run

FILES = {"list.txt": "pear\napple\nplum\napple\n", "marks.txt": "ann 91\nbob 78\ncleo 85\n", "hello.sh": "echo hi\n", "school/a.txt": "apple\n"}
SAYS = {"awk '{s += $2} END {print s}' marks.txt": "254\n", "awk '$2 > 80' marks.txt": "ann 91\ncleo 85\n", "bc <<< '2^100'": "1267650600228229401496703205376\n",
        "sort -k 2 -n marks.txt": "bob 78\ncleo 85\nann 91\n", "seq 0 2 10": "0\n2\n4\n6\n8\n10\n", "tr a-z A-Z < list.txt": "PEAR\nAPPLE\nPLUM\nAPPLE\n",
        "sed -n '2,3p' list.txt": "apple\nplum\n", "grep -c apple list.txt": "2\n", "python -c 'print(2 ** 64)'": "18446744073709551616\n",
        "while read l; do echo \"> $l\"; done < list.txt": "> pear\n> apple\n> plum\n> apple\n", "cut -c 1-3 list.txt": "pea\napp\nplu\napp\n"}


def pages():
    r = []
    with open(os.path.join(SRC, "tldr/root/usr/share/tldr/pages")) as f:
        for l in f.read().rstrip("\n").split("\n"):
            if l[:2] == "@ ":
                r.append((l[2:].split(" ")[0], []))
            else:
                r[-1][1].append(l.split("\t"))
    return r


class TldrTests(unittest.TestCase):
    def test_every_example_works(self):
        left = dict(SAYS)
        for name, ex in pages():
            for text, line in ex:
                with self.subTest(line):
                    if line[0] == "!":              # (needs keys or the network)
                        sh, t = mk()
                        self.assertEqual(run(sh, t, "command -v " + line[1:].split()[0]).count("E:"), 0)
                        self.assertEqual(sh.status, 0)
                        continue
                    sh, t = mk()
                    run(sh, t, "date -s '2027-01-31 14:30'; mkdir school; cd school; cd ..")
                    for n in FILES:
                        sh.vfs.write("/home/evo/" + n, FILES[n])
                    out = run(sh, t, line)
                    self.assertNotIn("E:", out)
                    self.assertEqual(sh.status, 0)
                    if line in left:
                        self.assertEqual(out, left.pop(line))
        self.assertEqual(left, {})

    def test_the_pages(self):
        n = [name for name, ex in pages()]
        self.assertEqual(n, sorted(set(n)))
        for name, ex in pages():
            self.assertTrue(ex, name)
            self.assertTrue(any(name in line for text, line in ex), name)

    def test_shows(self):
        sh, t = mk()
        install(sh, "tldr")
        self.assertEqual(run(sh, t, "tldr head seq"), "head: the first lines\nTen of them:\n  head list.txt\nThree:\n  head -n 3 list.txt\n\n"
                         "seq: counts\n1 to 5:\n  seq 5\n0 to 10 in steps of 2:\n  seq 0 2 10\n")
        self.assertIn("  sudo pacman -Syu\n", run(sh, t, "tldr pacman"))
        self.assertEqual(run(sh, t, "tldr").split(), [name for name, ex in pages()])
        self.assertEqual(run(sh, t, "tldr nosuch"), "E:tldr: nothing about nosuch. Try: man nosuch\n")
        self.assertEqual(sh.status, 1)


if __name__ == "__main__":
    unittest.main()
