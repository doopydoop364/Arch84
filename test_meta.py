"""Dates, modes and owners: kept through cp, mv, undo and saving; older versions still read the save."""
import unittest

import A84CV
import A84CY
import A84FS
from A84KN import Kernel
from A84MS import MemStorage
from test_arch84 import mk, run

NOW = 3665034           # minutes since 2020: 2026-12-20 03:54


class MetaTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.v = self.sh.vfs
        self.at(NOW)

    def at(self, minutes):
        self.v.clk = minutes * 60 - A84FS.mono_s()

    def r(self, cmd):
        return run(self.sh, self.t, cmd)

    def reload(self):
        self.sh.k.sync()
        k = Kernel(self.sh.k.storage)
        self.assertTrue(k.sync_ok, k.boot_msgs)
        self.assertTrue(A84CV.same_tree(k.vfs, self.v))
        return k.vfs

    def test_time_is_set_by_every_change_and_saved(self):
        self.r("echo a > f")
        self.assertEqual(self.v.get("/home/evo/f").t, NOW)
        self.at(NOW + 90)
        self.r("mkdir d")
        self.r("echo b >> f")
        self.at(NOW + 5000)
        self.r("touch g")
        v = self.reload()
        self.assertEqual([v.get("/home/evo/" + n).t for n in "fdg"], [NOW + 90, NOW + 90, NOW + 5000])
        self.r("touch f")
        self.assertEqual(self.reload().get("/home/evo/f").t, NOW + 5000)

    def test_without_a_clock_there_is_no_time(self):
        self.r("echo a > f")
        self.v.clk = None
        self.r("echo b > f")
        self.assertEqual(self.v.get("/home/evo/f").t, 0)
        self.assertIn("no clock", self.r("stat f"))

    def test_the_clock_of_date_and_the_next_start(self):
        self.r("date -s '2026-12-23 03:54:10'")
        self.r("echo a > f")
        self.assertIn("Modify: 2026-12-23 03:54\n", self.r("stat f"))
        self.assertIsNotNone(self.reload().clk)

    def test_a_restart_is_noticed_by_the_mark(self):
        # the chip starts at 0 again and may run past the old count: only its mark tells (time.mark, native build)
        class Clock:
            n, m = 1000, -1

            def monotonic(self):
                return self.n

            def mark(self, *v):
                if v:
                    self.m = v[0]
                return self.m
        real, A84FS._time = A84FS._time, Clock()
        try:
            for start in (1000, 99999):                 # (more than the 15 bits it keeps)
                A84FS._time.n = start
                self.r("date -s '2026-12-23 03:54:10'")
                A84FS._time.n += 60
                self.assertIn("03:55:10", self.r("date"))
                self.assertIsNotNone(self.reload().clk)
                A84FS._time.m, A84FS._time.n = -1, start + 5000
                self.assertIn("clock lost", self.r("date"))
                self.assertIsNone(self.reload().clk)
        finally:
            A84FS._time = real

    def test_chmod(self):
        self.r("echo a > f")
        for spec, want in (("755", "0755/-rwxr-xr-x"), ("u-x", "0655/-rw-r-xr-x"), ("go=", "0600/-rw-------"),
                           ("a+r,u+x", "0744/-rwxr--r--"), ("+x", "0755/-rwxr-xr-x"), ("1777", "1777/-rwxrwxrwt")):
            self.assertEqual(self.r("chmod " + spec + " f"), "")
            self.assertIn("(" + want + ")", self.r("stat f"))
        self.assertEqual(self.reload().get("/home/evo/f").m, 0o1777 + 4096 * 1000)
        self.r("chmod 644 f")
        self.assertIsNone(self.v.get("/home/evo/f").m)          # what is usual costs nothing
        for bad in ("9", "u+q", "x", "77777"):
            self.assertIn("invalid mode", self.r("chmod " + bad + " f"))
        self.assertIn("No such file", self.r("chmod 644 nope"))

    def test_chown_and_recursive(self):
        self.r("mkdir -p d/e")
        self.r("touch d/e/f")
        self.r("chown -R root:root d")
        self.r("chmod -R go-rwx d")
        self.assertIn("Uid: 0 (root)", self.r("stat d/e/f"))
        self.assertIn("(0600/", self.r("stat d/e/f"))
        self.assertIn("(0700/d", self.r("stat d/e"))
        self.assertIn("invalid user", self.r("chown nobody d"))

    def test_usual_modes(self):
        for p, want in (("/tmp", "1777/drwxrwxrwt"), ("/root", "0700/drwx------"), ("/etc", "0755/drwxr-xr-x")):
            self.assertIn(want, self.r("stat " + p))
        self.assertIn("(evo)", self.r("stat ~"))
        self.assertIn("(root)", self.r("stat /etc/hostname"))

    def test_cp_and_mv_keep_the_mode(self):
        self.r("echo a > /usr/bin/tool")
        self.assertIn("0755", self.r("stat /usr/bin/tool"))
        self.r("cp /usr/bin/tool t1")
        self.r("mv /usr/bin/tool t2")
        self.assertIn("0755/-rwxr-xr-x)\n   Uid: 1000", self.r("stat t1"))
        self.assertIn("0755/-rwxr-xr-x)\n   Uid: 0", self.r("stat t2"))
        self.r("mv t2 /usr/bin/tool")
        self.assertIsNone(self.v.get("/usr/bin/tool").m)
        self.r("echo a > plain")
        self.r("mv plain plain2")
        self.assertIsNone(self.v.get("/home/evo/plain2").m)

    def test_undo_brings_back_time_and_mode(self):
        self.r("echo a > f")
        self.r("chmod 600 f")
        tx = self.v.begin_transaction()
        self.at(NOW + 7)
        self.v.write("/home/evo/f", "new\n")
        self.r("chmod 777 f")
        tx.rollback()
        n = self.v.get("/home/evo/f")
        self.assertEqual((n.t, n.m, n.data), (NOW, 0o600 + 4096000, "a\n"))

    def test_ls_long(self):
        self.r("echo hello > a.txt")
        self.r("mkdir d")
        self.assertEqual(self.r("ls -l"), "-rw-r--r--     6 Dec20 a.txt\ndrwxr-xr-x     0 Dec20 d/\n")
        self.assertEqual(self.r("ls -l | cat"), "-rw-r--r-- 1 evo evo     6 Dec 20 03:54 a.txt\n"
                                                "drwxr-xr-x 1 evo evo     0 Dec 20 03:54 d\n")
        self.v.get("/home/evo/a.txt").t = NOW - 600000
        self.assertIn(" 2025 a.txt", self.r("ls -l"))
        self.assertIn("Oct 29  2025 a.txt", self.r("ls -l | cat"))
        for l in self.r("ls -l /").split("\n"):
            self.assertLessEqual(len(l), 32)

    def test_ls_options(self):
        self.r("echo 1 > old")
        self.at(NOW + 1)
        self.r("echo 22222 > new")
        self.at(NOW + 2)
        self.r("mkdir d")
        self.r("touch d/x")
        self.assertEqual(self.r("ls -1"), "d/\nnew\nold\n")
        self.assertEqual(self.r("ls -t"), "d/  new  old\n")
        self.assertEqual(self.r("ls -rt"), "old  new  d/\n")
        self.assertEqual(self.r("ls -S"), "new  old  d/\n")
        self.assertEqual(self.r("ls -d d"), "d/\n")
        self.assertEqual(self.r("ls -R"), ".:\nd/  new  old\n./d:\nx\n")
        self.assertIn("invalid option -- 'q'", self.r("ls -q"))
        self.assertIn("cannot access 'nope'", self.r("ls -l nope"))
        self.assertIn(".ash", self.r("ls -A"))

    def test_touch_options(self):
        self.r("touch -d '2024-02-29 12:30' f")
        self.assertIn("Modify: 2024-02-29 12:30", self.r("stat f"))
        self.r("touch g")
        self.r("touch -r f g")
        self.assertEqual(self.v.get("/home/evo/g").t, self.v.get("/home/evo/f").t)
        self.r("touch -c nope")
        self.assertFalse(self.v.exists("/home/evo/nope"))
        self.assertIn("invalid date", self.r("touch -d 2024-02-30 f"))
        self.assertIn("invalid option", self.r("touch -x f"))
        for t, want in (("202402291230", "2024-02-29 12:30"), ("2502281230.45", "2025-02-28 12:30")):
            self.assertEqual(self.r("touch -t " + t + " f"), "")
            self.assertIn("Modify: " + want, self.r("stat f"))
        for t in ("13010000", "2024", "202402301230", "abcdefgh", "202402291230.99", "20240229123"):
            self.assertIn("invalid date format '" + t + "'", self.r("touch -t " + t + " f"))
        self.assertIn("2025-02-28 12:30", self.r("stat f"))

    def test_archives_keep_them(self):
        self.r("mkdir d")
        self.r("echo a > d/f")
        self.r("ln -s f d/l")
        self.r("echo b > e")
        self.r("chmod 600 d/f e")
        self.at(NOW + 50)
        self.assertNotIn("E:", self.r("archive create x d e"))
        self.assertNotIn("E:", self.r("rm -r d e"))
        self.assertNotIn("E:", self.r("archive extract x"))
        self.assertEqual(self.r("cat d/l"), "a\n")
        for p in ("d/f", "e"):
            n = self.v.get("/home/evo/" + p)
            self.assertEqual((n.t, n.m), (NOW, 0o600 + 4096000))

    def test_a_damaged_checksum_still_gives_the_files_but_never_passes_a_save(self):
        self.r("echo a > f")
        self.sh.k.sync()
        st = self.sh.k.storage
        st.d["A84"][5] += 1
        k = Kernel(st)
        self.assertEqual(k.vfs.read("/home/evo/f"), "a\n")
        self.assertTrue(any("Damaged" in m for m in k.boot_msgs), k.boot_msgs)


if __name__ == "__main__":
    unittest.main()
