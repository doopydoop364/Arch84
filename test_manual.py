#!/usr/bin/env python3
"""docs/MANUAL.md: each example is typed, and has to give what the manual says; and nothing is missing in its lists."""
import os
import re
import sys
import unittest

from test_cas import Loader
from test_packages import install
from test_pipes import mk

ROOT = os.path.dirname(os.path.abspath(__file__))


def read(name):
    with open(os.path.join(ROOT, name), encoding="utf-8") as f:
        return f.read()


class ManualTests(unittest.TestCase):
    maxDiff = None
    text = read("docs/MANUAL.md")

    def test_the_examples(self):
        # all in one session, as somebody would who reads it from the start
        finder = Loader()
        sys.meta_path.insert(0, finder)
        self.addCleanup(sys.meta_path.remove, finder)
        sh, t = mk()
        install(sh, "calc", "solve", "convert", "school", "chem", "units", "formulas")
        blocks = re.findall(r"^```console\n(.*?)^```", self.text, re.M | re.S)
        self.assertGreater(len(blocks), 6)
        for b in blocks:
            for part in re.split(r"^\$ ", b, flags=re.M)[1:]:
                line, _, want = part.partition("\n")
                out = self.run_line(sh, line)
                with self.subTest(line):
                    self.assertEqual(out.rstrip("\n"), want.rstrip("\n"))

    def run_line(self, sh, line):
        if line[:2] == "cd":
            sh.execute(line)
            return ""
        sh.execute("{ " + line + "; } > /tmp/out 2>&1")
        return sh.vfs.read("/tmp/out")

    def test_all_commands_are_listed(self):
        have = re.findall(r"`([^`]+)`", self.text[self.text.index("## 20."):])
        names = [ln.split("\t")[0] for ln in read("docs/manpages.txt").split("\n") if "\t" in ln]
        self.assertEqual(sorted(set(names) - set(have)), [])
        self.assertEqual(sorted(set(have) - set(names) - {"man NAME"}), [])
        self.assertEqual(len(have), len(set(have)))

    def test_its_packages_exist(self):
        there = os.listdir(os.path.join(ROOT, "repo/src")) + ["cas", "man-db", "selftest"]
        named = re.findall(r"pacman -[SR] ([a-z-]+)", self.text)
        self.assertGreater(len(named), 8)
        for n in named:
            self.assertIn(n, there)

    def test_its_links_and_chapters(self):
        for f in re.findall(r"\]\(([^)#:]+)[^):]*\)", self.text):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "docs", f)), f)
        chapters = re.findall(r"^## (.*)", self.text, re.M)
        links = re.findall(r"^\d+\. \[(.*?)\]\(#(.*?)\)", self.text, re.M)
        self.assertEqual([c.split(". ", 1)[1] for c in chapters], [a for a, b in links])
        for c, (a, b) in zip(chapters, links):
            self.assertEqual(re.sub(r"[^a-z0-9 -]", "", c.lower()).replace(" ", "-"), b)


if __name__ == "__main__":
    unittest.main()
