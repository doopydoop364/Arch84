"""tools/release_gate.py: what may go to testing by itself."""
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

    def test_the_system_goes_too(self):
        # (testing is fully automatic; these were looked at when they were merged)
        for p in ("ARCH84.py", "A84ST.py", "native/mploader/loader.c", "native/mpflash/port/embed.c", "repo/src/tree/tree"):
            self.assertTrue(g.decide([("M", p)])[0], p)

    def test_keys_and_the_check_itself(self):
        for p in ("repo/arch84.pub", "repo/arch84-testing.pub", "tools/release_gate.py", ".github/workflows/release.yml"):
            for how in "AMD":
                ok, why = g.decide([("M", "A84SG.py"), (how, p)])
                self.assertFalse(ok, p)
                self.assertIn(p, why)

    def test_not_the_same_again(self):
        since = [("M", "A84SG.py")]
        self.assertFalse(g.decide(since, [])[0])
        self.assertFalse(g.decide(since, [("M", "docs/x.md")])[0])
        self.assertTrue(g.decide(since, [("M", "A84SG.py")])[0])
        self.assertFalse(g.decide([("D", "test_shell.py")], [("M", "A84SG.py")])[0])        # (gone since stable counts)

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
            with open(d + "/test_x.py", "w") as f:
                f.write("x = 1\n" * 50)
            git("add", ".")
            git("commit", "-qm", "1")
            os.rename(d + "/test_x.py", d + "/A84ZZ.py")
            git("add", "-A")
            git("commit", "-qm", "2")
            self.assertEqual(sorted(g.changes("HEAD~1", d)), [("A", "A84ZZ.py"), ("D", "test_x.py")])
            self.assertFalse(g.decide(g.changes("HEAD~1", d))[0])


if __name__ == "__main__":
    unittest.main()
