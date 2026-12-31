"""Backups of encrypted files (tools/a84backup.py, a84native.py), with records that the calculator's own C code encrypts. Run: python3 test_crypt_backup.py"""
import contextlib
import hashlib
import io
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import a84backup as B
import a84native as N
import evo_usb
import test_crypt
import test_a84backup
from test_uninstall import NativeCalc, stored

KEY = bytes(range(7, 39))
WORD = "gr\u00fcn 12"


class Calc(NativeCalc):
    """takes records as well; `cut`: unplugged after so many changes"""
    cut = None
    __spec__ = None

    def _put_request(self, url, payload):
        if self.cut is not None:
            if not self.cut:
                raise RuntimeError("unplugged")
            self.cut -= 1
        if url.startswith("hh01/del/"):
            return super()._put_request(url, payload)
        assert url.startswith("hh01/xfr/var?") and url.endswith("&memtarget=1&policy=1")
        assert evo_usb.evo_checksum(payload[:-2]) == int.from_bytes(payload[-2:], "big")
        c = evo_usb.cbor_loads(payload[:-2])
        tok = c["metaData"]["name"][:-2]
        assert evo_usb.url_encode_name_bytes(tok) in url
        self.programs["".join(chr(65 + tok[i]) if tok[i + 1] == 0xE8 else chr(47 + tok[i]) for i in range(0, len(tok), 2))] = stored(c["data"])


