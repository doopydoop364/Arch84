"""Tests for deploy.py backups. Run: python3 test_deploy.py"""
import contextlib
import io
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import deploy
import evo_usb


def source(name):
    with open(os.path.join(HERE, name + ".py")) as f:
        return f.read()


class BackupTests(unittest.TestCase):
    def test_names_are_valid_and_distinct(self):
        names = [deploy.bak_name(n) for n in deploy.MODULES + [deploy.LAUNCHER]]
        self.assertEqual(len(set(names)), len(names))
        for n in names:
            self.assertTrue(evo_usb.is_valid_evo_python_name(n), n)
            self.assertLessEqual(len(n), 8)
            self.assertTrue(n.endswith("BAK"))
        self.assertEqual(deploy.bak_name("ARCH84"), "ARC84BAK")
        self.assertEqual(deploy.bak_name("A84FS"), "A84FSBAK")
        self.assertFalse(evo_usb.is_valid_evo_python_name("ARCH84BAK"))   # why the launcher is special

    def test_every_module_reference_is_renamed(self):
        stray = re.compile(r"\b(" + "|".join(deploy.MODULES) + r")\b")
        for n in deploy.MODULES + [deploy.LAUNCHER]:
            out = deploy.bak_source(source(n))
            self.assertTrue(out.startswith(deploy.HEADER))
            self.assertEqual(stray.findall(out), [], n)
            compile(out, n + "BAK", "exec")

    def test_original_sources_untouched_by_renaming(self):
        text = source("A84SH")
        deploy.bak_source(text)
        self.assertIn("from A84FS import", text)
        self.assertNotIn("BAK", text)

    def test_backup_system_runs_standalone(self):
        with tempfile.TemporaryDirectory() as d:
            for n in deploy.MODULES:
                with open(os.path.join(d, deploy.bak_name(n) + ".py"), "w") as f:
                    f.write(deploy.bak_source(source(n)))
            with open(os.path.join(d, "ARC84BAK.py"), "w") as f:
                f.write(deploy.bak_source(source("ARCH84")))
            # the originals must NOT be importable from here: only *BAK modules exist
            self.assertFalse(any(os.path.exists(os.path.join(d, n + ".py")) for n in deploy.MODULES))
            p = subprocess.run([sys.executable, "ARC84BAK.py"], cwd=d, timeout=60,
                               input="pwd\nmkdir x\necho hi > x/f\ncat x/f\nselftest\nexit\n",
                               capture_output=True, text=True,
                               env={"PYTHONPATH": "", "PATH": os.environ.get("PATH", ""),
                                    "PYTHONDONTWRITEBYTECODE": "1"})
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("/home/evo", p.stdout)
            self.assertIn("hi\n", p.stdout)
            self.assertRegex(p.stdout, r"selftest: (\d+)/\1 passed, 0 lowmem, 0 untested")
            self.assertNotIn("FAIL", p.stdout)
            self.assertIn("Reached target Shutdown", p.stdout)
            self.assertEqual(p.stderr, "")

    def test_archive_modules_flag_keeps_only_the_launcher_in_ram(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"), "--dry-run",
                            "--archive-modules", "--no-bak"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = [l.split() for l in p.stdout.splitlines() if l.strip()]
        ram = [r[1] for r in rows if r[0] == "RAM"]
        arc = [r[1] for r in rows if r[0] == "ARC*"]
        self.assertEqual(ram, [deploy.LAUNCHER])
        self.assertEqual(sorted(arc), sorted(deploy.MODULES))

    def test_backups_are_compared_sent_and_read_back_without_listing(self):
        class Evo:
            def __init__(self, lose=False):
                self.mem = {}
                self.sent = []
                self.lose = lose

            is_valid_evo_python_name = staticmethod(evo_usb.is_valid_evo_python_name)
            token_encode_name = staticmethod(evo_usb.token_encode_name)
            variable_resource_name = staticmethod(evo_usb.variable_resource_name)

            def list_files(self):
                raise AssertionError("listing can freeze the calculator")

            def _get_request(self, url):
                for n, data in self.mem.items():
                    item = {"type": 15, "tokName": self.token_encode_name(n), "name": n}
                    if url.endswith(self.variable_resource_name(item)):
                        return b"head" + data
                raise RuntimeError("calculator error: NF (NOTFOUND)")

            def build_payload(self, n, text):
                return text.encode()

            def evo_checksum(self, p):
                return 0

            def _put_var_file_to_target(self, n, data, archive=False):
                self.sent.append(n)
                if not self.lose:
                    self.mem[n] = data

        e = Evo()
        real = sys.modules["evo_usb"]
        sys.modules["evo_usb"] = e
        quiet = contextlib.redirect_stdout(io.StringIO())
        quiet.__enter__()
        try:
            deploy._main(["--bak-only"])
            self.assertEqual(len(e.sent), len(deploy.MODULES) + 1)
            e.sent = []
            deploy._main(["--bak-only"])
            self.assertEqual(e.sent, [])                    # nothing changed, nothing written
            e.mem["A84PXBAK"] = b"damaged"
            deploy._main(["--bak-only"])
            self.assertEqual(e.sent, ["A84PXBAK"])
            e = sys.modules["evo_usb"] = Evo()
            both = ["--archive-modules", "--no-bak", "--bundle"]
            deploy._main(both)
            self.assertEqual(e.sent[-1], "ARCH84")
            self.assertEqual(len(e.sent), len(set(e.sent)))
            e.sent = []
            deploy._main(both)
            self.assertEqual(e.sent, ["ARCH84"])            # only the small one in RAM
            e.mem["A84B7"] = e.mem["A84B1"] = b"old"
            e.sent = []
            deploy._main(both + ["--only", "A84PD"])        # it is part of the merged A84B7
            self.assertEqual(e.sent, ["A84B7"])
            sys.modules["evo_usb"] = Evo(lose=True)
            with self.assertRaises(SystemExit):
                deploy._main(["--bak-only"])
        finally:
            quiet.__exit__(None, None, None)
            sys.modules["evo_usb"] = real

    def test_dry_run_lists_everything(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"), "--dry-run"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        for n in deploy.MODULES + [deploy.LAUNCHER]:
            self.assertIn(n, p.stdout)
            self.assertIn(deploy.bak_name(n), p.stdout)

    def test_selective_dry_run_lists_only_requested_modules(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"),
                            "--dry-run", "--archive-modules", "--no-bak",
                            "--separate", "--only", "A84SH,A84CP"], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.splitlines(), ["ARC* A84SH  ->  -", "ARC* A84CP  ->  -"])

    def test_help_and_unknown_options_send_nothing(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            for a in (["--help"], ["-h"], ["--no-bak", "--help"]):
                with self.assertRaises(SystemExit) as e:
                    deploy.check_options(a)
                self.assertEqual(e.exception.code, 0)
        self.assertIn("--archive-modules", out.getvalue())
        for a in (["--hlep"], ["--no-bk"], ["A84CG"], ["--only", "A84CG", "A84SH"]):
            with self.assertRaises(SystemExit) as e:
                deploy.check_options(a)
            self.assertIn("nothing was sent", str(e.exception.code))
        self.assertIsNone(deploy.check_options(["--archive-modules", "--bundle", "--no-bak", "--only", "A84CG,A84SH"]))

    def test_selective_dry_run_rejects_unknown_name(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"),
                            "--dry-run", "--only", "X0002"],
                           capture_output=True, text=True, timeout=30)
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("distinct known program names", p.stderr)


if __name__ == "__main__":
    unittest.main()
