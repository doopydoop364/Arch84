#!/usr/bin/env python3
"""The Learn-Linux quest: every level can be solved with its hint, and is not solved before."""
import os
import subprocess
import unittest

from test_arch84 import mk, run

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo", "src", "quest", "root")
# what a player types where the hint only shows the way
TYPED = {2: ["ls -a cave", "echo .treasure > found"], 23: ["echo S > letter"]}


def levels():
    # the name, text and hint of each level, as a real shell reads them
    out = []
    while os.path.exists(ROOT + "/usr/share/quest/%d" % (len(out) + 1)):
        p = subprocess.run(["bash", "-c", '. "$0"; printf "%s\\0" "$N" "$T" "$H"', ROOT + "/usr/share/quest/%d" % (len(out) + 1)],
                           capture_output=True, text=True, check=True)
        name, text, hint = p.stdout.split("\0")[:3]
        out.append({"#": [name], "T": text.split("\n"), "H": hint.split("\n")})
    return out


class QuestTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        v = self.sh.vfs
        v.mkdir("/usr/share/quest")
        for p in ["/usr/bin/quest"] + ["/usr/share/quest/%d" % (i + 1) for i in range(len(levels()))]:
            with open(ROOT + p) as f:
                v.write(p, f.read())

    def r(self, cmd):
        return run(self.sh, self.t, cmd)

    def test_all_levels(self):
        ls = levels()
        self.assertIn("Level 1/%d: Where am I?" % len(ls), self.r("quest"))
        for n, lv in enumerate(ls, 1):
            with self.subTest(level=n, name=lv["#"][0]):
                self.assertIn("Not solved yet.", self.r("quest"))
                self.assertEqual(self.r("quest hint"), "\n".join(lv["H"]) + "\n")
                self.r("cd ~/quest")
                for cmd in TYPED.get(n, lv["H"]):
                    self.r(cmd)
                out = self.r("quest")
                self.assertIn("Solved!", out)
                self.assertIn("You finished all" if n == len(ls) else "Level %d/%d: %s" % (n + 1, len(ls), ls[n]["#"][0]), out)
        self.assertIn("You finished all", self.r("quest"))
        self.assertIn("Level 3/", self.r("quest 3"))
        self.assertIn("Level 1/", self.r("quest reset"))
        self.assertIn("usage", self.r("quest 9"))

    def test_fits_the_screen(self):
        for n, lv in enumerate(levels(), 1):
            self.assertLessEqual(max(map(len, lv["T"])), 32, (n, lv["T"]))
            self.assertLessEqual(len(lv["T"]) + 2, 10, n)


if __name__ == "__main__":
    unittest.main()