@unittest.skipUnless(test_crypt.CC, "needs a C compiler")
class Tests(unittest.TestCase):
    system = test_a84backup.BackupTests.system
    c = None

    @classmethod
    def setUpClass(cls):
        cls.C = type("C", (test_crypt.CryptTests,), {"runTest": lambda s: None})
        cls.C.setUpClass()
        cls.chip = cls.C()
        assert cls.C.c.arch84_key(KEY)

    @classmethod
    def tearDownClass(cls):
        cls.C.tearDownClass()

    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        for p in (mock.patch.object(B, "HOME", self.d / "backups"), mock.patch.object(B, "running", lambda: False),
                  mock.patch.object(B, "home", lambda: True), mock.patch("usblock.usb_lock", lambda timeout: mock.MagicMock())):
            p.start()
            self.addCleanup(p.stop)
        self.lists = self.system("echo geheimnis > a", "sync")

    def seal(self, name, nums, turn=0, side="C"):
        clear = bytes((0x41, 0x39, turn, len(nums))) + os.urandom(12)
        b = self.chip.seal(evo_usb.token_encode_name(name), clear, b"".join(int(x).to_bytes(5, "big") for x in nums))
        return {name + side: stored(b + N.fnv(b))}

    def records(self, lists, todo=()):
        """as A84QD.encrypt leaves them; `todo`: not converted yet"""
        salt = os.urandom(12)
        kdf = lambda w, n: hashlib.pbkdf2_hmac("sha256", w, salt, n)
        head = [8487, 2000] + list(salt) + [a ^ b for a, b in zip(KEY, kdf(WORD.encode(), 2000))] + list(kdf(KEY, 1))
        out = {"A84B": stored(N.record([8484, 3, 0, 0, 0, 0], 9)), "A84KA": stored(N.record(head))}
        out.update(self.seal("A84E", lists["A84"]))
        for n, v in lists.items():
            if n in todo:
                out[n + "A"] = stored(N.record(v))
            elif n != "A84":
                out.update(self.seal(n, v, 5, "D"))
        if todo:
            out["A84CA"] = stored(N.record([8487]))
        return out

    def calc(self, recs):
        c = Calc({}, {**recs, "MPIX": stored(b"MPX3" + bytes(80)), "EVPA": stored(b"PONG")})
        return c

    def run_it(self, calc, *argv, words=()):
        asked = []
        shutil.rmtree(self.d / "backups", ignore_errors=True)       # (its folders are named by the second)
        words = list(words)
        out = io.StringIO()
        with mock.patch.dict(sys.modules, evo_usb=calc), contextlib.redirect_stdout(out), \
                mock.patch("getpass.getpass", lambda q: asked.append(q) or words.pop(0)):
            st = B.main([str(a) for a in argv])
        self.assertEqual(words, [])
        return st, out.getvalue()

    def content(self, d):
        return b"".join(p.read_bytes() for p in Path(d).rglob("*") if p.is_file())

    def test_a_backup_stays_encrypted_and_goes_back(self):
        want = self.records(self.lists)
        for todo in ((), [n for n in self.lists if n[0] == "S"][:2]):
            recs = self.records(self.lists, todo)
            calc = self.calc(recs)
            d = self.d / ("b%d" % len(todo))
            st, said = self.run_it(calc, "backup", d, words=["no", WORD])
            self.assertIn("No key available", said)
            self.assertRegex(said, r"backed up \d+ files")
            self.assertFalse((d / "files").exists())
            self.assertNotIn(WORD, said)
            if not todo:
                self.assertNotIn(b"geheimnis", self.content(d))
            self.assertEqual(calc.deleted, [])
            # and back, over files that are not encrypted, and over nothing
            for there in ({n + "A": stored(N.record(v, 3)) for n, v in self.system("echo other > a", "sync").items()}, {}):
                new = self.calc(there)
                st, said = self.run_it(new, "restore" if there else "after-clear", d, words=[""])
                self.assertEqual({n for n in new.programs if n not in ("MPIX", "EVPA")}, set(recs))
                self.assertEqual({n: b for n, b in new.programs.items() if n in recs}, recs)
                self.assertIn("restored and read back", said)

    def test_files_only_with_the_passphrase(self):
        d = self.d / "b"
        self.run_it(self.calc(self.records(self.lists)), "backup", d, words=[""])
        self.assertEqual(self.run_it(None or evo_usb, "files", d, words=[""])[0], 1)
        self.assertFalse((d / "files").exists())
        self.run_it(evo_usb, "files", d, words=[WORD])
        self.assertEqual((d / "files/home/evo/a").read_text(), "geheimnis\n")
        self.assertEqual((d / "files").stat().st_mode & 0o77, 0)

    def test_what_is_missing_or_changed_shows(self):
        recs = {n: evo_usb.cbor_loads(b)["data"] for n, b in self.records(self.lists).items()}
        self.assertIsNone(B.reveal(evo_usb, recs, "no"))
        self.assertEqual(B.reveal(evo_usb, recs, WORD).read("/home/evo/a"), "geheimnis\n")
        used = B.fetch(self.calc({n + "A": stored(N.record(v)) for n, v in self.lists.items()}))
        x = [n for n in recs if n[0] == "X" and n[:-1] in used][0]
        for n in (x, [n for n in recs if n[0] == "S" and n[:-1] in used][0]):
            with self.assertRaisesRegex(ValueError, "missing"):
                B.reveal(evo_usb, {k: v for k, v in recs.items() if k != n}, WORD)
        b = recs[x][:20] + bytes([recs[x][20] ^ 1]) + recs[x][21:-4]
        with self.assertRaisesRegex(ValueError, "damaged"):         # (with a sum that is right)
            B.reveal(evo_usb, dict(recs, **{x: b + N.fnv(b)}), WORD)
        with self.assertRaises(ValueError):
            B.save(evo_usb, dict(recs, **{x: b + bytes(4)}), self.d / "bad")
        self.assertEqual(os.listdir(self.d), [])

    def test_clear_files_go_back_into_flash(self):
        # (until 2026-12-30 they were sent as lists, which Arch84 in flash does not read)
        clear = {n + "A": stored(N.record(v)) for n, v in self.lists.items()}
        d = self.d / "b"
        self.run_it(self.calc(clear), "backup", d)
        self.assertEqual((d / "files/home/evo/a").read_text(), "geheimnis\n")
        calc = self.calc(self.records(self.system("echo other > a", "sync")))
        st, said = self.run_it(calc, "restore", d, words=[""])
        self.assertIn("not encrypted any more", said)
        self.assertEqual({n[:-1] for n in calc.programs if n not in ("MPIX", "EVPA")}, set(B.fetch(calc)))
        self.assertEqual(B.load({n: B.numbers(calc, b) for n, b in B.fetch(calc).items()}).read("/home/evo/a"), "geheimnis\n")
        with self.assertRaises(SystemExit):
            self.run_it(calc, "after-clear", d)

    def test_unplugged_there_is_the_old_the_new_or_nothing(self):
        d = self.d / "b"
        recs = self.records(self.lists)
        self.run_it(self.calc(recs), "backup", d, words=[""])
        raw = B.check(evo_usb, d)[0]
        old = {n + "A": stored(N.record(v)) for n, v in self.system("echo other > a", "sync").items()}
        for k in range(len(old) + len(raw)):
            calc = self.calc(old)
            calc.cut = k
            with self.assertRaises(RuntimeError):
                B.restore(calc, raw)
            self.assertEqual(N.there(calc), k == 0)
            calc.cut = None
            B.restore(calc, raw)
            self.assertEqual({n: b for n, b in calc.programs.items() if n not in ("MPIX", "EVPA")}, recs)

    def test_snapshots_and_other_programs_are_not_lost(self):
        lists = self.system("echo geheimnis > a", "snapshot create one", "echo 2 > a", "sync")
        calc = self.calc(self.records(lists))
        d = self.d / "b"
        self.run_it(calc, "backup", d, words=[WORD])                # an encrypted one has them
        self.assertTrue(any(f.name[:3] == "VIX" for f in (d / "records").iterdir()))
        d2 = self.d / "b2"
        self.run_it(self.calc({n + "A": stored(N.record(v)) for n, v in self.lists.items()}), "backup", d2)
        calc = self.calc({n + "A": stored(N.record(v)) for n, v in lists.items()})      # one of clear files has not
        with self.assertRaisesRegex(SystemExit, "snapshots"):
            self.run_it(calc, "restore", d2)
        self.assertEqual(calc.deleted, [])
        with mock.patch.object(B, "home", lambda: False), self.assertRaisesRegex(SystemExit, "home screen"):
            self.run_it(calc, "restore", d2, "--drop-snapshots")
        self.assertEqual(calc.deleted, [])
        self.run_it(calc, "restore", d2, "--drop-snapshots")
        self.assertFalse([n for n in calc.programs if n[0] == "V"])
        calc.programs = {[n for n in B.check(evo_usb, d)[0] if n[0] == "X"][0]: stored(b"mine"), "MPIX": stored(b"MPX3")}
        with self.assertRaisesRegex(ValueError, "another program"):
            self.run_it(calc, "after-clear", d, words=[""])

    def test_the_automatic_one_does_not_ask(self):
        calc = self.calc(self.records(self.lists))
        with mock.patch("getpass.getpass", side_effect=AssertionError):
            a = B.auto(calc)
            self.assertEqual(a.parent, self.d / "backups")      # (never the real folder: only 10 stay there)
            self.assertEqual(B.auto(calc), a)
        self.assertNotIn(b"geheimnis", self.content(a))


if __name__ == "__main__":
    unittest.main()
