#!/usr/bin/env python3
"""Users, su, sudo, and modes that count."""
import random
import unittest

from test_arch84 import mk, run


class UserTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()

    def r(self, cmd):
        return run(self.sh, self.t, cmd)

    def test_one_user_may_do_everything(self):
        self.assertEqual(self.r("echo x > /etc/x; cat /etc/x; ls /root; sudo echo hi; whoami"), "x\nhi\nevo\n")
        self.assertEqual(self.sh.vfs.uid, 0)

    def test_su_and_exit(self):
        self.r("cd /tmp; su -")
        self.assertTrue(self.sh.prompt().startswith("[root@arch84 ~]# "), self.sh.prompt())
        self.assertEqual(self.r("whoami; pwd; echo $HOME; id -u"), "root\n/root\n/root\n0\n")
        self.r("exit")
        self.assertTrue(self.sh.running)
        self.assertEqual(self.r("whoami; pwd; echo $HOME"), "evo\n/tmp\n/home/evo\n")
        self.assertEqual(self.r("su -c 'whoami; cd /; exit 3'; echo $?; whoami; pwd"), "root\n3\nevo\n/tmp\n")
        self.assertIn("does not exist", self.r("su nobody"))
        self.r("su; su evo; exit; exit")
        self.assertEqual(self.r("whoami"), "evo\n")
        self.r("exit")
        self.assertFalse(self.sh.running)

    def test_modes_count_with_a_second_user(self):
        self.assertIn("use sudo", self.r("useradd ann"))
        self.assertEqual(self.r("echo x > /etc/x"), "ash: /etc/x: Permission denied\n")
        self.assertEqual(self.r("rm /etc/profile"), "rm: cannot remove '/etc/profile': Permission denied\n")
        self.assertIn("Permission denied", self.r("ls /root") + self.r("cat /root/a"))
        self.assertIn("Permission denied", self.r("ls /home/ann"))
        self.assertIn("Permission denied", self.r("mkdir /usr/x"))
        self.assertIn("unless you are root", self.r("pacman -R tree"))
        self.assertRegex(self.r("echo mine > a; cat a; echo t > /tmp/t; stat /tmp/t | grep Uid"), "^mine\n +Uid: 1000 .evo.\n$")
        self.assertEqual(self.r("sudo touch /etc/x; ls /etc/x; sudo whoami; whoami"), "/etc/x\nroot\nevo\n")
        self.r("chmod 600 a; su - ann")
        self.assertEqual(self.r("whoami; pwd; echo hers > b; cat b"), "ann\n/home/ann\nhers\n")
        self.assertIn("Permission denied", self.r("cat /home/evo/a"))
        self.assertIn("Permission denied", self.r("echo x > /home/evo/c"))
        self.assertEqual(self.r("rm /tmp/t"), "rm: cannot remove '/tmp/t': Operation not permitted\n")
        self.assertIn("Operation not permitted", self.r("chmod 777 /home/evo/.profile"))
        self.assertIn("Operation not permitted", self.r("chown ann /home/evo/.profile"))
        self.assertEqual(self.r("sudo true"), "ann is not in the sudoers file.\n")
        self.assertEqual(self.r("chmod 400 b; echo no > b"), "ash: b: Permission denied\n")
        self.assertEqual(self.r("chmod 600 b; echo yes > b; cat b"), "yes\n")
        self.r("exit")
        self.assertIn("Permission denied", self.r("userdel ann"))
        self.assertEqual(self.r("sudo userdel -r ann; ls /home; echo x > /etc/y; cat /etc/y"), "evo/\nx\n")

    def test_accounts(self):
        self.r("useradd -G wheel bob; sudo useradd ann")
        self.assertEqual(self.r("id bob; id ann; groups bob; id -un"), "uid=1001(bob) gid=1001(bob) groups=1001(bob),998(wheel)\n"
                         "uid=1002(ann) gid=1002(ann) groups=1002(ann)\nbob wheel\nevo\n")
        self.r("su bob")
        self.assertEqual(self.r("sudo whoami; sudo -u ann whoami; whoami"), "root\nann\nbob\n")
        self.r("exit")
        for bad in ("Bad", "9x", "", "a b", "-x", "evo", "a:b"):
            self.r("sudo useradd '%s'" % bad)
            self.assertNotEqual(self.sh.status, 0, bad)
        self.assertEqual(self.r("sudo useradd ann; echo $?"), "useradd: user 'ann' already exists\n9\n")

    def test_kept_by_a_restart(self):
        self.r("useradd ann")
        self.sh.vfs.uid = 0
        __import__("A84BT").startup(self.sh)
        self.assertEqual(self.sh.vfs.uid, 1000)
        self.assertIn("Permission denied", self.r("echo x > /etc/x"))
        self.r("sync")
        self.assertEqual(self.sh.status, 0)
        self.sh.k.vfs.uid = 1000
        self.assertEqual(self.r("logger hi; journalctl | grep -c hi"), "1\n")

    def test_files_from_before_the_first_user(self):
        self.assertEqual(self.r("echo a > /tmp/a; useradd ann > /dev/null; echo b >> /tmp/a; cat /tmp/a; rm /tmp/a; ls /tmp"), "a\nb\n")

    def test_test_knows_what_is_allowed(self):
        self.r("useradd ann; echo x > f; chmod 400 f")
        self.assertEqual(self.r("s=; for o in r w x; do for f in f /etc/profile /etc /root /home/ann nosuch; do test -$o $f; s=$s$?; done; done; echo $s"),
                         "000111" + "111111" + "110111\n")
        self.assertEqual(self.r("sudo test -w /etc/profile; echo $?"), "0\n")

    def test_failing_never_changes_anything(self):
        # as ann: whatever she tries, nothing of evo's or the system's changes
        self.r("echo t > /tmp/before; echo x > /home/evo/a; useradd ann; sudo cp /home/evo/a /etc/a; su - ann")

        def picture(node, path, out):
            for n, c in node.children.items():
                p = path + "/" + n
                if p not in ("/tmp", "/home/ann"):
                    out[p] = (c.is_dir, c.m, c.data if not c.is_dir else None)
                    if c.is_dir:
                        picture(c, p, out)
            return out
        old = picture(self.sh.vfs.root, "", {})
        r = random.Random(1)
        for i in range(400):
            p, q = (r.choice(("/etc/a", "/home/evo/a", "/home/evo", "/etc", "/usr", "/etc/profile", "/tmp/a", "b", "/usr/bin/z", "/root/x"))
                    for _ in range(2))
            self.r(r.choice(("echo x > %s", "echo x >> %s", "rm -r %s", "mkdir -p %s", "touch %s", "chmod 777 %s", "chmod -R 0 %s")) % p
                   if r.random() < 0.6 else r.choice(("cp -r %s %s", "mv %s %s", "ln -s %s %s", "ln -sf %s %s", "sort %s -o %s", "sed -i s/x/y/ %s %s")) % (p, q))
        self.assertEqual(picture(self.sh.vfs.root, "", {}), old)


if __name__ == "__main__":
    unittest.main()
