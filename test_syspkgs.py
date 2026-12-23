"""Arch84's own parts as packages: the table in A84YS.py and what pacman shows of it"""
import io
import os
import re
import tokenize
import unittest

import A84CD
import A84YS
import deploy
import test_pacman as T
from A84FS import VERSION

# modules of the core that mention another package's modules, and why that is no dependency
OPTIONAL = {
    ("A84CD", "A84CA"): "loads the command that was typed",
    ("A84CD", "A84CS"): "loads the command that was typed",
    ("A84PX", "A84NC"): "only asks whether it is loaded",
    ("A84CY", "A84AR"): "only asks whether it is loaded",
}
OPTIONAL.update({("A84C7", "A84" + m): "selftest, when it was typed" for m in ("TS", "TX", "T1", "T2", "T3", "T4")})


def mentioned(name):
    """the modules that this one's code names, in strings too (__import__, together, helper), not in comments"""
    with open(name + ".py") as f:
        text = f.read()
    out = set()
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        if t.type in (tokenize.NAME, tokenize.STRING):
            out |= set(re.findall(r"A84[A-Z0-9]{2}(?![A-Za-z0-9])", t.string))
    return out


class TableTests(unittest.TestCase):
    def setUp(self):
        self.rows = list(A84YS.rows())
        self.owner = {"A84" + m: n for n, needs, mods, d in self.rows for m in mods}

    def test_every_module_is_in_one_package(self):
        every = ["A84" + m for n, needs, mods, d in self.rows for m in mods]
        self.assertEqual(len(every), len(set(every)))
        self.assertEqual([m for m in every if m not in deploy.MODULES], [])
        self.assertEqual([n for n, needs, mods, d in self.rows if not mods], ["arch84"])      # (it has the rest)

    def test_what_a_package_uses_is_in_its_dependencies(self):
        needs = {n: set(d) | {n, "arch84"} for n, d, mods, x in self.rows}
        bad = []
        for m in deploy.MODULES:
            for x in mentioned(m) & set(deploy.MODULES):
                p, q = self.owner.get(m, "arch84"), self.owner.get(x, "arch84")
                if q not in needs[p] and (m, x) not in OPTIONAL:
                    bad.append("%s (%s) uses %s (%s)" % (m, p, x, q))
        self.assertEqual(sorted(bad), [])

    def test_dependencies_exist_and_do_not_go_in_circles(self):
        names = [r[0] for r in self.rows]
        self.assertEqual(names, sorted(names))
        need = {r[0]: r[1] for r in self.rows}

        def walk(n, way):
            self.assertNotIn(n, way)
            for d in need[n]:
                walk(d, way + [n])
        for n in names:
            walk(n, [])

    def test_no_package_of_the_repository_has_the_same_name(self):
        mine = {f.rsplit("-", 1)[0] for f in os.listdir("repo/pkgs") if f.endswith(".ar84")}
        self.assertEqual(mine & {r[0] for r in self.rows}, set())

    def test_the_commands_in_the_descriptions(self):
        for name, needs, mods, desc in self.rows:
            head = desc.split(":")[0].split()
            for m, names in A84CD.mods():
                if m[3:5] in mods:
                    self.assertEqual([c for c in names if c not in head], [], name)
                    self.assertEqual({A84YS.having(c) for c in names}, {name})
        self.assertEqual([A84YS.having(c) for c in ("ls", "rm", "pacman", "selftest", "nothing", ".")],
                         ["arch84", "arch84", "arch84", "selftest", None, "arch84"])


class PacmanTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = T.mk()

    def r(self, line):
        return T.run(self.sh, self.t, line)

    def test_q_lists_the_system_too(self):
        out = self.r("pacman -Q").split("\n")
        self.assertEqual(out[:-1], [r[0] + " " + VERSION for r in A84YS.rows()])
        self.assertEqual(self.r("pacman -Qm"), "")
        self.assertEqual(self.r("pacman -Qe"), "")

    def test_questions_about_one(self):
        self.assertEqual(self.r("pacman -Q bc"), "bc " + VERSION + "\n")
        self.assertEqual(self.r("pacman -Ql bc"), "bc A84BC\nbc A84BX\n")
        out = self.r("pacman -Qi grep")
        self.assertIn("Name        : grep", out)
        self.assertIn("Depends On  : arch84\n", out)
        self.assertEqual(self.r("pacman -Si grep"), out)
        self.assertIn("Depends On  : None", self.r("pacman -Qi arch84"))
        self.assertIn("gawk " + VERSION, self.r("pacman -F awk"))
        self.assertIn("is owned by gawk", self.r("pacman -Qo /usr/bin/awk"))
        self.assertIn("text editor", self.r("pacman -Ss editor"))
        self.assertIn("was not found", self.r("pacman -Qi nope"))

    def test_they_cannot_be_installed_or_removed_one_by_one(self):
        self.assertIn("bc is part of the system (pacman -Syu)", self.r("pacman -S --noconfirm bc"))
        self.assertIn("bc is part of the system (pacman -Syu)", self.r("pacman -R --noconfirm bc"))
        self.assertIn("target not found: nope", self.r("pacman -S --noconfirm nope"))


if __name__ == "__main__":
    unittest.main()
