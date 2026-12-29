"""tools/release_gate.py: what may be released without the owner."""
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import release_gate as g


class Gate(unittest.TestCase):
    def test_a_small_fix(self):
        self.assertTrue(g.decide([("M", "A84SG.py"), ("M", "test_shell_vs_bash.py"), ("M", "docs/CATALOGUE.md")])[0])

    def test_what_agents_leave_to_the_owner(self):
        for p in ("ARCH84.py", "A84ST.py", "A84FS.py", "A84KN.py", "A84PU.py", "A84SF.py", "AGENTS.md", "native/mploader/loader.c",
                  "tools/release_check.py", "tools/release_gate.py", "emu/run_all.py", ".github/workflows/release.yml", "repo/arch84.pub"):
            for how in "AMD":
                ok, why = g.decide([("M", "A84SG.py"), (how, p)])
                self.assertFalse(ok, p)
                self.assertIn(p, why)

    def test_a_name_that_only_looks_like_one_of_them(self):
        self.assertTrue(g.decide([("M", "A84SG.py"), ("M", "docs/native/x.md"), ("M", "test_tools.py")])[0])

    def test_a_test_that_is_gone(self):
        self.assertFalse(g.decide([("M", "A84SG.py"), ("D", "test_shell.py")])[0])

    def test_nothing_new_for_calculators(self):
        self.assertFalse(g.decide([("M", "docs/CATALOGUE.md")])[0])
        self.assertFalse(g.decide([])[0])

    def test_a_file_moved_out_of_the_way_counts(self):
        with tempfile.TemporaryDirectory() as d:
            def git(*a):
                subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@example.com", *a], check=True, capture_output=True)
            git("init", "-q")
            os.mkdir(d + "/tools")
            with open(d + "/tools/check.py", "w") as f:
                f.write("x = 1\n" * 50)
            git("add", ".")
            git("commit", "-qm", "1")
            os.rename(d + "/tools/check.py", d + "/A84ZZ.py")
            git("add", "-A")
            git("commit", "-qm", "2")
            self.assertEqual(sorted(g.changes("HEAD~1", d)), [("A", "A84ZZ.py"), ("D", "tools/check.py")])
            self.assertFalse(g.decide(g.changes("HEAD~1", d))[0])


if __name__ == "__main__":
    unittest.main()
