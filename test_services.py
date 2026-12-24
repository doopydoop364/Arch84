#!/usr/bin/env python3
"""systemctl, journalctl, logger, and services at boot."""
import unittest

from test_arch84 import mk, run

UNIT = "[Unit]\nDescription=Say hello\n\n[Service]\nType=oneshot\nExecStart=echo hello\nExecStart=touch /tmp/ran\n%s\n[Install]\nWantedBy=multi-user.target\n"
D = "/etc/systemd/system/"


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        for d in ("/etc/systemd", "/etc/systemd/system"):
            self.sh.vfs.mkdir(d)

    def unit(self, name, extra="", text=UNIT):
        self.sh.vfs.write(D + name + ".service", text % extra if "%" in text else text)

    def r(self, cmd):
        out = run(self.sh, self.t, cmd)
        return out, self.sh.status

    def test_start_and_status(self):
        self.unit("a", "RemainAfterExit=yes\nExecStop=rm /tmp/ran\n")
        self.assertEqual(self.r("systemctl is-active a"), ("inactive\n", 3))
        self.assertEqual(self.r("systemctl start a"), ("", 0))
        self.assertTrue(self.sh.vfs.isfile("/tmp/ran"))
        out, st = self.r("systemctl status a")
        self.assertEqual(st, 0)
        self.assertIn("* a.service - Say hello\n   Loaded: loaded (" + D + "a.service; disabled)\n   Active: active (exited)", out)
        self.assertIn(" a: hello\n", out)
        self.r("systemctl stop a")
        self.assertFalse(self.sh.vfs.isfile("/tmp/ran"))
        self.assertEqual(self.r("systemctl is-active a.service")[1], 3)
        self.assertIn("Stopped a.service.", self.r("journalctl")[0])

    def test_failures(self):
        self.unit("bad", text="ExecStart=false\nExecStart=touch /tmp/no\n")
        self.unit("ok", text="ExecStart=-false\nExecStart=echo fine\n")
        self.assertEqual(self.r("systemctl start bad"), ("Job for bad.service failed. See 'systemctl status bad'.\n", 1))
        self.assertFalse(self.sh.vfs.isfile("/tmp/no"))
        self.assertEqual(self.r("systemctl start ok"), ("", 0))
        self.assertEqual(self.r("systemctl --failed"), ("* bad.service  failed\n1 units listed.\n", 0))
        self.assertEqual(self.r("systemctl is-failed bad"), ("failed\n", 0))
        self.assertEqual(self.r("systemctl status bad")[1], 3)
        self.r("systemctl reset-failed")
        self.assertEqual(self.r("systemctl --failed")[0], "0 units listed.\n")
        self.assertEqual(self.r("systemctl start nope"), ("Unit nope.service not found.\n", 5))
        self.assertEqual(self.r("systemctl status nope"), ("Unit nope.service could not be found.\n", 4))
        self.assertEqual(self.r("systemctl dance a"), ("systemctl: Unknown command verb 'dance'\n", 1))
        self.assertEqual(self.r("systemctl start")[1], 1)

    def test_enable_runs_it_at_boot(self):
        self.unit("a")
        self.unit("b", text="ExecStart=false\nWantedBy=multi-user.target\n")
        self.unit("c", text="ExecStart=true\n")
        self.assertIn("Created symlink", self.r("systemctl enable a b")[0])
        self.assertEqual(self.r("systemctl enable c")[1], 1)
        self.assertEqual(self.r("systemctl is-enabled a; systemctl is-enabled c")[0], "enabled\ndisabled\n")
        self.sh.vfs.remove("/tmp/ran") if self.sh.vfs.isfile("/tmp/ran") else None
        __import__("A84BT").startup(self.sh)
        self.assertTrue(self.sh.vfs.isfile("/tmp/ran"))
        self.assertEqual(self.r("systemctl --failed")[0], "* b.service  failed\n1 units listed.\n")
        self.assertIn("Removed", self.r("systemctl disable a")[0])
        self.assertEqual(self.r("systemctl is-enabled a")[1], 1)
        self.sh.vfs.remove(D + "b.service")
        __import__("A84BT").startup(self.sh)                           # enabled, but gone: a warning, and the shell still starts
        self.assertEqual(self.r("echo ok")[0], "ok\n")

    def test_a_service_cannot_leave_or_change_the_shell(self):
        self.unit("a", text="ExecStart=exit 3\n")
        self.unit("b", text="ExecStart=cd /; X=5; export Y=6\n")
        cwd = self.sh.cwd
        self.r("systemctl start a b")
        self.assertTrue(self.sh.running)
        self.assertEqual(self.sh.cwd, cwd)
        self.assertEqual(self.r("echo $X$Y")[0], "\n")

    def test_journal(self):
        self.assertEqual(self.r("journalctl")[0], "-- No entries --\n")
        self.r("logger one; logger -t me two; echo three | logger")
        out = self.r("journalctl")[0]
        self.assertEqual([ln.split(" ", 1)[1] for ln in out.strip().split("\n")], ["evo: one", "me: two", "evo: three"])
        self.assertEqual(self.r("journalctl -r -n 1")[0].split(" ", 1)[1], "evo: three\n")
        self.assertEqual(self.r("journalctl -u me")[0].split(" ", 1)[1], "me: two\n")
        for i in range(300):
            self.r("logger line number %d" % i)
        self.assertLessEqual(self.sh.vfs.size("/var/log/journal"), 4100)
        self.assertIn("number 299", self.r("journalctl -n 1")[0])
        self.assertEqual(self.r("journalctl --vacuum-size=0; journalctl")[0], "-- No entries --\n")
        self.assertIn("[  OK  ]", self.r("journalctl -b")[0])


if __name__ == "__main__":
    unittest.main()
