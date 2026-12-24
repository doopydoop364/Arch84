"""tools/a84uninstall.py: take Arch84 off the calculator, and nothing else. Run: python3 test_uninstall.py"""
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import a84backup as B
import a84uninstall as U
import evo_usb
from A84FS import StorageError
from test_a84backup import BackupTests, Evo, container

THEIRS = {"BLGAME": b"import BLRUN", "A84ZZ": b"print('my own program')", "PYTHON1": b"# notes about A84"}


class Calc(Evo):
    def __init__(self, lists, programs):
        super().__init__(lists)
        self.programs = dict(programs)
        self.deleted = []
        self.stuck = None

    def split(self, url):
        for kind, mem in ((1, self.mem), (15, self.programs)):
            for n in mem:
                if url.endswith("/" + evo_usb.variable_resource_name({"type": kind, "tokName": evo_usb.token_encode_name(n)})):
                    return mem, n
        raise RuntimeError("calculator error on packet Z seq 4: NF (Error: NOTFOUND_SRV.)")

    def _get_request(self, url):
        assert url.startswith("hh01/get/hh01/xfr/var?")
        mem, n = self.split(url)
        return mem[n]

    def _put_request(self, url, payload):
        assert url.startswith("hh01/del/var?") and payload == b"\x00"
        mem, n = self.split(url)
        if n != self.stuck:
            del mem[n]
            self.deleted.append(n)


class UninstallTests(unittest.TestCase):
    system = BackupTests.system

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        for p in (mock.patch.object(B, "HOME", self.d / "backups"), mock.patch.object(B, "running", lambda: False),
                  mock.patch("usblock.usb_lock", lambda timeout: mock.MagicMock())):
            p.start()
            self.addCleanup(p.stop)
        lists = self.system("echo hello > a", "sync")
        self.theirs = {"L1": [1.0, 2.0], "X0035": [5.0, 6.0], "S0": [3.0]}
        self.calc = Calc({**lists, "SHIS0": [8485.5, 1.5, 0.5], "X0030": [8486.5, 30.5, 0.5], "S1009": [8484.5],
                          **self.theirs}, {"ARCH84": b"import A84FS", "ARC84BAK": b"import A84FSBAK", "A84FS": b"# Arch84",
                                           "A84B3": b"# A84 old bundle", "A84FSBAK": b"# A84FS", **THEIRS})
        self.said = []

    def run_it(self, *argv):
        return U.main(list(argv), self.calc, self.said.append)

    def test_looking_deletes_nothing(self):
        found = {n for k, n, r in self.run_it()}
        self.assertEqual(self.calc.deleted, [])
        self.assertTrue({"A84", "SHIS0", "X0030", "S1009", "ARCH84", "ARC84BAK", "A84B3", "A84FSBAK"} <= found)
        self.assertFalse(found & (set(THEIRS) | set(self.theirs)))
        self.assertIn("not made by Arch84, stays: A84ZZ", self.said)
        self.assertIn("not made by Arch84, stays: X0035", self.said)

    def test_only_what_arch84_made_goes_after_a_backup(self):
        self.run_it("--delete")
        self.assertEqual(set(self.calc.mem), set(self.theirs))
        self.assertEqual(self.calc.programs, THEIRS)
        self.assertEqual(self.calc.deleted[0], "A84")
        self.assertEqual(self.calc.deleted[-1], "ARCH84")
        saved = next((self.d / "backups").iterdir())
        self.assertEqual((saved / "files/home/evo/a").read_text(), "hello\n")
        self.assertEqual(self.run_it(), [])

    def test_no_backup_no_delete(self):
        for n in [n for n in self.calc.mem if n[0] == "S" and n[2:] == "000"]:
            self.calc.mem[n] = container(n, [8484.5, 7.5])
        with self.assertRaises(StorageError):
            self.run_it("--delete")
        self.assertEqual(self.calc.deleted, [])
        self.run_it("--delete", "--no-backup")
        self.assertEqual(self.calc.programs, THEIRS)

    def test_a_delete_that_does_not_work_stops(self):
        self.calc.stuck = "ARC84BAK"
        with self.assertRaises(RuntimeError):
            self.run_it("--delete")
        self.assertIn("ARCH84", self.calc.programs)

    def test_not_while_it_runs(self):
        with mock.patch.object(B, "running", lambda: True), self.assertRaises(SystemExit):
            self.run_it("--delete")
        self.assertEqual(self.calc.deleted, [])


class CommandTests(unittest.TestCase):
    """`uninstall` on the calculator, with the real bridge code"""
    def setUp(self):
        import test_net as N
        self.rig = N.Rig()
        self.addCleanup(self.rig.close)
        self.calls = []
        self.rig.bridge.uninstaller = lambda: self.calls.append(self.rig.sh.running)
        self.rig.run("echo hello > a")

    def answer(self, text):
        self.rig.sh.ask = lambda prompt: text
        return self.rig.run("uninstall")

    def settle(self, n):
        t0 = time.time()
        while len(self.calls) < n and time.time() - t0 < 5:
            time.sleep(0.01)
        time.sleep(0.1)
        self.assertEqual(len(self.calls), n)

    def test_the_computer_takes_over_when_it_was_confirmed(self):
        out = self.answer("uninstall")
        self.assertIn("Leave the cable in", out)
        self.settle(1)
        self.assertFalse(self.rig.sh.running)
        self.assertFalse(self.rig.sh.vfs.dirty)             # saved: the copy has everything
        self.assertFalse(self.rig.bridge.busy)

    def test_any_other_answer_deletes_nothing(self):
        for text in ("", "y", "yes", None):
            self.assertIn("nothing was deleted", self.answer(text))
        self.settle(0)
        self.assertTrue(self.rig.sh.running)
        self.assertIn("usage", self.rig.run("uninstall now"))

    def test_a_request_that_was_not_answered_to_the_end_deletes_nothing(self):
        real = self.rig.bridge.deliver
        self.rig.bridge.deliver = lambda *a: real(*a) and False
        self.answer("uninstall")
        self.settle(0)

    def test_a_ping_afterwards_deletes_nothing(self):
        self.rig.bridge.deliver = (lambda real: lambda *a: real(*a) and False)(self.rig.bridge.deliver)
        self.answer("uninstall")
        del self.rig.bridge.deliver
        self.rig.sh.running = True
        self.assertIn("pong", self.rig.run("ping"))
        self.settle(0)

    def test_a_failing_uninstaller_does_not_end_the_bridge(self):
        def boom():
            self.calls.append(1)
            raise RuntimeError("cable")
        self.rig.bridge.uninstaller = boom
        self.answer("uninstall")
        self.settle(1)
        self.rig.sh.running = True
        self.assertIn("pong", self.rig.run("ping"))

    def test_an_older_bridge_says_that_it_cannot(self):
        self.rig.bridge.uninstaller = None
        self.assertIn("nothing was deleted: unknown operation", self.answer("uninstall"))
        self.assertTrue(self.rig.sh.running)


if __name__ == "__main__":
    unittest.main()
