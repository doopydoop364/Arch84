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
    def test_the_copy_of_the_launcher_has_a_valid_name(self):
        self.assertTrue(evo_usb.is_valid_evo_python_name(deploy.BAK_LAUNCHER))
        self.assertFalse(evo_usb.is_valid_evo_python_name("ARCH84BAK"))   # why it is not called that

    def test_no_module_knows_a_second_system(self):
        for n in deploy.MODULES + [deploy.LAUNCHER]:
            self.assertNotIn("BAK", source(n), n)

    def test_archive_modules_flag_keeps_only_the_launcher_in_ram(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"), "--dry-run",
                            "--archive-modules", "--no-bak"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = [l.split() for l in p.stdout.splitlines() if l.strip()]
        ram = [r[1] for r in rows if r[0] == "RAM"]
        arc = [r[1] for r in rows if r[0] == "ARC*"]
        self.assertEqual(ram, [deploy.LAUNCHER])
        self.assertEqual(sorted(arc), sorted(deploy.MODULES + [deploy.BAK_LAUNCHER]))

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
            both = ["--archive-modules", "--no-bak", "--bundle"]
            deploy._main(both)
            self.assertEqual(e.sent[-2:], ["ARC84BAK", "ARCH84"])
            self.assertEqual(e.mem["ARC84BAK"], e.mem["ARCH84"])
            self.assertIn(b"_BUNDLES = (('A84B1'", e.mem["ARC84BAK"])
            self.assertEqual([n for n in e.sent if n.endswith("BAK")], ["ARC84BAK"])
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
                deploy._main(both)
        finally:
            quiet.__exit__(None, None, None)
            sys.modules["evo_usb"] = real

    def test_dry_run_lists_everything(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"), "--dry-run"],
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        for n in deploy.MODULES + [deploy.LAUNCHER]:
            self.assertIn(n, p.stdout)

    def test_selective_dry_run_lists_only_requested_modules(self):
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"),
                            "--dry-run", "--archive-modules", "--no-bak",
                            "--separate", "--only", "A84SH,A84CP"], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(p.stdout.splitlines(), ["ARC*  A84SH", "ARC*  A84CP"])

    def test_here_the_older_build_is_not_sent(self):
        # too large for TI's Python App since Dec 27: the frozen branch has the one that fits
        p = subprocess.run([sys.executable, os.path.join(HERE, "deploy.py"), "--archive-modules", "--bundle"], capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (1, ""))
        self.assertIn("git switch ti-python-app", p.stderr)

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
