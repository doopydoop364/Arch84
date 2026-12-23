"""Commands that could lose data or shut Arch84 by accident.
Run: python3 test_safety.py"""
import os
import sys
import unittest
import A84BT

import testutil
from A84FS import HOME
from A84KN import Kernel
from A84SH import Shell


class Term:
    def __init__(self):
        self.text = ""
        self.feed = []

    def write(self, t, *more):
        self.text += t

    post = write

    def readline(self, prompt, ed):
        if not self.feed:
            raise EOFError
        return self.feed.pop(0)

    def safe_key(self, tick):
        return False

    def echo(self, t):
        pass

    def busy(self):
        pass

    def close(self):
        pass


def shell(files=None):
    k = Kernel(testutil.ti_store(testutil.FakeTI()))
    A84BT.boot(k)
    sh = Shell(k, Term())
    for p, text in (files or {}).items():
        sh.vfs.write(p, text)
    return sh


def run(sh, line):
    sh.term.text = ""
    sh.execute(line)
    return sh.term.text


class LeaveTests(unittest.TestCase):
    def test_startup_file_cannot_shut_down_in_any_position(self):
        for line in ("true; exit", "true && poweroff", "true; reboot", "false || exit", "alias q=exit\nq"):
            sh = shell({HOME + "/.profile": line + "\nexport OK=1\n"})
            sh.term.feed = ["export PROMPT_SEEN=1"]
            sh.run()
            self.assertEqual(sh.k.env.get("PROMPT_SEEN"), "1", line)
            self.assertEqual(sh.k.env.get("OK"), "1", line)
            self.assertFalse(sh.reboot, line)
            self.assertIn("errors", sh.term.text)

    def test_exit_ends_only_the_script_with_its_status(self):
        for body in ("echo in; exit 3\necho never\n", "echo in\nexit 3\necho never\n"):
            sh = shell({"/tmp/s": body})
            out = run(sh, "/tmp/s")
            self.assertTrue(sh.running)
            self.assertEqual(sh.status, 3)
            self.assertIn("in\n", out)
            self.assertNotIn("never", out)
            self.assertIn("after", run(sh, "/tmp/s; echo after"))       # the rest of the caller's line runs

    def test_exit_in_a_nested_script_ends_only_that_one(self):
        sh = shell({"/tmp/a": "/tmp/b\necho back $?\n", "/tmp/b": "exit 2\necho never\n"})
        self.assertEqual(run(sh, "/tmp/a"), "back 2\n")

    def test_plain_exit_in_a_script_keeps_the_last_status(self):
        sh = shell({"/tmp/s": "false\nexit\n"})
        run(sh, "/tmp/s")
        self.assertEqual(sh.status, 1)

    def test_script_cannot_reboot_or_power_off(self):
        for c in ("reboot", "poweroff"):
            sh = shell({"/tmp/s": "true; " + c + "\necho still\n"})
            out = run(sh, "/tmp/s")
            self.assertTrue(sh.running)
            self.assertFalse(sh.reboot)
            self.assertIn("still", out)

    def test_help_and_unknown_arguments_do_not_shut_down(self):
        for c in ("exit", "reboot", "poweroff"):
            for a, st in (("--help", 0), ("--nope", 1)):
                sh = shell()
                out = run(sh, c + " " + a)
                self.assertTrue(sh.running, c + a)
                self.assertFalse(sh.reboot)
                self.assertEqual(sh.status, st)
                self.assertNotEqual(out, "")

    def test_the_real_commands_still_work(self):
        for c in ("exit", "exit 0", "poweroff", "reboot"):
            sh = shell()
            run(sh, c)
            self.assertFalse(sh.running, c)


class RedirectTests(unittest.TestCase):
    def test_a_command_with_nothing_to_read_keeps_the_target(self):
        for c in ("cat", "sort", "wc", "head", "rev", "nl"):
            sh = shell({"/tmp/f": "precious\n"})
            self.assertIn("/tmp/f kept", run(sh, c + " > /tmp/f"), c)
            self.assertNotEqual(sh.status, 0, c)
            self.assertEqual(sh.vfs.read("/tmp/f"), "precious\n", c)

    def test_output_that_was_written_is_not_undone(self):
        sh = shell({"/tmp/f": "old\n", "/tmp/a": "new\n"})
        run(sh, "cat /tmp/a - > /tmp/f")
        self.assertEqual(sh.vfs.read("/tmp/f"), "new\n")

    def test_a_search_without_hits_still_empties_the_target(self):
        sh = shell({"/tmp/f": "old\n", "/tmp/a": "x\n"})
        run(sh, "grep nope /tmp/a > /tmp/f")
        self.assertEqual(sh.vfs.read("/tmp/f"), "")

    def test_a_normal_redirect_still_replaces(self):
        sh = shell({"/tmp/f": "old\n"})
        run(sh, "echo new > /tmp/f")
        self.assertEqual(sh.vfs.read("/tmp/f"), "new\n")
        run(sh, "true > /tmp/f")
        self.assertEqual(sh.vfs.read("/tmp/f"), "")
        run(sh, "echo x | cat > /tmp/f")
        self.assertEqual(sh.vfs.read("/tmp/f"), "x\n")


class TypoTests(unittest.TestCase):
    def test_a_mistyped_command_loads_nothing(self):
        import subprocess
        code = ("import sys; sys.path.insert(0, %r)\nfrom testutil import *\nfrom A84KN import Kernel\nfrom A84SH import Shell\n"
                "from A84ST import MemStorage\n"
                "class T:\n def __getattr__(self, n): return lambda *a, **k: None\n"
                "sh = Shell(Kernel(MemStorage()), T())\n"
                "for c in ('nosuch', './nosuch', '/etc', '/etc/none/x'):\n sh.execute(c); assert sh.status == 127, c\n"
                "assert not [m for m in sys.modules if m in ('A84SL', 'A84SR', 'A84SX', 'A84SG', 'A84SM', 'A84SV', 'A84SB', 'A84SP')]\n"
                "sh.execute('echo \\'exit 4\\' > s'); sh.execute('./s'); assert sh.status == 4\n") % os.path.dirname(os.path.abspath(__file__))
        p = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
