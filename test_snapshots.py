"""Snapshots (A84D2): an earlier state of all files, whatever is saved, deleted or written later."""
import random
import unittest

from test_arch84 import mk, run
from test_pacman import pkg_text
import A84FS
import A84D2
from A84BL import used_ids
from A84MS import MemStorage
from A84ST import StorageError

BIG = "".join("line %d of a larger file\n" % i for i in range(300))


class Cut(BaseException):
    pass


class Lists(dict):
    cut = None

    def pop(self, name, *a):
        if self.cut:
            self.cut()
        return dict.pop(self, name, *a)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.st = MemStorage()
        self.start()

    def start(self):
        self.st.kept = self.st.blob_saved = None        # (a restart remembers nothing)
        self.sh, self.t = mk(self.st)

    def r(self, *lines):
        for l in lines:
            out = run(self.sh, self.t, l)
        return out

    def big(self, name, text=BIG):
        self.sh.vfs.write("/home/evo/" + name, text)
        self.assertTrue(self.sh.vfs.externalize("/home/evo/" + name))

    def test_a_file_comes_back(self):
        self.big("b")
        self.assertEqual(self.r("echo one > a", "snapshot create the first"), "snapshot 1\n")
        self.r("echo two > a", "rm b", "sync")
        for i in range(5):                          # (the numbers of the lists of b must not be used again)
            self.big("n%d" % i, BIG.replace("line", "text%d" % i))
            self.r("sync")
        self.start()
        self.assertIn("the first", self.r("snapshot"))
        self.assertEqual(self.r("snapshot show 1 a"), "one\n")
        self.assertEqual(self.r("snapshot show 1 b"), BIG)
        out = self.r("snapshot diff 1").split("\n")
        self.assertIn("c /home/evo/a", out)
        self.assertIn("- /home/evo/b", out)
        self.assertIn("+ /home/evo/n0", out)
        self.r("snapshot restore 1 a b", "sync")
        self.start()
        self.assertEqual(self.r("cat a"), "one\n")
        self.assertEqual(self.r("cat b"), BIG)
        self.assertEqual(self.r("cat n4"), BIG.replace("line", "text4"))

    def test_all_goes_back_and_forward_again(self):
        self.big("b")
        self.r("mkdir d; echo 1 > d/x", "snapshot create")
        self.r("rm -r d b; echo new > y", "cd /home/evo")
        self.assertIn("snapshot 2", self.r("snapshot restore 1"))
        self.assertEqual(self.r("cat d/x; ls y 2>/dev/null"), "1\n")
        self.start()
        self.assertEqual(self.r("cat b"), BIG)
        self.r("snapshot restore 2")
        self.assertEqual(self.r("cat y; ls d 2>/dev/null; ls b 2> /dev/null"), "new\n")
        self.assertIn("before going back to 1", self.r("snapshot"))

    def test_delete_gives_the_room_back(self):
        self.r("sync")
        before = {n: len(e) for n, e in self.st.d.items()}
        self.big("b")
        self.r("snapshot create", "snapshot create", "rm b", "sync")
        ids = [n for n, e in self.st.d.items() if n[0] == "X" and len(e) > 3]
        self.assertGreater(len(ids), 10)
        self.r("snapshot delete 1", "sync")
        self.assertEqual([n for n, e in self.st.d.items() if n[0] == "X" and len(e) > 3], ids)   # (2 needs them)
        self.r("snapshot delete 2")
        self.assertEqual([n for n, e in self.st.d.items() if n[0] == "X" and len(e) > 3], [])
        self.assertEqual({n for n in self.st.d if n[0] == "V"}, {"VIX"})
        self.assertIn("no snapshots", self.r("snapshot"))

    def test_nothing_is_forgotten(self):
        # lists written since the last save and not used any more: the next save empties them, whatever snapshots do
        self.big("b")
        self.r("snapshot create", "snapshot create")
        for line in ("snapshot delete 1", "snapshot restore 2 b", "snapshot restore 2"):
            self.big("x")
            self.big("x", BIG.upper())
            self.r(line, "sync")
            self.assertNotIn("leftover", self.r("fsck"), line)
        self.assertEqual(self.r("cat b"), BIG)

    def test_fsck_leaves_them_alone(self):
        self.big("b")
        self.r("snapshot create", "rm b", "sync", "sync -f")
        self.assertIn("no problems", self.r("fsck -r"))
        self.assertEqual(self.r("snapshot show 1 b"), BIG)

    def test_a_damaged_one_blocks_nothing(self):
        self.big("b")
        self.r("snapshot create", "snapshot create", "rm b", "sync")
        self.st.d["VU0100"][0] = 5.5
        self.start()
        self.r("echo x > a")
        self.big("c")
        self.assertEqual(self.r("sync >/dev/null; echo $?"), "0\n")
        self.assertIn("damaged", self.r("snapshot show 1 b"))
        self.assertEqual(self.r("snapshot show 2 b"), BIG)
        self.assertEqual(self.r("snapshot delete 1; echo $?"), "0\n")
        self.st.d["VIX"][0] = 5.5
        self.start()
        self.big("d")
        self.assertEqual(self.r("sync >/dev/null; echo $?"), "0\n")
        self.assertIn("damaged", self.r("snapshot"))
        self.r("fsck -r")
        self.assertIn("no snapshots", self.r("snapshot"))
        self.assertEqual({n for n in self.st.d if n[0] == "V"}, set())
        self.assertEqual(self.r("cat c d"), BIG * 2)

    def test_archives_belong_to_it(self):
        self.r("mkdir p; echo in the archive > p/f; archive create old p", "snapshot create", "archive extract old", "rm -r p")
        self.r("mkdir q; echo other > q/f; archive create new q", "fsck -r")
        self.r("snapshot restore 1")
        self.start()
        self.assertIn("old: ok", self.r("archive check old"))
        self.r("archive extract old")
        self.assertEqual(self.r("cat p/f"), "in the archive\n")
        self.r("snapshot restore 2")
        self.assertIn("new: ok", self.r("archive check"))

    def test_the_archive_is_full(self):
        # after any number of lists nothing more fits: the session goes on, and what was there is still good
        self.big("b")
        self.r("snapshot create one", "echo 2 > a", "rm b", "sync")
        base = {n: list(e) for n, e in self.st.d.items()}
        for line in ("create two", "delete 1", "restore 1"):
            for n in range(40):
                self.st.d = {k: list(e) for k, e in base.items()}
                self.start()
                left = [n]
                put = self.st.put

                def full(name, e):
                    if left[0] == 0:
                        raise RuntimeError("archive full")
                    left[0] -= 1
                    put(name, e)
                self.st.put = full
                out = self.r("snapshot " + line)
                self.st.put = put
                es = [e[0] for e in A84D2.entries(self.st)]
                if line[0] != "d" and "full" in out:
                    self.assertEqual({x for x in self.st.d if x[0] == "V" and x[1:3] == "02"} if 2 not in es else set(), set())
                self.assertEqual(self.r("cat a 2>/dev/null; sync; echo $?")[-2:], "0\n")
                if line[0] == "d":
                    self.r("snapshot delete 1")
                    self.assertIn("no snapshots", self.r("snapshot"))
                    self.assertEqual({x for x in self.st.d if x[0] == "V"}, {"VIX"})
                else:
                    self.assertEqual(self.r("snapshot show 1 b"), BIG, (line, n))
                self.start()
                self.assertTrue(self.sh.k.sync_ok)

    def test_pacman_makes_one_that_undoes_it(self):
        self.st.auto_snap = True
        self.sh.vfs.write("/tmp/hi.ar84", pkg_text("hi", "1.0", [("F", "/usr/share/hi", "hello\n")]))
        out = self.r("pacman -U --noconfirm /tmp/hi.ar84")
        self.assertIn("snapshot 1 made", out)
        self.assertIn("before pacman -U", self.r("snapshot"))
        self.assertEqual(self.r("cat /usr/share/hi"), "hello\n")
        self.r("pacman -R --noconfirm hi")
        self.r("snapshot restore 2")
        self.assertEqual(self.r("cat /usr/share/hi"), "hello\n")
        self.r("snapshot restore 1")
        self.assertFalse(self.sh.vfs.exists("/usr/share/hi"))
        self.assertFalse(self.sh.vfs.exists("/var/lib/pacman/pacman.lock"))
        self.assertIn("no problems", self.r("fsck"))

    def test_not_while_packages_change(self):
        self.r("snapshot create")
        from A84TR import Transaction
        tx = Transaction(self.sh.vfs)
        for c in ("create", "delete 1", "restore 1"):
            self.assertIn("being changed", self.r("snapshot " + c))
        tx.rollback()

    def test_power_goes_at_any_moment(self):
        self.big("b")
        self.r("echo 1 > a", "snapshot create one", "echo 2 > a", "rm b")
        self.big("c", BIG.upper())
        self.r("sync")
        base = {n: list(e) for n, e in self.st.d.items()}
        for line in ("snapshot create two", "snapshot delete 1", "snapshot restore 1"):
            n = 0
            while True:
                self.st.d = Lists({k: list(e) for k, e in base.items()})
                self.start()
                left = [n]
                put = self.st.put

                def count():
                    if left[0] == 0:
                        raise Cut()
                    left[0] -= 1

                def cut(name, e):
                    count()
                    put(name, e)
                self.st.put = cut
                self.st.d.cut = count
                done = True
                try:
                    self.sh.vfs.uid = 0
                    A84D2.cmd_snapshot(self.sh, line.split()[1:])
                except Cut:
                    done = False
                finally:
                    self.st.put = put
                    self.st.d.cut = None
                self.start()
                self.assertTrue(self.sh.k.sync_ok, (line, n))
                now = self.r("cat a")
                es = [e[0] for e in A84D2.entries(self.st)]
                self.assertEqual(1 in es, line[9] != "d" or n == 0, (line, n))
                self.assertEqual(now, "1\n" if line[9] == "r" and done else now)
                self.assertIn(now, ("1\n", "2\n"))
                self.assertEqual(self.r("cat c 2>/dev/null") if now == "2\n" else self.r("cat b"), BIG.upper() if now == "2\n" else BIG)
                for i in es:
                    out = self.r("snapshot show %d a; snapshot show %d %s" % (i, i, "b" if i == 1 else "c"))
                    self.assertEqual(out, "1\n" + BIG if i == 1 else "2\n" + BIG.upper(), (line, n, i))
                self.big("later", BIG[::-1] + "\n")
                self.r("sync", "snapshot create", "fsck -r")
                self.start()
                if 1 in es:
                    self.assertEqual(self.r("snapshot show 1 b"), BIG, (line, n))
                self.assertEqual(self.r("cat later"), BIG[::-1] + "\n")
                if done:
                    break
                n += 1
            self.assertGreaterEqual(n, 5)

    def test_a_lot_at_random(self):
        rng = random.Random(5)
        want = {}
        snaps = {}
        for step in range(150):
            c = rng.randrange(9)
            name = "f%d" % rng.randrange(6)
            if c < 4:
                want[name] = "%d %d\n" % (step, rng.random() * 1e9) * rng.choice((1, 40, 200))
                self.sh.vfs.write("/home/evo/" + name, want[name])
                self.sh.vfs.externalize("/home/evo/" + name)
            elif c == 4 and name in want:
                self.r("rm " + name)
                del want[name]
            elif c == 5:
                self.r("sync")
            elif c == 6 and len(snaps) < 6:
                snaps[int(self.r("snapshot create").split()[1])] = dict(want)
            elif c == 7 and snaps:
                n = rng.choice(list(snaps))
                self.r("snapshot delete %d" % n)
                del snaps[n]
            elif c == 8 and snaps:
                self.r("sync")
                self.start()
                n = rng.choice(list(snaps))
                for f, t in snaps[n].items():
                    self.assertEqual(self.r("snapshot show %d %s" % (n, f)), t, (step, n, f))
            for f, t in want.items():
                self.assertEqual(self.sh.vfs.read("/home/evo/" + f), t, (step, f))

    def test_only_five_automatic_ones_stay(self):
        self.r("snapshot create mine")
        for i in range(7):
            A84D2.create(self.sh, "pacman %d" % i, 1)
        self.assertEqual([A84D2.text_of(self.st, e[0]) for e in A84D2.entries(self.st)],
                         ["mine"] + ["pacman %d" % i for i in range(2, 7)])

    def test_without_a_clock_the_new_one_stays(self):
        self.sh.vfs.clk = 200000000
        for i in range(5):
            A84D2.create(self.sh, "dated", 1)
        self.sh.vfs.clk = None
        n = A84D2.create(self.sh, "no date", 1)
        self.assertIn(n, [e[0] for e in A84D2.entries(self.st)])
        self.assertEqual(A84D2.text_of(self.st, n), "no date")

    def test_text_in_any_language(self):
        self.r("snapshot create Caf\u00e9", "snapshot create " + "\u00e9" * 300)
        self.assertEqual(A84D2.text_of(self.st, 1), "Caf\u00e9")
        self.assertTrue(set(A84D2.text_of(self.st, 2)) <= {"\u00e9"})

    def test_who_may_and_what_it_says(self):
        self.assertIn("usage", self.r("snapshot what"))
        self.assertIn("no snapshot 7", self.r("snapshot diff 7"))
        self.sh.vfs.uid = 1000
        self.assertIn("root", self.r("snapshot create"))
        self.sh.vfs.uid = 0


if __name__ == "__main__":
    unittest.main()
