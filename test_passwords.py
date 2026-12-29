"""Passwords: passwd, the login, su and sudo that ask. The hash is Python's own here; on the calculator it is C and the chip
(arch84_gfx.c c_kdf), which the emulator check compares with a known answer. Run: python3 test_passwords.py"""
import hashlib
import os
import sys
import time
import types
import unittest
from unittest import mock

import A84BT
from test_arch84 import CaptureTerm, MemStorage, mk, run


def kdf(pw, salt, rounds):
    return hashlib.pbkdf2_hmac("sha256", pw, salt, rounds)


class Keys:
    # a terminal somebody types on: the lines, one per question; ^C is CLEAR on an empty line
    def __init__(self, t):
        self.t, self.lines, self.asked = t, [], []
        t.readline = self.readline

    def readline(self, prompt, ed):
        self.asked.append(prompt)
        line = self.lines.pop(0)
        for c in ["clear"] if line == "^C" else list(line) + ["enter"]:
            ed.feed(c)
            assert not ed.buf, "the password was on the screen"
        return ed.buf


class Passwords(unittest.TestCase):
    def setUp(self):
        for n, f in (("kdf", kdf), ("urandom", os.urandom)):
            p = mock.patch.object(time, n, f, create=True)
            p.start()
            self.addCleanup(p.stop)
        self.sh, self.t = mk()
        self.keys = Keys(self.t)

    def r(self, cmd, *typed):
        self.keys.lines, self.keys.asked = list(typed), []
        out = run(self.sh, self.t, cmd)
        self.assertEqual(self.keys.lines, [], out)
        return out

    def test_without_passwords_nobody_is_asked(self):
        self.assertEqual(self.r("su -c whoami; sudo whoami"), "root\nroot\n")

    def test_set_and_file(self):
        o = self.r("passwd", "geheim", "geheim")
        self.assertEqual(self.keys.asked, ["New password: ", "Retype new password: "])
        self.assertIn("updated successfully\nModes and owners count", o)
        self.assertNotIn("geheim", self.t.raw)
        self.assertEqual(self.r("cat /etc/shadow"), "cat: /etc/shadow: Permission denied\n")
        self.assertEqual(self.r("sudo cat /etc/shadow | cut -d '$' -f 1,2", "geheim"), "evo:$pbkdf2-sha256\n")
        self.assertIn("Permission denied", self.r("echo evo: > /etc/shadow"))
        self.sh.vfs.uid = 0
        f = self.sh.vfs.read("/etc/shadow").split("$")
        self.assertEqual(f[4], hashlib.pbkdf2_hmac("sha256", b"geheim", f[3].encode(), int(f[2])).hex() + ":\n")
        self.assertGreaterEqual(int(f[2]), 1000)

    def test_two_with_the_same_password_look_different(self):
        self.r("useradd ann; sudo passwd evo; sudo passwd ann", "same", "same", "same", "same", "same")
        self.sh.vfs.uid = 0
        a, b = self.sh.vfs.read("/etc/shadow").split("\n")[:2]
        self.assertNotEqual(a.split("$")[4], b.split("$")[4])

    def test_sudo(self):
        self.r("passwd", "pw", "pw")
        self.assertEqual(self.r("sudo whoami", "no", "x", "pw"), "Sorry, try again.\nSorry, try again.\nroot\n")
        self.assertEqual(self.keys.asked[0], "[sudo] password for evo: ")
        self.assertEqual(self.r("sudo whoami; sudo su -c whoami"), "root\nroot\n")          # not again for 5 minutes
        self.assertEqual(self.r("sudo -k; sudo touch /etc/no; echo $?; ls /etc/no", "a", "b", "c").split("\n")[2:4],
                         ["sudo: a password is required", "1"])
        self.assertIn("a password is required", self.r("sudo true", "^C"))
        self.assertEqual(self.r("sudo true; echo $?", "pw"), "0\n")
        self.sh.k.sudo_ok = "evo", self.sh.k.sudo_ok[1] - 301000
        self.assertEqual(self.r("sudo whoami", "pw"), "root\n")

    def test_su(self):
        self.r("useradd ann; passwd", "pw", "pw")
        self.assertEqual(self.r("su", "pw"), "su: Authentication failure\n")                 # root has none: locked
        self.assertEqual(self.r("whoami"), "evo\n")
        self.r("sudo passwd root", "pw", "top", "top")
        self.assertEqual(self.r("su -c whoami", "pw"), "su: Authentication failure\n")
        self.assertEqual(self.r("su -c whoami", "top"), "root\n")
        self.assertEqual(self.r("su; su ann; whoami", "top"), "ann\n")                       # root is not asked
        self.r("exit; exit")
        self.assertEqual(self.r("whoami"), "evo\n")

    def test_change_and_refusals(self):
        self.r("useradd ann; passwd", "one", "one")
        self.assertIn("manipulation error", self.r("passwd", "wrong"))
        self.assertIn("do not match", self.r("passwd", "one", "two", "too"))
        self.assertIn("No password has been supplied", self.r("passwd", "one", ""))
        self.assertIn("at most 64", self.r("passwd", "one", "x" * 65))
        self.assertIn("Permission denied", self.r("passwd ann"))
        self.assertIn("Permission denied", self.r("passwd -d"))
        self.assertIn("does not exist", self.r("sudo passwd bob", "one"))
        self.r("passwd", "one", "two", "two")
        self.assertEqual(self.r("sudo -k; sudo whoami", "two"), "root\n")

    def test_none_again(self):
        self.r("passwd", "pw", "pw")
        self.r("sudo passwd -d evo", "pw")
        self.assertEqual(self.r("ls /etc/passwd /etc/shadow 2> /dev/null; echo x > /etc/x; su -c whoami"), "root\n")

    def test_a_deleted_user_leaves_no_password(self):
        self.r("useradd ann; sudo passwd ann", "a", "a")
        self.r("passwd", "pw", "pw")
        self.r("sudo userdel -r ann; sudo useradd ann", "pw")
        self.assertEqual(self.r("sudo grep -c ann /etc/shadow"), "0\n")

    def boot(self, *typed, **kw):
        self.t.text = ""
        self.keys.lines, self.keys.asked = list(typed), []
        self.sh.vfs.uid = 0
        self.t.safe_key = lambda tick=None: kw.get("clear", False)
        A84BT.login(self.sh)
        self.assertEqual(self.keys.lines, [])
        return self.t.text

    def test_login(self):
        self.assertIn("login: evo (auto)", self.boot())
        self.r("passwd; echo 'echo started' >> .ashrc", "pw", "pw")
        o = self.boot("no", "^C", "", "pw")
        self.assertEqual(o.count("Login incorrect"), 3)
        self.assertLess(o.index("Login incorrect"), o.index("started"))
        self.assertNotIn("(auto)", o)
        self.assertEqual(self.sh.vfs.uid, 1000)
        # CLEAR skips the startup files, not the question
        o = self.boot("no", "pw", clear=True)
        self.assertIn("skipped", o)
        self.assertNotIn("started", o)
        self.assertEqual(self.sh.vfs.uid, 1000)

    def test_2nd_on_at_the_login_does_not_ask_for_ever(self):
        self.r("passwd", "pw", "pw")
        self.t.power = lambda: True             # (the prompt then runs poweroff: test_power_off.py)
        self.boot("^C")
        self.assertEqual(self.sh.vfs.uid, 1000)

    def test_login_with_another_name(self):
        self.r("echo USER=eve > /etc/environment; echo HOME=/home/evo >> /etc/environment")
        self.sh.k.env["USER"] = self.sh.k.who = "eve"
        self.r("passwd", "pw", "pw")
        self.sh.k.env["USER"] = "evo"
        self.assertIn("login: eve", self.boot("pw", clear=True))
        # eve is the one who may use sudo, and there is no evo beside her
        self.sh.k.sudo_ok = None
        self.assertEqual(self.r("sudo whoami; sudo useradd ann; id eve; id evo", "pw"),
                         "root\nuid=1000(eve) gid=1000(eve) groups=1000(eve),998(wheel)\nid: 'evo': no such user\n")
        self.assertIn("is needed", self.r("sudo userdel eve"))

    def test_what_archinstall_left_runs_without_asking_twice(self):
        self.r("passwd; echo 'sudo rm /etc/archinstall' > /tmp/a; sudo cp /tmp/a /etc/archinstall", "pw", "pw", "pw")
        self.boot("pw")
        self.assertEqual(self.r(". /etc/archinstall; ls /etc/archinstall 2> /dev/null"), "")

    def test_forgotten(self):
        # the record of the PC tool, read as arch84_store.c reads it
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", "mpflash", "tools"))
        from forgot_password import record
        b = record([84])
        h = 2166136261
        for c in b[:-4]:
            h = (h ^ c) * 16777619 % 2 ** 32
        self.assertEqual((b[:2], b[3], len(b), int.from_bytes(b[-4:], "little")), (b"A8", 1, 13, h))
        lists = {"PWRST": [int.from_bytes(b[4:9], "big") + 0.5]}
        ti = types.SimpleNamespace(recall_list=lists.__getitem__, del_list=lists.pop)
        self.r("useradd ann; passwd; sudo passwd ann", "pw", "pw", "pw", "a", "a")
        with mock.patch.dict(sys.modules, ti_system=ti):
            self.assertIn("password of evo is gone", self.boot())
            self.assertEqual((lists, self.sh.vfs.uid), ({}, 1000))
            self.assertEqual(self.r("sudo grep -c . /etc/shadow; sudo grep -c evo /etc/shadow"), "1\n0\n")      # (ann keeps hers)
            self.assertIn("(auto)", self.boot())

    def test_the_starter_and_the_python_app_ask_nobody(self):
        self.r("passwd", "pw", "pw")
        with mock.patch.object(A84BT, "starter", lambda: True):
            self.boot()
        self.sh.k.env["USER"] = self.sh.k.who = "evo"
        del time.kdf
        self.assertIn("No passwords without", self.boot())
        self.assertIn("only in the flash build", self.r("sudo passwd"))
        time.kdf = kdf


if __name__ == "__main__":
    unittest.main()
