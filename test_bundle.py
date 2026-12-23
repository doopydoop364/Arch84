"""The boot bundles (tools/bundle.py): same system, fewer programs. Run: python3 test_bundle.py"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import bundle
import deploy

SHOW = "\nimport sys\nprint('LOADED', sorted(n for n in sys.modules if n[:4] == 'A84B' and n[4:].isdigit()))\n"


class BundleTests(unittest.TestCase):
    def boot(self, drop=None, break_one=None):
        with tempfile.TemporaryDirectory() as d:
            for prog, text in bundle.build():
                if prog == break_one:
                    text = "raise MemoryError()\n"
                if prog != drop:
                    with open(os.path.join(d, prog + ".py"), "w") as f:
                        f.write(text)
            code = "import sys; sys.path[:0] = [%r, %r]\nimport ARCH84" % (d, HERE) + SHOW
            p = subprocess.run([sys.executable, "-B", "-c", code], input="echo a | wc\nneofetch\nexit\n",
                               capture_output=True, text=True, timeout=60, cwd=d)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("Reached target Shell", p.stdout)
            self.assertIn("Reached target Shutdown", p.stdout)
            return p.stdout

    def test_boots_from_bundles(self):
        self.assertIn("LOADED ['A84B1', 'A84B2', 'A84B3', 'A84B4']", self.boot())

    def test_missing_or_too_big_bundle_falls_back(self):
        for prog, label, mods in bundle.BUNDLES:
            self.assertNotIn("'" + prog + "'", self.boot(drop=prog).split("LOADED")[1])
            self.assertNotIn("'" + prog + "'", self.boot(break_one=prog).split("LOADED")[1])

    def test_covers_every_module_the_boot_loads(self):
        p = subprocess.run([sys.executable, "-B", "-c", "import ARCH84, sys\nprint('LOADED', *[n for n in sys.modules if n[:3] == 'A84'])"],
                           input="", capture_output=True, text=True, timeout=60, cwd=HERE)
        have = {m for b in bundle.BUNDLES for m in b[2]}
        loaded = set(p.stdout.split("LOADED")[1].split())
        self.assertEqual(loaded - have - {"A84CY", "A84SW"}, set())      # those two: saving on exit

    def test_names_are_free_and_known(self):
        progs = [b[0] for b in bundle.BUNDLES]
        self.assertEqual(set(progs) & set(deploy.MODULES), set())
        for b in bundle.BUNDLES:
            self.assertLessEqual(set(b[2]), set(deploy.MODULES))

    def test_labels_fit_the_screen(self):
        for prog, label, mods in bundle.BUNDLES:
            self.assertLessEqual(len("[  OK  ] " + label + " (" + prog + ")"), 32)

    def test_name_clash_is_refused(self):
        src = {"A": "x = 1\n", "B": "x = 2\n"}
        with self.assertRaises(ValueError):
            bundle.merge("T", ("A", "B"), src.get)


if __name__ == "__main__":
    unittest.main()
