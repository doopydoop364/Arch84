"""The boot bundles (tools/bundle.py): same system, fewer programs. Run: python3 test_bundle.py"""
import os
import re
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
                for p in bundle.pieces(text) if text[:4] != "_T =" else ():
                    self.assertLess(len(p), 10000, prog)
        for prog, label, mods in bundle.BUNDLES:
            for p in bundle.pieces(bundle.merge(prog, mods, bundle.read_root)):
                self.assertLess(len(p), 5500, prog)

    def test_packages_come_as_programs(self):
        folder = os.path.join(HERE, "repo", "pkgs")
        files = sorted(n for n in os.listdir(folder) if (n.endswith(".ar84") or n == "index2") and n[:n.rfind("-")] not in bundle.NATIVE)
        progs, where = bundle.shipped()
        got = {}
        for prog, text in progs:
            ns = {}
            exec(text, ns)
            for name in ns["P"]:
                got[name] = "".join(ns["P"][name])
                self.assertRegex(where, "(?m)^" + re.escape(name) + " " + prog[4:] + "( [0-9]+.*)?$")
        self.assertEqual(sorted(got), files)
        for name in files:
            with open(os.path.join(folder, name), encoding="utf-8", newline="") as f:
                self.assertEqual(got[name], f.read())
        built = bundle.build()
        self.assertEqual(built[-1][0], "ARCH84")            # the updater sends the last one as the launcher
        self.assertEqual([n for n, t in built if n[:4] == "A84K" and n != "A84KN"], [n for n, t in progs])
        self.assertIn(files[0], dict(built)["A84B7"])
        self.assertNotIn(files[0], dict(bundle.build(packs=False))["A84B7"])

    def test_pieces_are_the_same_program(self):
        src = ("import sys\nclass A:\n    n = 3\n    def __init__(self):\n        self.x = 1\n"
               + "".join("    def m%d(self, a=%d):\n        return self.x + a  # %s\n        y = '%s'\n" % (i, i, i, "q\\n" * 90) for i in range(20))
               + "def f(k):\n    return A().m7() + k\nR = [f(1), A.n, A().m19()]\n")
        self.assertGreater(len(bundle.pieces(src)), 2)
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "A84ZZ.py"), "w") as f:
                f.write(bundle.chop(src))
            with open(os.path.join(d, "A84ZY.py"), "w") as f:
                f.write(bundle.chop(src + "raise MemoryError()\n"))
            code = ("import sys; sys.path[:0] = [%r]\n" + bundle.hook()
                    + "from A84ZZ import R\nprint(R, sys.modules['A84ZZ']._T)\n"
                    "try:\n import A84ZY\nexcept MemoryError: print('A84ZY' in sys.modules)\n") % d
            out = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=60)
            self.assertEqual(out.stdout, "[9, 3, 20] None\nFalse\n", out.stderr)

    def test_short_names_and_long_lines_change_nothing(self):
        src = ("K = 1\n\ndef f(alpha, beta=2, *rest):\n    import sys\n    total = alpha + beta\n    for value in rest:\n"
               "        total += value\n    if total:\n        pass\n    def inner(gamma):\n        nonlocal total\n"
               "        total += gamma + K\n        return [item * total for item in rest]\n    try:\n        raise ValueError(3)\n"
               "    except ValueError as error:\n        total += error.args[0]\n    return inner(alpha), sys.maxsize > 0\n"
               "\ndef g():\n    global K\n    K = 5\n    a = K\n    return a\n")
        out = bundle.compact(bundle.shorten(src))
        old, new = {}, {}
        exec(src, old)
        exec(out, new)
        for call in ("f(1, 2, 3, 4)", "f(1, beta=5)", "g()", "K"):
            self.assertEqual(eval(call, old), eval(call, new))
        self.assertIn("beta=2", out)            # (it can be given by name)
        for n in ("alpha", "total", "value", "gamma", "item", "error)"):
            self.assertNotIn(n, out)
        self.assertLess(out.count("\n"), src.count("\n") - 5)

    def test_a_bundle_needs_only_the_ones_before_it(self):
        # an import of a module that comes in a later bundle would load that module twice (11 KB more, 2026-12-23)
        import ast
        have = set()
        for prog, label, mods in bundle.BUNDLES:
            have |= set(mods)
            for m in mods:
                for n in ast.parse(bundle.read_root(m)).body:
                    for i in bundle.imported(n):
                        self.assertTrue(i[:3] != "A84" or i in have, m + " imports " + i + " too early")

    def test_boots_from_bundles(self):
        self.assertIn("LOADED " + repr([b[0] for b in bundle.BUNDLES]), self.boot())

    def test_missing_or_too_big_bundle_falls_back(self):
        for prog, label, mods in bundle.BUNDLES:
            self.assertNotIn("'" + prog + "'", self.boot(drop=prog).split("LOADED")[1])
            self.assertNotIn("'" + prog + "'", self.boot(break_one=prog).split("LOADED")[1])

    def test_no_bundle_loads_one_of_its_own_modules_again(self):
        text = dict(bundle.build())["A84B5"]
        self.assertIn("make_frame", text)
        self.assertNotIn("whole('A84CM'", text.replace('"', "'"))

    def test_covers_every_module_the_boot_loads(self):
        p = subprocess.run([sys.executable, "-B", "-c", "import ARCH84, sys\nprint('LOADED', *[n for n in sys.modules if n[:3] == 'A84'])"],
                           input="", capture_output=True, text=True, timeout=60, cwd=HERE)
        have = {m for b in bundle.BUNDLES for m in b[2]}
        loaded = set(p.stdout.split("LOADED")[1].split())
        # those: saving on exit; and what stands in for the calculator on a PC
        self.assertEqual(loaded - have - {"A84CM", "A84CV", "A84CY", "A84SW"} - {"A84MS", "A84PT"}, set())

    def test_the_greeting_is_dropped_after_login_and_comes_back_on_demand(self):
        with tempfile.TemporaryDirectory() as d:
            for prog, text in bundle.build():
                with open(os.path.join(d, prog + ".py"), "w") as f:
                    f.write(text)
            code = ("import sys; sys.path[:0] = [%r, %r]\n" + bundle.hook() + "import A84B1, A84B2 as b\n"
                    "import A84CD\n"
                    "assert hasattr(b, 'cmd_neofetch') and b._once['A84NF']\n"
                    "A84CD.unload('neofetch', 'A84NF')\n"
                    "assert not hasattr(b, 'cmd_neofetch') and not 'A84NF' in b._once\n"
                    "assert callable(A84CD.COMMANDS['ls']) and 'A84NF' not in sys.modules\n"
                    "assert A84CD." + bundle.shared().get("load_command", "load_command") + "('neofetch') is not None\n"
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
                    code = ("import sys; sys.path[:0] = [%r]\n" + bundle.hook() + "import A84B7, %s\n"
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


class SharedNameTests(unittest.TestCase):
    def test_names_txt_is_safe(self):
        # after a change: python3 tools/bundle.py --names
        import bundle
        ok, used = bundle.may_change()
        new = bundle.shared()
        self.assertGreater(len(new), 200)
        self.assertEqual(sorted(set(new) - ok), [], "these must keep their names now: run tools/bundle.py --names")
        self.assertEqual(len(set(new.values())), len(new))
        self.assertEqual(sorted(set(new.values()) & used), [], "used in a program already")

    def test_the_same_change_everywhere(self):
        import bundle
        src = "from A84ST import StorageError as E\ndef f(vfs_rename, k=1):\n global AWAY\n AWAY = g(vfs_rename=2).vfs_rename\n"
        n = bundle.shared()
        out = bundle.common(src)
        for x in ("StorageError", "vfs_rename", "AWAY"):
            self.assertNotIn(x, out)
        self.assertEqual(out.count(n["vfs_rename"]), 3)
        self.assertEqual(bundle.common(src, known=n), bundle.ast.unparse(bundle.ast.parse(src)))


if __name__ == "__main__":
    unittest.main()
