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

SHOW = "\nimport sys\nprint('LOADED', sorted(n for n in sys.modules if n in ('A84B1', 'A84B2', 'A84B3', 'A84B4')))\n"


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

    def test_no_piece_is_large(self):
        # compiling takes 4 bytes of free heap per byte: what is compiled at once must stay small
        for prog, text in bundle.build():
            if prog[:3] == "A84" and prog != "A84BO":
                for p in bundle.pieces(text) if text[:4] not in ("for ", "T = ") else ():
                    self.assertLess(len(p), 10000, prog)
        for prog, label, mods in bundle.BUNDLES:
            for p in bundle.pieces(bundle.merge(prog, mods, bundle.read_root)):
                self.assertLess(len(p), 5500, prog)

    def test_pieces_are_the_same_program(self):
        src = ("import sys\nclass A:\n    n = 3\n    def __init__(self):\n        self.x = 1\n"
               + "".join("    def m%d(self, a=%d):\n        return self.x + a  # %s\n        y = '%s'\n" % (i, i, i, "q\\n" * 90) for i in range(20))
               + "def f(k):\n    return A().m7() + k\nR = [f(1), A.n, A().m19()]\n")
        self.assertGreater(len(bundle.pieces(src)), 2)
        g = {}
        exec(bundle.chop(src), g)
        self.assertEqual(g["R"], [9, 3, 20])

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
        self.assertEqual(loaded - have - {"A84CM", "A84CY", "A84SW"}, set())      # those: saving on exit

    def test_the_greeting_is_dropped_after_login_and_comes_back_on_demand(self):
        with tempfile.TemporaryDirectory() as d:
            for prog, text in bundle.build():
                with open(os.path.join(d, prog + ".py"), "w") as f:
                    f.write(text)
            code = ("import sys; sys.path[:0] = [%r, %r]\nimport A84B1, A84B2, A84B3\n"
                    "for b in (A84B1, A84B2, A84B3):\n while b.T: exec(b.T.pop(), b.G)\n"
                    "import A84CD\n"
                    "assert hasattr(b, 'cmd_neofetch') and hasattr(b, 'LOGO')\n"
                    "A84CD.unload('neofetch', 'A84NF')\n"
                    "assert not hasattr(b, 'cmd_neofetch') and not hasattr(b, 'LOGO')\n"
                    "assert hasattr(b, 'cmd_ls') and 'ls' in A84CD.COMMANDS and 'A84NF' not in sys.modules\n"
                    "assert A84CD.load_command('neofetch') is not None\n"
                    "A84CD.unload('neofetch', 'A84NF')\n") % (d, HERE)
            p = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=60, cwd=d)
            self.assertEqual(p.returncode, 0, p.stderr)

    def test_one_module_deploy_refuses_what_a_bundle_holds(self):
        with self.assertRaises(SystemExit) as e:
            deploy._main(["--dry-run", "--archive-modules", "--no-bak", "--only", "A84KN"])
        self.assertIn("A84B1", str(e.exception))
        for extra in (["--bundle"], ["--separate"]):
            deploy._main(["--dry-run", "--archive-modules", "--no-bak", "--only", "A84KN"] + extra)
        deploy._main(["--dry-run", "--archive-modules", "--no-bak", "--only", "A84CG"])

    def test_groups_are_what_their_first_import_brings(self):
        with tempfile.TemporaryDirectory() as d:
            for prog, text in bundle.build():
                with open(os.path.join(d, prog + ".py"), "w") as f:
                    f.write(text)
            for mods, progs in bundle.GROUPS:
                for prog in progs:
                    code = ("import sys; sys.path[:0] = [%r]\nimport A84B7, %s\n"
                            "assert all(sys.modules[m] is %s for m in %r)") % (d, prog, prog, mods)
                    p = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=60, cwd=d)
                    self.assertEqual(p.returncode, 0, p.stderr)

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
