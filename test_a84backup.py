"""tools/a84backup.py: back up and restore the saved lists. Run: python3 test_a84backup.py"""
import contextlib
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
from testutil import *
import a84backup as B
import evo_usb
from A84KN import Kernel
from A84SH import Shell
from A84MS import MemStorage

# a list read from the calculator on 2026-12-22 (the meta list of a small save)
REAL = [8484.5, 2.5, 0.5, 1.5, 197.5, 1993686326.5]


def element(x):
    s = "%.17e" % x
    d = (s[0] + s[2:19]).rjust(18, "0")
    return bytes.fromhex(d)[::-1] + bytes([1, int(s[s.index("e") + 1:]) & 255, 0x23])


def container(name, nums):
    c = evo_usb
    data = b"\xe5" + b"".join(element(x) for x in reversed(nums)) + b"\0" * 9
    out = b"\xbf" + c.cbor_text("metaData") + b"\xbf" + c.cbor_text("type") + c.cbor_uint(1)
    out += c.cbor_text("name") + c.cbor_bytes(b"6\xe8" + c.token_encode_name(name)) + b"\xff"
    out += c.cbor_text("type") + c.cbor_uint(0) + c.cbor_text("len") + c.cbor_uint(len(nums))
    return out + c.cbor_text("size") + c.cbor_uint(len(data)) + c.cbor_text("data") + c.cbor_bytes(data) + b"\xff"


class Evo:
    """a calculator holding lists; everything else is the real evo_usb"""
    def __init__(self, lists):
        self.mem = {n: container(n, v) for n, v in lists.items()}
        self.sent = []
        self.die_after = None

    def __getattr__(self, n):
        if n not in ("token_encode_name", "variable_resource_name", "cbor_loads", "evo_checksum"):
            raise AssertionError("unexpected use of evo_usb." + n)
        return getattr(evo_usb, n)

    def _get_request(self, url):
        for n in self.mem:
            if url.endswith("/" + evo_usb.variable_resource_name({"type": 1, "tokName": evo_usb.token_encode_name(n)})):
                return self.mem[n]
        raise RuntimeError("calculator error on packet Z seq 4: NF (Error: NOTFOUND_SRV.)")

    def _put_var_file_to_target(self, n, data, archive):
        assert not archive
        if self.die_after is not None and len(self.sent) >= self.die_after:
            raise RuntimeError("unplugged")
        self.sent.append(n)
        self.mem[n] = data[:-2]


class BackupTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)

    def system(self, *lines):
        st = MemStorage()

        class T:
            def write(self, s): pass
            def post(self, s, pending=False): pass
            def busy(self): pass
            def clear(self): pass
        sh = Shell(Kernel(st), T())
        sh.vfs.write("/home/evo/n", "caf\xe9 \u20ac\r\n\ttab")
        sh.vfs.write("/home/evo/big", "0123456789\n" * 300)
        sh.vfs.externalize("/home/evo/big")
        for l in lines:
            sh.execute(l)
        sh.k.sync()
        return st.d

    def text(self, evo, p):
        return B.load({n: B.numbers(evo, b) for n, b in evo.mem.items()}).read(p)

    def test_automatic_backups(self):
        evo = Evo(self.system("echo one > one"))
        mine = self.d / "2026-12-24-091731"
        mine.mkdir()
        a = B.auto(evo, self.d)
        self.assertTrue(a.name.startswith("auto-"))
        self.assertEqual((a / "files/home/evo/one").read_text(), "one\n")
        self.assertEqual(B.auto(evo, self.d), a)                # nothing changed: no second copy
        for i in range(12):                                     # (older ones)
            shutil.copytree(a, self.d / ("auto-2026-01-%02d-000000" % (i + 1)))
        evo = Evo(self.system("echo two > two"))
        with mock.patch.object(B.datetime, "datetime") as dt:
            dt.now.return_value.strftime.return_value = "2099-01-01-000000"
            b = B.auto(evo, self.d)
        left = sorted(d.name for d in self.d.glob("auto-*"))
        self.assertEqual(len(left), 10)
        self.assertEqual(left[-2:], [a.name, b.name])           # the oldest went
        self.assertTrue(mine.is_dir())                          # and never one made by hand
        self.assertEqual(evo.sent, [])                          # the calculator is only read

    def clock(self):
        # each backup a second after the one before: names never clash, however fast the PC is
        p = mock.patch.object(B.datetime, "datetime")
        dt = p.start()
        self.addCleanup(p.stop)
        dt.now.return_value.strftime.side_effect = ("2099-01-01-0000%02d" % i for i in range(60))

    def test_a_damaged_save_pushes_no_good_backup_out(self):
        self.clock()
        for n, why in (("X0000", "/home/evo/big: Input/output error"), ("S0000", "damaged save: block 0")):
            with self.subTest(n):
                home = self.d / n
                evo = Evo(self.system("echo one > one"))
                a = B.auto(evo, home, keep=1)
                evo.mem[n] = container(n, [1.5] * 100)
                with self.assertRaisesRegex(ValueError, why):
                    B.auto(evo, home, keep=1)
                self.assertEqual([d.name for d in home.iterdir()], [a.name])
                B.check(evo, a)

    def test_a_damaged_newest_backup_stops_no_new_one(self):
        self.clock()

        def cut(f):
            f.write_bytes(f.read_bytes()[:50])

        def empty(f):
            f.write_bytes(b"")
        for n in ("X0000", "S0000", "A84"):
            for harm, why in ((Path.unlink, "missing"), (cut, "damaged"), (empty, "damaged")):
                with self.subTest(n, harm=harm.__name__):
                    home = self.d / (n + harm.__name__)
                    evo = Evo(self.system("echo one > one"))
                    a = B.auto(evo, home, keep=1)
                    harm(a / "lists" / (n + ".list"))
                    left = sorted(p.name for p in (a / "lists").iterdir())
                    with self.assertLogs(B.log, "WARNING") as l:
                        b = B.auto(evo, home, keep=1)
                    self.assertEqual(len(l.output), 1)
                    self.assertIn(n + ".list is " + why, l.output[0])
                    self.assertIn(str(a), l.output[0])
                    self.assertEqual(B.check(evo, b)[0], B.fetch(evo))
                    self.assertEqual(sorted(p.name for p in (a / "lists").iterdir()), left)     # kept as it was
                    with self.assertNoLogs(B.log):
                        self.assertEqual(B.auto(evo, home, keep=1), b)      # nothing changed: said once, no third copy

    def test_the_program_that_brings_the_files_back(self):
        import a84rescue
        import a84update as U

        class Calc(U.Calculator):
            def __init__(self, evo):
                self.e = evo
                self.there = {}
                self.puts = 0

            def read(self, name):
                return self.there.get(name)

            def put(self, name, text, archive=True):
                assert archive
                self.there[name] = text.encode()
                self.puts += 1
        c = Calc(Evo(self.system("echo one > one")))
        with mock.patch.object(B.auto, "__defaults__", (self.d, 10)):
            with self.assertLogs(U.log, "INFO"):
                c.save_files()
                self.assertEqual(c.puts, 2)
                c.save_files()
            self.assertEqual(c.puts, 2)             # nothing changed: the Archive is not written again
            c.there["RESTOR84"] = b"print('mine')"
            with self.assertLogs(U.log, "WARNING") as l:
                c.save_files()
            self.assertIn("another program", l.output[0])
            self.assertEqual(c.there["RESTOR84"], b"print('mine')")
        lists = {n: B.numbers(c.e, b) for n, b in c.e.mem.items()}
        data, (name, code) = a84rescue.programs(lists, "today")
        self.assertEqual((data[0], name), ("RESTOR8D", "RESTOR84"))
        D = types.ModuleType("RESTOR8D")
        exec(data[1], D.__dict__)
        got = {}
        with mock.patch.dict(sys.modules, ti_sys=mock.Mock(store_list=got.__setitem__, recall_list=got.__getitem__), ARC84BAK=mock.Mock(), RESTOR8D=D):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                exec(code, {})
        self.assertIn("Done.", out.getvalue())
        self.assertEqual({n: [int(x) for x in v] for n, v in got.items()}, {n: [int(x) for x in v] for n, v in lists.items()})
        self.assertEqual(list(got)[0], "A84")       # (not live while the rest is written)
        with self.assertRaises(ValueError):
            a84rescue.programs({"A84": [-1.5]}, "today")
        with self.assertRaises(ValueError):
            a84rescue.programs({"S%d" % i: [1.5] * 100 for i in range(90)} | lists, "today")

    def test_nothing_saved_yet(self):
        self.assertIsNone(B.auto(Evo({}), self.d))
        self.assertEqual(list(self.d.iterdir()), [])

    def test_numbers_of_a_real_list(self):
        raw = bytes.fromhex("e5" "000000502663689319010923" "000000000000007519010223" "000000000000000015010023"
                            "00000000000000005001ff23" "000000000000000025010023" "000000000000508484010323" + "00" * 9)
        c = container("A84", REAL)
        self.assertEqual(evo_usb.cbor_loads(c)["data"], raw)        # the test's encoder writes what the calculator does
        self.assertEqual(B.numbers(evo_usb, c), REAL)
        big = [1099511627775.5, 0.5, 1048576.5]
        self.assertEqual(B.numbers(evo_usb, container("S0000", big)), big)

    def test_round_trip_with_files_in_lists(self):
        e = Evo(self.system())
        self.assertTrue(any(n[0] == "X" for n in e.mem))
        raw = B.fetch(e)
        B.save(e, raw, self.d / "b")
        self.assertEqual((self.d / "b/files/home/evo/big").read_text(), "0123456789\n" * 300)
        self.assertEqual((self.d / "b/files/home/evo/n").read_bytes(), "caf\xe9 \u20ac\r\n\ttab".encode())
        new = Evo(self.system("echo other > /home/evo/n", "rm /home/evo/big"))
        back, vfs = B.check(e, self.d / "b")
        B.restore(new, back)
        self.assertEqual(new.sent[-1], "A84")
        self.assertEqual(self.text(new, "/home/evo/n"), "caf\xe9 \u20ac\r\n\ttab")
        self.assertEqual(self.text(new, "/home/evo/big"), "0123456789\n" * 300)
        cleared = Evo({})
        self.assertIsNone(B.fetch(cleared))
        B.restore(cleared, back)
        self.assertEqual(self.text(cleared, "/home/evo/big"), "0123456789\n" * 300)

    def test_damage_is_refused_and_leaves_no_backup(self):
        e = Evo(self.system())
        for n in list(e.mem):
            good = e.mem[n]
            del e.mem[n]
            if n != "A84" and not (n[0] == "S" and n not in B.fetch(Evo(self.system()))):
                with self.assertRaises(ValueError, msg=n):
                    B.fetch(e)
            e.mem[n] = good
        raw = B.fetch(e)
        x = [n for n in raw if n[0] == "X"][0]
        with self.assertRaises(Exception):
            B.save(e, dict(raw, **{x: container(x, [1.5, 2.5])}), self.d / "bad")
        self.assertEqual(os.listdir(self.d), [])
        B.save(e, raw, self.d / "b")
        f = self.d / "b/lists" / (x + ".list")
        f.write_bytes(f.read_bytes()[:-9] + b"123456789")
        with self.assertRaises(ValueError):
            B.check(e, self.d / "b")

    def test_unplugged_while_restoring_still_loads(self):
        # the backup's lists may overwrite the live ones: what matters is that running it again repairs it
        e = Evo(self.system())
        raw = B.fetch(e)
        for k in range(len(raw)):
            new = Evo(self.system("echo other > /home/evo/n"))
            new.die_after = k
            with self.assertRaises(RuntimeError):
                B.restore(new, raw)
            new.die_after = None
            B.restore(new, raw)
            self.assertEqual(self.text(new, "/home/evo/n"), "caf\xe9 \u20ac\r\n\ttab")

    def test_other_usb_errors_are_not_taken_for_missing(self):
        e = Evo({})
        e._get_request = lambda url: (_ for _ in ()).throw(RuntimeError("timeout"))
        with self.assertRaises(RuntimeError):
            B.fetch(e)


if __name__ == "__main__":
    unittest.main()
