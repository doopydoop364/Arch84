"""System updates (tools/a84update.py, tools/a84release.py, A84PU): signatures, the order things are sent in, going back.
Run: python3 test_update.py. The emulated calculator's part is emu/updtest.py."""
import contextlib
import os
import re
import subprocess
import sys
import tempfile
import types
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path[:0] = [".", "tools"]
import a84release
import a84update as U
import deploy
import test_arch84 as T
import test_net as N

B1 = "1700000001.aaaaaaa"
B2 = "1700000002.bbbbbbb"
B3 = "1700000003.ccccccc"


def launcher(build):
    return "ARCH84", '_BUILD = "%s"\n' % build


def programs(build, **other):
    p = {"A84B1": "one\n", "A84C7": "two\n", "A84PX": "three\n"}
    p.update(other)
    return sorted(p.items()) + [launcher(build)]


def on_it(progs):
    """what is on a calculator with these programs"""
    return dict(progs + [("ARC84BAK", progs[-1][1])])


class Cable(Exception):
    pass


class Fake:
    """a calculator: name -> text; the cable is pulled after `stop` writes"""
    def __init__(self, files, stop=None, boots=True):
        self.files = dict(files)
        self.stop = stop
        self.boots = boots
        self.log = []
        self.at = "pyshell"
        self.saved = []

    def read(self, name):
        t = self.files.get(name)
        return None if t is None else b"\x00\x01" + t.encode() + b"\x02"

    def put(self, name, text, archive=True):
        if self.stop is not None and len(self.log) >= self.stop:
            raise U.UpdateError("cable")
        self.log.append(name)
        self.files[name] = text

    def lock(self):
        return contextlib.nullcontext()

    def save_files(self):
        assert self.at == "home"        # (it closes a running Arch84)
        self.saved.append(len(self.log))    # (how much had been sent by then)

    def leave(self):
        self.at = "home"

    def start(self):
        assert self.at == "home"
        self.at = "arch" if self.boots else "pyshell"
        return self.boots


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.key = cls.tmp.name + "/key"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", cls.key], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.store = U.Store(self.d.name, self.key + ".pub")

    def tearDown(self):
        self.d.cleanup()

    def zip(self, build, channel="testing", progs=None):
        data = a84release.make(build, channel, progs or programs(build), "0.0.9")
        return data, a84release.sign(data, self.key)


class SignatureTests(Base):
    def test_a_good_release_is_kept_and_read_again(self):
        self.store.add(*self.zip(B1))
        r = self.store.load(B1)
        self.assertEqual((r.version, r.build, r.channel), ("0.0.9", B1, "testing"))
        self.assertEqual(r.programs, programs(B1))

    def test_changed_data_another_key_and_no_key_are_refused(self):
        data, sig = self.zip(B1)
        with self.assertRaisesRegex(U.UpdateError, "signature"):
            self.store.add(data + b"x", sig)
        other = self.d.name + "/other"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", other], check=True)
        with self.assertRaisesRegex(U.UpdateError, "signature"):
            self.store.add(data, a84release.sign(data, other))
        with self.assertRaisesRegex(U.UpdateError, "signature"):
            self.store.add(data, b"nonsense")
        with self.assertRaisesRegex(U.UpdateError, "no release key"):
            U.verify(data, sig, "/nonexistent")
        self.assertEqual(self.store.builds(), [])

    def test_a_kept_file_that_changed_is_refused(self):
        self.store.add(*self.zip(B1))
        with open(os.path.join(self.d.name, U.zip_name(B1)), "ab") as f:
            f.write(b"x")
        with self.assertRaisesRegex(U.UpdateError, "signature"):
            self.store.load(B1)

    def test_only_arch84_programs_can_be_in_a_release(self):
        for bad in ([("OTHER", "x")] + programs(B1), programs(B1)[:-1], [("A84B1", "x")] + programs(B1),
                    programs(B2), [("A84C7BAK", "x")] + programs(B1)):
            with self.assertRaises(U.UpdateError):
                self.store.add(*self.zip(B1, progs=bad))


class InstallTests(Base):
    def setUp(self):
        Base.setUp(self)
        self.old = self.store.add(*self.zip(B1))
        self.new = self.store.add(*self.zip(B2, progs=programs(B2, A84C7="2 new\n", A84ZZ="more\n")))
        self.store.note(booted=B1)

    def calc(self, **kw):
        return Fake(on_it(programs(B1)), **kw)

    def test_the_stub_is_first_and_the_launcher_last_and_only_changes_are_sent(self):
        c = self.calc()
        self.assertTrue(U.run(self.new, c, self.store))
        self.assertEqual(c.log, ["ARCH84", "ARC84BAK", "A84C7", "A84ZZ", "ARC84BAK", "ARCH84"])
        self.assertEqual({n: c.files[n] for n, t in self.new.programs}, dict(self.new.programs))
        self.assertEqual((self.store.state["booted"], self.store.state["pending"]), (B2, None))
        c.log = []
        self.assertTrue(U.run(self.new, c, self.store))
        self.assertEqual(c.log, [])

    def test_a_pulled_cable_never_leaves_a_launcher_with_other_programs(self):
        for stop in range(0, 6):
            c = self.calc(stop=stop)
            with self.assertRaises(U.UpdateError):
                U.run(self.new, c, self.store)
            for n in ("ARCH84", "ARC84BAK"):
                whole = [r for r in (self.old, self.new) if c.files[n] == r.programs[-1][1]]
                if whole:
                    self.assertLessEqual(set(whole[0].programs[:-1]), set(c.files.items()), (stop, n))
                else:
                    self.assertEqual(c.files[n], U.STUB)
            self.assertEqual(c.files["ARCH84"] == U.STUB, stop > 0)
            self.assertEqual(self.store.state["pending"], B2)
            c.stop = None
            self.assertTrue(U.run(self.new, c, self.store))
            self.assertEqual(c.files, on_it(self.new.programs))
            self.store.note(booted=B1)

    def test_the_stub_starts_nothing(self):
        self.assertNotIn("import", U.STUB)
        self.assertIn(U.STUB_MARK, U.STUB)
        self.assertTrue(all(len(x) <= 32 for x in U.re.findall(r'"([^"]*)"', U.STUB)))

    def test_a_version_that_does_not_start_is_replaced_by_the_one_before(self):
        c = self.calc()
        good = programs(B1)[-1][1]
        c.start = lambda: c.files["ARCH84"] == good
        self.assertFalse(U.run(self.new, c, self.store))
        self.assertLessEqual(set(on_it(self.old.programs).items()), set(c.files.items()))
        self.assertEqual([self.store.state[k] for k in ("booted", "failed", "pending")], [B1, B2, None])

    def test_when_nothing_starts_the_old_one_stays_and_without_one_both_say_so(self):
        c = self.calc(boots=False)
        self.assertFalse(U.run(self.new, c, self.store))
        self.assertEqual((c.files["ARCH84"], c.files["ARC84BAK"]), (launcher(B1)[1], launcher(B1)[1]))     # (it worked before)
        self.assertEqual((self.store.state["booted"], self.store.state["pending"]), (B1, None))
        c = Fake(on_it(programs("")), boots=False)          # sent by deploy.py: the release that worked once is not what was there
        self.assertFalse(U.run(self.new, c, self.store))
        self.assertEqual((c.files["ARCH84"], c.files["ARC84BAK"], c.files["A84C7"]), (U.STUB, U.STUB, "2 new\n"))

    def test_the_second_system_of_older_releases_is_not_sent(self):
        import io
        import json
        import zipfile
        data = self.zip(B3)[0]
        out = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as a, zipfile.ZipFile(out, "w") as b:
            m = json.loads(a.read("manifest.json"))
            m["bak"] = ["A84C7BAK", "ARC84BAK"]
            b.writestr("manifest.json", json.dumps(m))
            for n in a.namelist():
                if n.startswith("programs/"):
                    b.writestr(n, a.read(n))
            for n in m["bak"]:
                b.writestr("bak/" + n + ".py", "import A84FSBAK")
        rel = self.store.add(out.getvalue(), a84release.sign(out.getvalue(), self.key))
        c = self.calc()
        self.assertTrue(U.run(rel, c, self.store))
        self.assertEqual(c.files, on_it(rel.programs))

    def test_old_releases_go_but_not_the_ones_in_use(self):
        for i in range(4, 12):
            self.store.add(*self.zip("17000000%02d.ddddddd" % i))
        self.store.tidy()
        b = self.store.builds()
        self.assertEqual(len(b), U.KEEP + 1)
        self.assertIn(B1, b)


PARTS = {"bc": {"needs": [], "modules": ["BC", "BX"], "programs": ["A84BC"]},
         "selftest": {"needs": ["bc"], "modules": ["TS"], "programs": ["A84TS"]}}


class PartsTests(Base):
    """releases of which some parts are left out"""
    def full(self, build, **other):
        progs = programs(build, **{"A84BC": "bc\n", "A84TS": "test\n", **other})
        progs[-1] = ("ARCH84", progs[-1][1] + '_LEFT = ""\n')
        data = a84release.make(build, "testing", progs, "0.0.9", PARTS)
        return self.store.add(data, a84release.sign(data, self.key))

    def setUp(self):
        Base.setUp(self)
        self.old = self.full(B1)
        self.new = self.full(B2, A84C7="2 new\n", A84BC="bc new\n")
        self.store.note(booted=B1)

    def test_what_is_left_out_and_what_cannot_be(self):
        r = self.new.without(["selftest", "bc"])
        self.assertEqual([n for n, t in r.programs], ["A84B1", "A84C7", "A84PX", "ARCH84"])
        self.assertIn('_LEFT = " bc BC BX selftest TS "\n', r.programs[-1][1])
        self.assertEqual(len(self.new.programs), 6)         # (the release itself stays whole)
        for bad in (["bc"], ["arch84"], ["nope"], [""], ['x" ']):
            with self.assertRaises(U.UpdateError):
                self.new.without(bad)
        with self.assertRaisesRegex(U.UpdateError, "no part"):
            self.store.add(*self.zip(B3)).without(["bc"])   # (releases before this know no parts)

    def test_the_starter(self):
        with self.assertRaisesRegex(U.UpdateError, "no starter"):
            U.begin(self.new, Fake({}), self.store)
        from unittest import mock
        with mock.patch.object(a84release, "starter_of", lambda p: {"programs": ["A84B1", "A84PX"], "modules": ["C7"]}):
            rel = self.full(B3)
        small = rel.small()
        self.assertEqual([n for n, t in small.programs], ["A84B1", "A84PX", "ARCH84"])
        self.assertIn('_LEFT = " testing archiso C7 bc BC BX selftest TS "\n', small.programs[-1][1])
        for stop in (0, 1, 2, None):            # the launcher goes last, and the same again goes on
            calc = Fake({}, stop=stop)
            try:
                U.begin(rel, calc, self.store)
            except U.UpdateError:
                self.assertNotIn("ARCH84", calc.files)
                calc.stop = None
                U.begin(rel, calc, self.store)
            self.assertEqual(calc.files, dict(small.programs))
        some = rel.without(["selftest"])
        self.assertTrue(U.run(some, calc, self.store))
        self.assertEqual(calc.files, on_it(some.programs))      # with a copy of the launcher, which a starter has not
        for there in (some, self.old):
            calc = Fake(dict(there.programs))
            with self.assertRaisesRegex(U.UpdateError, "already"):
                U.begin(rel, calc, self.store)
            self.assertEqual(calc.log, [])
        with mock.patch.object(a84release, "starter_of", lambda p: {"programs": ["A84ZZ"], "modules": []}):
            with self.assertRaisesRegex(U.UpdateError, "bad starter"):
                self.full(B3)

    def test_adding_a_part_to_the_same_build_sends_it(self):
        some = self.new.without(["selftest", "bc"])
        calc = Fake(on_it(some.programs))
        self.store.note(booted=B2, backup=B1)
        self.assertEqual(U.installed_left(calc), ["bc", "selftest"])
        self.assertTrue(U.run(self.new.without(["selftest"]), calc, self.store))
        self.assertEqual(calc.log, ["A84BC", "ARC84BAK", "ARCH84"])
        self.assertEqual(U.installed_left(calc), ["selftest"])
        calc.log = []
        self.assertTrue(U.run(self.new.without(["selftest", "bc"]), calc, self.store))      # taking it away again
        self.assertEqual(calc.log, ["ARC84BAK", "ARCH84"])
        calc.log = []
        self.assertTrue(U.run(self.new.without(["selftest", "bc"]), calc, self.store))
        self.assertEqual(calc.log, [])

    def test_an_update_does_not_bring_parts_back_and_neither_does_the_copy(self):
        calc = Fake(dict(self.old.without(["selftest", "bc"]).programs + [("ARC84BAK", "very old")]))
        self.assertTrue(U.run(self.new.without(["selftest", "bc"]), calc, self.store))
        self.assertEqual([n for n in calc.files if n[3:5] in ("BC", "TS")], [])
        self.assertIn("bc BC", calc.files["ARC84BAK"])
        self.assertEqual(calc.files["ARC84BAK"], calc.files["ARCH84"])

    def test_after_an_interruption_the_same_parts_stay_away(self):
        for stop in range(8):
            calc = Fake(on_it(self.old.without(["selftest"]).programs), stop=stop)
            self.store.note(booted=B1, pending=None, pending_left=None)
            try:
                U.run(self.new.without(["selftest", "bc"]), calc, self.store)
                continue
            except U.UpdateError:
                pass
            if not self.store.state["pending"]:
                continue
            calc.stop = None
            again = U.Store(self.d.name, self.key + ".pub")
            self.assertTrue(U.run(again.load(again.state["pending"]).without(again.state["pending_left"]), calc, again))
            self.assertEqual(U.installed_left(calc), ["bc", "selftest"], stop)
            self.assertEqual(calc.files["A84C7"], "2 new\n")

    def test_without_a_backup_the_launcher_is_always_one_that_starts(self):
        some, more = self.new.without(["selftest", "bc"]), self.new.without([])
        self.store.note(booted=B2)
        for stop in range(5):
            calc = Fake(dict(some.programs), stop=stop)
            try:
                U.run(more, calc, self.store)
            except U.UpdateError:
                pass
            text = calc.files["ARCH84"]
            self.assertIn(text, (some.programs[-1][1], more.programs[-1][1]), stop)
            if text == more.programs[-1][1]:
                self.assertEqual(calc.files["A84TS"], "test\n")
        calc = Fake(dict(some.programs), boots=False)
        self.assertFalse(U.run(more, calc, self.store))
        self.assertEqual(calc.files["ARCH84"], some.programs[-1][1])

    def test_parts_that_changed_between_versions_do_not_block_an_update(self):
        self.assertEqual(self.new.still(["bc", "selftest", "gone"]), ["bc", "selftest"])
        self.assertEqual(self.new.still(["bc"]), [])         # selftest, which is there, needs it in this version
        up = U.Updater(None, None, self.store)
        self.assertIn("6 programs", up.prepare(("testing " + B2 + " bc,gone").encode()))
        self.store.note(booted=B2)
        with self.assertRaises(U.UpdateError):
            up.prepare(("testing " + B2 + " bc").encode())      # asked for by hand: no

    def test_what_the_bridge_is_asked(self):
        self.store.note(booted=B2)
        up = U.Updater(None, None, self.store)
        self.assertIn("4 programs", up.prepare(("testing " + B2 + " bc,selftest").encode()))
        self.assertEqual(up.rel.left, ["bc", "selftest"])
        self.assertIn("6 programs", up.prepare(("testing " + B2).encode()))
        for bad in (" bc", " bc selftest", " ,", " x"):
            with self.assertRaises(U.UpdateError):
                up.prepare(("testing " + B2 + bad).encode())


class ProgramListTests(unittest.TestCase):
    """Calculator.pick: the list of the Python app opens at the program that ran last"""
    def screen(self, chosen, names):
        from PIL import Image
        im = Image.new("RGB", (320, 240), (248, 252, 248))
        im.paste((200, 230, 250), (0, 222, 320, 240))
        for i, name in enumerate(names):
            top = 30 + 21 * i
            back, ink = ((0, 104, 240), (255, 255, 255)) if i == chosen else ((248, 252, 248), (0, 0, 0))
            im.paste(back, (0, top, 305, top + 20))
            for n, v in enumerate(U.ROW if name[:6] == "ARCH84" else U.ROW[::-1]):
                for b in range(30):
                    if v >> (29 - b) & 1:
                        im.paste(ink, (11 + 2 * b, top + 4 + n, 13 + 2 * b, top + 5 + n))
            if len(name) > 6:
                im.paste(ink, (73, top + 4, 75, top + 16))
        return im

    def calc(self, chosen, names):
        c = U.Calculator.__new__(U.Calculator)
        c.at, c.pressed = chosen, []
        c.image = lambda: self.screen(c.at, names)

        def keys(*codes):
            c.pressed += codes
            c.at = (c.at - 1) % len(names)
        c.keys = keys
        return c

    def test_goes_up_to_arch84(self):
        for chosen, ups in ((1, 0), (3, 2), (0, 3)):
            c = self.calc(chosen, ["AAA", "ARCH84", "ARCH84B", "CAS84"])
            c.pick()
            self.assertEqual((c.at, c.pressed), (1, [4] * ups))

    def test_another_screen_is_no_list(self):
        from PIL import Image
        c = self.calc(0, ["ARCH84"])
        c.image = lambda: Image.new("RGB", (320, 240), (0, 0, 0))
        self.assertIsNone(c.picked())


class CalculatorSideTests(Base):
    """pacman -Su through the real bridge code"""
    def setUp(self):
        Base.setUp(self)
        import A84FS
        self.fs = A84FS
        A84FS.BUILD = B1
        self.data, self.sig = self.zip(B2)
        rel = U.Release(self.data)
        files = {}
        for n in os.listdir("repo/pkgs"):
            with open("repo/pkgs/" + n, "rb") as f:
                files["/pkgs/" + n] = f.read()
        files["/pkgs/index2"] += (a84release.row(rel, 5000) + "\n").encode()
        files["/sys/" + U.zip_name(B2)] = self.data
        files["/sys/" + U.zip_name(B2) + ".sig"] = self.sig
        self.rig = N.Rig(files)
        self.calc = Fake(on_it(programs(B1)))
        self.store.note(booted=None)
        self.rig.bridge.updater = U.Updater(self.rig.bridge.http_get, self.calc, self.store, self.rig.server.base + "/sys/")
        self.rig.run("mkdir -p /etc/pacman.d")
        self.rig.run("echo " + self.rig.server.base + "/pkgs > /etc/pacman.d/mirror")

    def tearDown(self):
        self.fs.BUILD = ""
        self.rig.close()
        Base.tearDown(self)

    def test_no_release_in_this_channel(self):
        self.assertIn("the stable channel has no release yet", self.rig.run("pacman -Syu"))

    def test_arch84_in_flash_is_not_offered_releases_made_of_programs(self):
        from unittest import mock
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        with mock.patch.object(self.fs, "TI", type("TI", (), {"archive_free": 1, "part": lambda *a: None if a else "P"})):
            self.assertIn("the native-testing channel has no release yet", self.rig.run("pacman -Syu --noconfirm"))
            self.assertIn("sed is in the core, which is one piece", self.rig.run("pacman -R --noconfirm sed"))
        self.assertTrue(self.rig.sh.running)
        self.assertEqual(self.calc.files, on_it(programs(B1)))

    def test_the_whole_way(self):
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        out = self.rig.run("pacman -Syu --noconfirm")
        self.assertIn("Arch84 0.0.9, 4 programs, checked.", out)
        self.assertIn("Leave the cable in", out)
        self.assertFalse(self.rig.sh.running)
        self.assertFalse(self.rig.sh.vfs.dirty)
        self.assertFalse(self.rig.sh.vfs.exists("/var/lib/pacman/pacman.lock"))
        import time
        for i in range(200):
            if self.store.state.get("booted") == B2:
                break
            time.sleep(0.02)
        self.assertEqual(self.calc.files["ARCH84"], launcher(B2)[1])

    def test_parts_of_the_system(self):
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        self.fs.BUILD = B2
        asked = []
        self.rig.bridge.updater.prepare = lambda args: asked.append(args) or "checked."
        out = self.rig.run("pacman -R --noconfirm selftest vm")
        self.assertIn("Their programs stay in the Archive", out)
        self.assertIn("Leave the cable in", out)
        self.assertEqual(asked, [("testing " + B2 + " selftest,vm").encode()])
        self.assertFalse(self.rig.sh.running)
        self.assertFalse(self.rig.sh.vfs.dirty)

    def test_an_update_tells_which_parts_are_not_wanted(self):
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        self.addCleanup(setattr, self.fs, "LEFT", "")
        self.fs.LEFT = " selftest T1 T2 vm VM "
        asked = []
        self.rig.bridge.updater.prepare = lambda args: asked.append(args) or "checked."
        self.rig.run("pacman -Syu --noconfirm")
        self.assertEqual(asked, [("testing " + B2 + " selftest,vm").encode()])

    def test_the_same_build_is_up_to_date_and_an_older_one_is_not_offered(self):
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        for b in (B2, B3):
            self.fs.BUILD = b
            self.assertIn("is up to date", self.rig.run("pacman -Syu"))
        self.assertTrue(self.rig.sh.running)

    def test_a_wrong_signature_leaves_arch84_open(self):
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        self.rig.server.files["/sys/" + U.zip_name(B2)] = self.data[:-1] + b"x"
        out = self.rig.run("pacman -Syu --noconfirm")
        self.assertIn("not updated: denied: the signature is wrong", out)
        self.assertTrue(self.rig.sh.running)
        self.assertEqual(self.calc.log, [])

    def test_no_update_from_a_script(self):
        self.rig.run("echo channel = testing > /etc/pacman.conf")
        self.rig.run("echo pacman -Syu --noconfirm > /tmp/u.sh")
        self.assertIn("only be updated from the prompt", self.rig.run("sh /tmp/u.sh"))
        self.assertTrue(self.rig.sh.running)


class ReleaseTests(unittest.TestCase):
    def test_a_real_release_of_this_tree(self):
        data = a84release.make(B1, "testing")
        self.assertEqual(data, a84release.make(B1, "testing"))
        r = U.Release(data)
        self.assertIn('_BUILD = "%s"' % B1, r.programs[-1][1])
        self.assertLess(len(data), U.MAXZIP)
        import A84YS
        self.assertEqual(sorted(r.parts), [x[0] for x in A84YS.rows() if x[2]])
        self.assertIn("A84BA", r.parts["sed"]["programs"])      # (the program with both of its modules)
        core = r.without(list(r.parts))
        self.assertFalse({n[3:5] for n, t in core.programs[:-1]} & {m for x in A84YS.rows() for m in x[2]})
        print("core only: %d programs, %d KB of %d" % (len(core.programs), sum(len(t) for n, t in core.programs) // 1024,
                                                      sum(len(t) for n, t in r.programs) // 1024))


class SavedFilesTests(Base):
    def test_every_update_backs_up_the_files_first(self):
        old, new = (self.store.add(*self.zip("170000000%d.%s" % (i, c * 7))) for i, c in ((1, "a"), (2, "b")))
        calc = Fake(on_it(old.programs))
        self.store.note(booted=old.build)
        self.assertTrue(U.run(new, calc, self.store))
        self.assertEqual(calc.saved, [0])

    def test_an_update_goes_on_when_the_backup_fails(self):
        import a84backup
        calc = U.Calculator()
        for err in (ValueError("damaged"), RuntimeError("NF"), SystemExit("no"), OSError("disk full")):
            def auto(evo):
                raise err
            with mock.patch.object(a84backup, "auto", auto), self.assertLogs(U.log, "WARNING") as l:
                calc.save_files()
            self.assertIn("NOT backed up", l.output[0])


class BusyTests(unittest.TestCase):
    def test_waits_while_the_calculator_defragments(self):
        from unittest import mock
        import a84update
        said = [RuntimeError("calculator error on packet B seq 5: DR (Error: DEFRAG_INITIATED.)"),
                TimeoutError("serial read timed out"), RuntimeError("DEVICE_BUSY"), "sent"]

        def send():
            x = said.pop(0)
            if isinstance(x, Exception):
                raise x
            return x
        with mock.patch.object(a84update.time, "sleep"):
            self.assertEqual(a84update.Calculator.patient(send), "sent")
            said[:] = [TimeoutError("unplugged")]           # without that it is a real error
            with self.assertRaises(TimeoutError):
                a84update.Calculator.patient(send)


class ScreenTests(unittest.TestCase):
    def state(self, *boxes, bar=(75, 80, 75)):
        from PIL import Image
        im = Image.new("RGB", (320, 240), (0, 0, 0))
        im.paste(bar, (0, 0, 320, 30))
        for color, box in boxes:
            im.paste(color, box)
        calc = U.Calculator.__new__(U.Calculator)
        calc.image = lambda: im
        return calc.state()

    def test_arch84_is_recognised(self):
        self.assertEqual(self.state(), "arch")
        # the starter's neofetch is shorter: its colours are where the full one has a black line
        self.assertEqual(self.state(((232, 60, 56), (150, 120, 170, 135))), "arch")

    def test_the_charging_screen_is_not_arch84(self):
        self.assertEqual(self.state(((16, 252, 0), (125, 100, 153, 134)), bar=(0, 0, 0)), "unknown")


class InFlashTests(N.FastTests):
    """Arch84 in flash loads its own new version (A84SF, tools/a84nrelease.py), over the fast bridge"""
    class Parts:
        def __init__(self, free=900000):
            self.d, self.free, self.log, self.fail = {}, free, [], None

        def part(self, name=None, at=None, b=None):
            if name is None:
                return "P"
            assert name[:3] in ("MPI", "MQI")
            if at is None:
                return self.d.get(name)
            assert name[:3] == "MQI" or name[3] in "CHKN", "what runs is changed"
            if b is None:
                self.d.pop(name, None)
                if at:
                    self.d[name] = bytearray(b"\xff" * at)
                    self.free -= at + 60
                self.log.append((name, at))
                return
            if self.fail == name:
                self.fail = None
                raise RuntimeError("archive write")
            assert at % 4 == 0 and set(self.d[name][at:at + len(b)]) <= {255} and at + len(b) <= len(self.d[name])
            self.d[name][at:at + len(b)] = b

    def parts(self, built, seed):
        import random
        import struct
        r = random.Random(seed)
        code = r.randbytes(5000)
        head = struct.pack("<20I", 0x3458504D, 0, 5000, zlib.crc32(code), *[0] * 12, built, 2, 0, 0)
        return {"MPIM": code, "MPIX": head + r.randbytes(3001), "MPIP": b"APK1" + r.randbytes(4096), "MPIQ": b"APK1" + r.randbytes(2000)}

    def update_rig(self, change=lambda f: None, free=900000):
        import a84nrelease
        build = "1700000002.bbbbbbb"
        new = self.parts(1700000002, 2)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        opt = {"MPI" + c: b"APK1" + c.encode() * 200 for c in "CHNK"}
        size = a84nrelease.write(d.name, new, key="", opt=opt)
        files = {"/sys/" + build + "/" + str(f.relative_to(d.name)): f.read_bytes() for f in Path(d.name).rglob("*") if f.is_file()}
        change(files)
        q = mock.patch.dict(sys.modules, {"A84NT": N.A84NT})        # (others load it anew: the one that the rig prepares)
        q.start()
        self.addCleanup(q.stop)
        for m in ("A84PN", "A84PC", "A84NC"):                       # (those that have another one)
            sys.modules.pop(m, None)
        r = self.rig(files)
        p = self.Parts(free)
        p.opt = opt
        p.d.update(self.parts(1700000001, 1))
        r.ti.part, r.ti.archive_free = p.part, lambda: p.free
        r.ti.adler = lambda a, b, data: (lambda x: (x & 65535, x >> 16))(zlib.adler32(bytes(data), b << 16 | a))
        import A84SF
        for m in (A84SF, sys.modules["A84FS"]):
            q = mock.patch.object(m, "TI", r.ti)
            q.start()
            self.addCleanup(q.stop)
        q = mock.patch.object(sys.modules["A84FS"], "BUILD", "1700000001.aaaaaaa")
        q.start()
        self.addCleanup(q.stop)
        for x in ("/etc/pacman.d", "/var/lib/pacman", "/var/lib/pacman/sync"):
            if not r.sh.vfs.isdir(x):
                r.sh.vfs.mkdir(x)
        r.sh.vfs.write("/etc/pacman.d/mirror", r.server.base + "/pkgs\n")
        r.sh.vfs.write("/var/lib/pacman/sync/remote.db", "ARCH84-REPO 2\n" + a84nrelease.row("0.1.0", build, size) + "\n")
        return r, p, new

    def update(self, r):
        import A84PU
        r.t.text = ""
        r.t.lines = []
        return A84PU.update(r.sh, True, True), (r.sh.flush_out(), r.t.text)[1]

    def whole(self, p, new):
        return {n: bytes(b) for n, b in p.d.items() if n[1] == "Q"} == {"MQ" + n[2:]: b for n, b in dict(new, **p.opt).items()}

    def starter(self):
        s = Path("native/mpflash/tools/build_flash.sh").read_text()
        first, more = re.search(r'^PACK_MODS="(.*)"$', s, re.M)[1], re.search(r'^STARTER="\$PACK_MODS (.*)"$', s, re.M)[1]
        return set((first + " " + more).split())

    def test_the_starter_has_what_its_modules_load_at_once(self):
        have = self.starter()
        for m in have:
            need = set(re.findall(r"^(?:from|import) (A84\w\w)", Path(m + ".py").read_text(), re.M))
            self.assertLessEqual(need, have, m)

    def archinstall(self, steps, answer="y", live=True, change=lambda f: None, lines=(), build="1700000001.aaaaaaa", **kw):
        """runs it in the starter: a module that this does not have cannot be loaded"""
        import builtins
        import A84IN
        import A84TK
        r, p, new = self.update_rig(change, **kw)
        r.server.files["/pkgs/index2"] = r.sh.vfs.read("/var/lib/pacman/sync/remote.db").encode()
        r.sh.vfs.remove("/var/lib/pacman/sync/remote.db")
        have, real, missing = self.starter(), builtins.__import__, []

        def load(name, g=None, *a):
            if live and name[:3] == "A84" and name not in have:
                missing.append(name)
                raise ImportError(name)
            return real(name, g, *a)

        class Menus(A84TK.App):
            def __init__(self, sh, title):
                self.sh, self.msg = sh, ""

            def close(self):
                pass

            def choose(self, rows, i=0, foot="", keys="clear"):
                return steps.pop(0)

            def ask(self, prompt, text="", ed=None):
                a = steps.pop(0)
                if ed is not None and a:
                    ed.word = a
                return a
        did = []
        r.t.text, r.t.lines, r.t.translate = "", [], None
        run = r.sh.execute
        import A84GX
        cols = dict(A84GX.COL)
        self.addCleanup(A84GX.COL.update, cols)
        with mock.patch.object(A84TK, "App", Menus), mock.patch.object(r.sh, "ask", lambda q: answer), mock.patch.object(builtins, "__import__", load), \
                mock.patch.object(r.sh, "execute", lambda ln: did.append(ln) or (None if ln == "reboot" else run(ln))), \
                mock.patch.object(sys.modules["A84FS"], "LEFT", " archiso " if live else ""), \
                mock.patch.object(sys.modules["A84FS"], "BUILD", build):
            if lines:
                st = []
                for ln in lines:
                    r.sh.status = 0
                    r.sh.execute(ln)
                    r.sh.flush_out()
                    st.append(r.sh.status)
            else:
                st = A84IN.cmd_archinstall(r.sh, [])
        r.sh.flush_out()
        self.assertEqual((steps, missing), ([], []), r.t.text)
        return r, p, new, st, did

    def test_archinstall_minimal(self):
        ent = lambda i: ("enter", i)
        r, p, new, st, did = self.archinstall([ent(6), ent(1), ent(9)])
        self.assertEqual((st, did[-1]), (0, "reboot"), r.t.text)
        self.assertIn("Packages: core network\n", r.t.text)
        self.assertIn("Password: none\n", r.t.text)
        self.assertEqual({n for n in p.d if n[1] == "Q"}, {"MQ" + n[2:] for n in new} | {"MQIN"})
        self.assertEqual(r.sh.vfs.read("/var/lib/pacman/without"), "cas man-db selftest\n")

    def test_what_the_extras_need(self):
        import A84IA
        self.assertEqual(A84IA.needed([], ["quest"]), ["man-db", "network"])
        self.assertEqual(A84IA.needed(["selftest"], []), ["man-db", "network", "selftest"])
        self.assertEqual(A84IA.PARTS, [n for n, c in sys.modules["A84SF"].OPT])

    def test_archinstall_changes_the_parts_of_a_whole_system(self):
        ent = lambda i: ("enter", i)
        r, p, new, st, did = self.archinstall([ent(6), ent(0), ent(9)], live=False, build="1700000002.bbbbbbb")
        self.assertEqual(st, 0, r.t.text)
        self.assertEqual({n for n in p.d if n[3] in "CHK"}, {"MPIC", "MPIH", "MPIK"})

    def test_archinstall_from_the_starter(self):
        ent = lambda i: ("enter", i)
        r, p, new, st, did = self.archinstall([ent(0), "my-evo", ent(1), "eli", ent(3), "UTC+5:30", ent(4), ent(1), ent(5), ent(7), ("clear", 0), ent(9)])
        self.assertEqual((st, did[-1]), (0, "reboot"), r.t.text)
        self.assertTrue(self.whole(p, new))
        v = r.sh.vfs
        self.assertEqual((v.read("/etc/hostname"), v.read("/etc/theme")), ("my-evo\n", "dracula\n"))
        self.assertEqual(v.read("/etc/environment").split("\n")[-3:], ["USER=eli", "HOME=/home/eli", ""])
        self.assertEqual(v.read("/etc/timezone"), "UTC+5:30\n")
        self.assertIn("startx\n", v.read("/home/eli/.ashrc"))
        self.assertIn("alias ll", v.read("/home/eli/.ashrc"))
        self.assertIsNotNone(v.clk)
        self.assertFalse(v.exists("/etc/shadow") or v.exists("/etc/passwd"))

    def test_archinstall_with_a_password(self):
        import hashlib
        import os
        import time
        ent = lambda i: ("enter", i)
        with mock.patch.object(time, "kdf", lambda p, s, n: hashlib.pbkdf2_hmac("sha256", p, s, n), create=True), \
                mock.patch.object(time, "urandom", os.urandom, create=True):
            r, p, new, st, did = self.archinstall([ent(2), "one", "two", ent(1), "eli", ent(2), "geheim", "geheim", ent(2), None, ent(9)])
            self.assertEqual((st, did[-1]), (0, "reboot"), r.t.text)
            v = r.sh.vfs
            v.uid = 0
            self.assertTrue(v.read("/etc/shadow").startswith("eli:$pbkdf2-sha256$"))
            self.assertIn("eli:x:1000:1000::/home/eli:", v.read("/etc/passwd"))
            self.assertIn(":eli\n", v.read("/etc/group"))
            self.assertNotIn("geheim", r.t.text)
            from A84LO import right
            self.assertTrue(right("geheim", v.read("/etc/shadow").split(":")[1]))

    def test_archinstall_with_encryption(self):
        import A84FS
        import A84IA
        ent = lambda i: ("enter", i)
        r, p, new, st, did = self.archinstall([ent(8), ent(9)])         # (this Python cannot)
        self.assertIn("Encryption: no\n", r.t.text)
        self.assertNotIn("cryptsetup", r.sh.vfs.read("/etc/archinstall"))
        with mock.patch.object(A84IA, "TI", types.SimpleNamespace(crypt=1)):
            r, p, new, st, did = self.archinstall([ent(8), ent(9)])
        self.assertEqual((st, did[-1]), (0, "reboot"), r.t.text)
        self.assertIn("Encryption: yes, the first start asks", r.t.text)
        script = r.sh.vfs.read("/etc/archinstall").split("\n")
        self.assertIn("sudo cryptsetup encrypt || ", script[0])         # before the script goes, and before the extras come
        self.assertEqual(script[1], "sudo rm -f /etc/archinstall /mnt")
        # the first start: a wrong try, then a good one; the next one finds it done
        tries, says = [], ["The files are not encrypted."]
        from A84CD import COMMANDS

        def cryptsetup(sh, a):
            if a == ["status"]:
                sh.out(says[0] + "\n")
                return 0
            tries.append(sh.vfs.uid)
            return 1 if len(tries) < 2 else 0
        with mock.patch.dict(COMMANDS, cryptsetup=cryptsetup):
            r.sh.execute(script[0])
            self.assertEqual(len(tries), 2)
            says[0] = "The files are encrypted (ChaCha20, HMAC-SHA256)."
            r.sh.execute(script[0])
        self.assertEqual(len(tries), 2)

    def test_by_hand_as_in_the_installation_guide(self):
        lines = ["genfstab -U /mnt", "arch-chroot /mnt", "timedatectl set-ntp true", "lsblk", "pacstrap -K /mnt base man-db notes", "genfstab -U /mnt >> /mnt/etc/fstab",
                 "arch-chroot /mnt", "echo by-hand > /etc/hostname", "timedatectl set-timezone UTC-5", "theme nord", "exit", "arch-chroot /mnt hostname", "hostname", "reboot"]
        r, p, new, st, did = self.archinstall([], lines=lines)
        self.assertEqual(st, [1, 1] + [0] * 12, r.t.text)
        p.opt = {n: p.opt[n] for n in ("MPIH", "MPIN")}      # (base is only the core and the network)
        self.assertTrue(self.whole(p, new))
        v = r.sh.vfs
        self.assertEqual((v.read("/etc/hostname"), v.read("/etc/theme")), ("by-hand\n", "nord\n"))
        self.assertIn("rootfs / vfs", v.read("/etc/fstab"))
        self.assertEqual(v.read("/etc/archinstall"), "sudo rm -f /etc/archinstall /mnt\nsudo pacman -S --noconfirm notes\n")
        self.assertIsNotNone(v.clk)
        self.assertTrue(r.sh.running)
        self.assertNotIn("shutdown", r.sh.__dict__)

    def test_it_asks_to_restart(self):
        import A84PU
        for answer, want in (("", ["reboot"]), ("n", []), (None, [])):
            r, p, new = self.update_rig()
            r.t.text, r.t.lines, did, asked = "", [], [], []
            answers = ["y", answer]
            with mock.patch.object(r.sh, "ask", lambda q: asked.append(q) or answers.pop(0)), mock.patch.object(r.sh, "shutdown", did.append):
                self.assertEqual(A84PU.update(r.sh, False, True), 0)
            self.assertEqual((did, len(asked)), (want, 2))
            self.assertTrue(self.whole(p, new))

    def test_archinstall_that_fails_or_is_not_wanted_changes_nothing(self):
        def cut(files):
            files["/sys/1700000002.bbbbbbb/MPIP"] = b"x"
        ent = lambda i: ("enter", i)
        for kw in ({"answer": "n"}, {"change": cut}):
            r, p, new, st, did = self.archinstall([ent(0), "my-evo", ent(9)], **kw)
            self.assertEqual(st, 1)
            self.assertNotIn("reboot", did)
            self.assertFalse(r.sh.vfs.exists("/etc/theme"))
            self.assertNotEqual(r.sh.k.hostname(), "my-evo")
            self.assertFalse(self.whole(p, new))

    def test_archinstall_in_a_whole_system_changes_settings(self):
        ent = lambda i: ("enter", i)
        r, p, new, st, did = self.archinstall([ent(1), "Bad Name", ent(1), "sam", ent(3), "nowhere", ent(9)], live=False)
        self.assertEqual((st, did), (0, []), r.t.text)
        self.assertEqual(r.sh.k.env["USER"], "sam")
        self.assertFalse(self.whole(p, new))

    def test_the_whole_update(self):
        import A84SF
        r, p, new = self.update_rig()
        old = {n: b for n, b in p.d.items()}
        self.assertFalse(A84SF.waiting())
        st, out = self.update(r)
        self.assertEqual(st, 0, out)
        self.assertIn("reboot starts", out)
        self.assertTrue(self.whole(p, new))
        self.assertEqual({n: b for n, b in p.d.items() if n[1] == "P"}, old)
        self.assertEqual(p.log[-1][0], "MQIX")
        self.assertTrue(A84SF.waiting())
        A84SF.tidy()                                # (the old version never deletes the new one)
        self.assertTrue(self.whole(p, new))
        self.assertIn("updated already", self.update(r)[1])

    def pacman(self, r, line, build="1700000002.bbbbbbb"):
        # in the version of the release, with its parts as those that run
        with mock.patch.object(sys.modules["A84FS"], "BUILD", build):
            r.t.text, r.t.lines = "", []
            r.sh.execute(line)
            r.sh.flush_out()
            p = r.sh.__dict__.get("prompt")         # (A84YS.later: at the next prompt)
            if p:
                with mock.patch.object(type(r.sh), "prompt", lambda sh: None):
                    p()
            r.sh.flush_out()
            return r.t.text

    def test_too_little_room_makes_sure_that_the_next_start_cleans(self):
        # the loader cleaned below 480 KB, an update needed 660: in between nothing ever happened
        import A84SF
        r, p, new = self.update_rig(free=500000)
        with mock.patch.object(A84SF, "good", lambda *a: False):
            out = []
            r.sh.err = out.append
            self.assertFalse(A84SF.room(r.sh, [("M", 600000, "", "")]))
        self.assertIn("the Archive has 488 KB free, this needs 610: type reboot", out[0])
        self.assertLess(p.free, A84SF.CLEANS)
        self.assertGreater(p.free, A84SF.CLEANS - 61000)
        self.assertFalse([n for n in p.d if n[3] == "J"])
        n = p.free
        self.assertFalse(A84SF.room(r.sh, [("M", 600000, "", "")]))
        self.assertEqual(p.free, n)             # (once is enough)
        self.assertTrue(A84SF.room(r.sh, [("M", 1000, "", "")]))

    def test_an_optional_part_of_the_future_is_left_out(self):
        import A84SF
        ok = ["MPIC 100 1-1 x", "MPIN 60 2-2 x", "MPIK 200 3-3 x"]
        self.assertEqual(A84SF.listed(ok, "CHK"), [("C", 100, "1-1", "x"), ("K", 200, "3-3", "x")])
        for bad in ("MPI", "XPIC 1 1-1", "MPIC 0 1-1", "MPIC 70000 1-1", "MPIC 5", ""):
            with self.assertRaises((ValueError, IndexError), msg=bad):
                A84SF.listed(ok + [bad], "CHK")

    def test_optional_parts_with_sudo(self):
        # they change at the next prompt, when sudo is over: that ended Arch84 with "Permission denied"
        r, p, new = self.update_rig()
        p.d = {n: bytearray(b) for n, b in new.items()}
        opt = lambda: "".join(sorted(n[3] for n in p.d if n[3] in "CHK"))
        v = r.sh.vfs
        if not v.isdir("/etc"):
            v.mkdir("/etc")
        v.write("/etc/passwd", "root:x:0:0::/root:/bin/ash\nevo:x:1000:1000::/home/evo:/bin/ash\n")
        r.sh.k.env["USER"] = "evo"
        self.pacman(r, "sudo true")         # (from now on this is the user evo)
        self.assertEqual(v.uid, 1000)
        self.pacman(r, "sudo pacman -S --noconfirm cas")
        self.assertEqual((opt(), v.uid), ("C", 1000), r.t.text)
        self.pacman(r, "sudo pacman -R --noconfirm cas")
        self.assertEqual((opt(), v.uid, v.read("/var/lib/pacman/without")), ("", 1000, "cas man-db network selftest\n"))

    def test_optional_parts_come_and_go(self):
        r, p, new = self.update_rig()
        p.d = {n: bytearray(b) for n, b in new.items()}
        opt = lambda: "".join(sorted(n[3] for n in p.d if n[3] in "CHK"))
        out = self.pacman(r, "pacman -S --noconfirm cas")
        self.assertEqual((opt(), bytes(p.d.get("MPIC", b""))), ("C", p.opt["MPIC"]), out)
        self.assertIn("cas", self.pacman(r, "pacman -Q"))
        self.assertNotIn("man-db", self.pacman(r, "pacman -Q"))
        self.pacman(r, "pacman -S --noconfirm selftest")        # (it needs the manual)
        self.assertEqual((opt(), r.sh.vfs.read("/var/lib/pacman/without")), ("CHK", "network\n"))
        self.assertIn("required by selftest", self.pacman(r, "pacman -R --noconfirm man-db"))
        self.pacman(r, "pacman -R --noconfirm cas")
        self.assertEqual((opt(), r.sh.vfs.read("/var/lib/pacman/without")), ("HK", "cas network\n"))
        self.assertEqual({n: bytes(b) for n, b in p.d.items() if n in new}, new)

    def test_in_a_browser_all_is_in_one(self):
        r, p, new = self.update_rig()
        real = p.part
        r.ti.part = lambda *a: real(*a) if a else None
        p.d.clear()
        self.assertIn("cas ", self.pacman(r, "pacman -Q"))
        self.assertIn("cas is up to date", self.pacman(r, "pacman -S --noconfirm cas"))
        self.assertIn("cannot be changed here", self.pacman(r, "pacman -R --noconfirm cas"))
        with mock.patch.object(sys.modules["A84FS"], "BUILD", "1700000002.bbbbbbb"):
            self.assertIn("up to date", self.update(r)[1])
        self.assertEqual((p.log, p.d), ([], {}))

    def test_half_of_an_optional_part_does_not_count(self):
        import A84SF
        r, p, new = self.update_rig()
        p.d = {n: bytearray(b) for n, b in new.items()}
        half = p.opt["MPIC"][:100]
        p.d["MPIC"] = bytearray(half + b"\xff" * (len(p.opt["MPIC"]) - 100))       # (as after the power went away)
        self.assertFalse(A84SF.there("cas"))
        p.fail = "MPIC"
        self.assertIn("error: archive write", self.pacman(r, "pacman -S --noconfirm cas"))
        self.assertNotIn("MPIC", p.d)
        self.pacman(r, "pacman -S --noconfirm cas")
        self.assertEqual(bytes(p.d["MPIC"]), p.opt["MPIC"])

    def test_what_was_removed_stays_away(self):
        r, p, new = self.update_rig()
        r.sh.vfs.write("/var/lib/pacman/without", "cas selftest\n")
        p.d["MQIC"] = b"old"
        self.assertEqual(self.update(r)[0], 0)
        self.assertEqual({n for n in p.d if n[3] in "CHK"}, {"MQIH"})

    def test_after_the_update_from_a_version_that_had_them_inside(self):
        r, p, new = self.update_rig()
        p.d = {n: bytearray(b) for n, b in new.items()}
        r.sh.vfs.write("/var/lib/pacman/without", "man-db network selftest\n")
        with mock.patch.object(sys.modules["A84FS"], "BUILD", "1700000002.bbbbbbb"):
            st, out = self.update(r)
            self.assertEqual((st, out), (0, "Packages: cas\n"))
            self.assertIn("up to date", self.update(r)[1])
        self.assertEqual({n for n in p.d if n[3] in "CHK"}, {"MPIC"})

    def test_the_network_comes_after_an_older_updater(self):
        # it has a list of its own, that an older one does not ask for
        r, p, new = self.update_rig()
        p.d = {n: bytearray(b) for n, b in dict(new, **p.opt).items() if n != "MPIN"}
        with mock.patch.object(sys.modules["A84FS"], "BUILD", "1700000002.bbbbbbb"):
            self.assertEqual(self.update(r), (0, "Packages: network\n"))
            self.assertEqual({n: bytes(b) for n, b in p.d.items()}, dict(new, **p.opt))
        self.assertIn("network", self.pacman(r, "pacman -Q"))
        self.pacman(r, "pacman -R --noconfirm network")
        self.assertNotIn("MPIN", p.d)
        self.pacman(r, "pacman -S --noconfirm network")
        self.assertEqual(bytes(p.d["MPIN"]), p.opt["MPIN"])

    def test_a_version_without_the_network(self):
        # it installs too; what lies there from an update that was given up is not taken for its network
        r, p, new = self.update_rig(lambda f: [f.pop(n) for n in list(f) if "/net/" in n])
        p.d["MQIN"] = bytearray(b"old" + b"N" + bytes(7))
        st, out = self.update(r)
        self.assertEqual(st, 0, out)
        self.assertIn("warning: the package network did not come", out)
        del p.opt["MPIN"]
        self.assertTrue(self.whole(p, new))

    def test_an_optional_part_that_arrives_damaged(self):
        def change(f):
            n = next(x for x in f if x.endswith("MPIC"))
            f[n] = f[n][:-1] + b"!"
        r, p, new = self.update_rig(change)
        self.assertEqual(self.update(r)[0], 1)
        self.assertNotIn("MQIX", p.d)

    def test_older_updaters_never_see_them(self):
        import a84nrelease
        with tempfile.TemporaryDirectory() as d:
            a84nrelease.write(d, {"MPIM": b"x"}, key="", opt={"MPIC": b"APK1", "MPIN": b"A84M"})
            self.assertEqual(sorted(str(f.relative_to(d)) for f in Path(d).rglob("*") if f.is_file()), ["MPIM", "net/MPIN", "net/parts", "opt/MPIC", "opt/parts", "parts"])
            self.assertNotIn("MPIC", Path(d, "parts").read_text())
            self.assertNotIn("MPIN", Path(d, "parts").read_text() + Path(d, "opt/parts").read_text())

    def test_ten_packs(self):
        # Y and Z are packs as well: the header X is still the last, and all of them go again
        import A84SF
        self.parts = lambda built, seed, real=self.parts: dict(
            real(built, seed), **{"MPI" + c: b"APK1" + bytes([seed]) * 400 for c in ("RSTUVWYZ" if seed == 2 else "")})
        r, p, new = self.update_rig()
        self.assertEqual(len(new), 12)
        p.fail = "MQIY"
        self.assertEqual(self.update(r)[0], 1)
        self.assertNotIn("MQIX", p.d)
        st, out = self.update(r)
        self.assertEqual(st, 0, out)
        self.assertTrue(self.whole(p, new))
        self.assertEqual(p.log[-1][0], "MQIX")
        A84SF.drop("MQI")
        self.assertEqual({n[:2] for n in p.d}, {"MP"})

    def test_letters_of_the_packs_in_a_release(self):
        import struct
        import a84nrelease
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "mpim.bin").write_bytes(b"code")
            for i in range(10):
                (d / ("pack%d.bin" % i)).write_bytes(b"%d" % i)
            (d / "mpix.bin").write_bytes(struct.pack("<20I", 0x3458504D, 0, 0, zlib.crc32(b"code"), *[0] * 12, 7, 8, 0, 0))
            p, when = a84nrelease.parts(d)
            self.assertEqual((p["MPIW"], p["MPIY"], p["MPIZ"], p["MPIX"][:4], when), (b"7", b"8", b"9", b"MPX4", 7))
            code = "import runpy; print([n for n, _ in runpy.run_path('native/mpflash/tools/store_mpvars.py')['VARS']])"
            sent = subprocess.run([sys.executable, "-c", code], env=dict(os.environ, IMAGE_DIR=str(d)), capture_output=True, text=True).stdout
            self.assertEqual(sent.strip(), str(["mpi" + c for c in "mxpqrstuvwyz"]))    # (over USB the same)
            (d / "build").write_text("7.abcdef0")
            with mock.patch.object(a84nrelease, "IMAGE", d), mock.patch.object(a84nrelease.a84update, "ok_build", lambda b: True), \
                    mock.patch.object(a84nrelease, "parts", lambda: (p, when)), mock.patch.object(sys, "argv", ["x", "--publish"]):
                with self.assertRaisesRegex(SystemExit, "10 packs"):        # (an older Arch84 could not take it)
                    a84nrelease.main()

    def test_it_goes_on_where_it_was_stopped(self):
        import A84SF
        r, p, new = self.update_rig()
        p.fail = "MQIP"
        st, out = self.update(r)
        self.assertEqual(st, 1)
        self.assertIn("this version stays", out)
        self.assertFalse(A84SF.waiting())
        self.assertNotIn("MQIX", p.d)
        del p.log[:]
        self.assertEqual(self.update(r)[0], 0)
        self.assertNotIn(("MQIM", 5000), p.log)     # (that one was here)
        self.assertTrue(self.whole(p, new))

    def test_what_did_not_change_is_not_downloaded(self):
        r, p, new = self.update_rig()
        p.d["MPIP"] = new["MPIP"]
        asked = []
        real = r.bridge.fetch_body
        r.bridge.fetch_body = lambda u: (asked.append(u.rsplit("/", 1)[1]), real(u))[1]
        self.assertEqual(self.update(r)[0], 0)
        self.assertEqual(sorted(asked), ["MPIC", "MPIH", "MPIK", "MPIM", "MPIN", "MPIQ", "MPIX", "parts", "parts", "parts"])
        self.assertTrue(self.whole(p, new))

    def test_a_damaged_part_never_makes_a_whole_set(self):
        def change(f):
            n = next(x for x in f if x.endswith("MPIQ"))
            f[n] = f[n][:-1] + b"!"
        r, p, new = self.update_rig(change)
        st, out = self.update(r)
        self.assertEqual(st, 1)
        self.assertIn("damaged", out)
        self.assertNotIn("MQIX", p.d)

    def test_a_part_that_is_too_long_or_short(self):
        for cut in (b"", b"xxxx"):
            def change(f):
                n = next(x for x in f if x.endswith("MPIP"))
                f[n] = f[n][:-4] + cut + cut
            r, p, new = self.update_rig(change)
            self.assertEqual(self.update(r)[0], 1)
            self.assertNotIn("MQIX", p.d)

    def test_a_full_archive(self):
        r, p, new = self.update_rig(free=20000)
        st, out = self.update(r)
        self.assertEqual((st, p.log), (1, []))
        self.assertIn("free", out)

    def test_the_older_version_goes(self):
        import A84SF
        r, p, new = self.update_rig()
        p.d.update({"MQ" + n[2:]: b for n, b in self.parts(1600000000, 3).items()})
        A84SF.tidy()
        self.assertEqual({n[:2] for n in p.d}, {"MP"})
        self.assertEqual(p.log[0], ("MQIX", 0))

    def test_the_bridge_checks_the_signature(self):
        import a84bridge
        import a84nrelease
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        key = os.path.join(d.name, "key")
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", key], check=True)
        a84nrelease.write(d.name + "/b", self.parts(5, 5), key)
        base = a84bridge.SYS_URL + "b/"
        files = {base + n: Path(d.name, "b", n).read_bytes() for n in os.listdir(d.name + "/b")}
        files.update({a84bridge.INDEX_URL: b"", a84bridge.INDEX_URL + ".sig": a84release.sign(b"", key)})
        b = a84bridge.Bridge(None, None, ("doopydoop364.github.io",))
        b.fetch_body = files.__getitem__
        real = U.verify
        with mock.patch.object(U, "verify", lambda data, sig, testing=False: real(data, sig, key + ".pub")):
            ask = lambda n: b.op_get((base + n + "#+").encode())
            self.assertEqual(ask("MPIM"), b"\0" + files[base + "MPIM"])
            self.assertEqual(ask("parts")[0], 0)
            files[base + "MPIP"] += b"!"
            self.assertEqual(ask("MPIP")[0], a84bridge.DENIED)
            files[base + "parts"] += b"MPIZ 1 1-1 00\n"
            b.cache.clear()
            self.assertEqual(ask("parts")[0], a84bridge.DENIED)
            self.assertEqual(ask("MPIM")[0], a84bridge.DENIED)


class TestingKeyTests(unittest.TestCase):
    """the key GitHub signs with is good for the channel testing, and for nothing that everyone gets"""
    def setUp(self):
        import a84bridge
        import a84nrelease
        import a84release
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        d = t.name
        for k in "main", "test", "other":
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", d + "/" + k], check=True)
        for p in (mock.patch.object(U, "TESTKEY", d + "/test.pub"), mock.patch.object(U.verify, "__defaults__", (d + "/main.pub", False))):
            p.start()
            self.addCleanup(p.stop)
        self.B, self.files = a84bridge, {}
        self.sign = lambda data, key: a84release.sign(data, d + "/" + key)
        text = a84nrelease.listing({"MPIM": b"code"})
        for key in "main", "test", "other":
            base = a84bridge.SYS_URL + "5." + key + "/"
            self.files.update({base + "parts": text, base + "parts.sig": self.sign(text, key), base + "MPIM": b"code"})
        self.index(a84bridge.INDEX_URL, "5.main", "main")

    def index(self, url, build, key):
        text = ("arch84\t0.0.9\t%s\t5\tnative\t\t\t\t\tx\n" % build).encode()
        self.files.update({url: text, url + ".sig": self.sign(text, key)})

    def get(self, url):
        b = self.B.Bridge(None, None, ("doopydoop364.github.io",))
        b.fetch_body = self.files.__getitem__
        return b.op_get(url.encode())[0]

    def test_each_index_and_its_keys(self):
        for url, good in ((self.B.INDEX_URL, ("main",)), (self.B.TEST_INDEX_URL, ("main", "test"))):
            for key in "main", "test", "other":
                self.index(url, "5.main", key)
                self.assertEqual(self.get(url), 0 if key in good else self.B.DENIED, (url, key))

    def test_parts(self):
        for key, want in (("main", 0), ("test", 0), ("other", self.B.DENIED)):
            for n in "parts", "MPIM":
                self.assertEqual(self.get(self.B.SYS_URL + "5." + key + "/" + n), want, (key, n))

    def test_the_testing_key_is_no_good_for_a_stable_version(self):
        self.index(self.B.INDEX_URL, "5.test", "main")
        for n in "parts", "MPIM":
            self.assertEqual(self.get(self.B.SYS_URL + "5.test/" + n), self.B.DENIED)

        self.files.update({self.B.SYS_URL + "5.test/opt/" + k.rsplit("/", 1)[1]: v for k, v in list(self.files.items()) if "/5.test/" in k})
        self.assertEqual(self.get(self.B.SYS_URL + "5.test/opt/MPIM"), self.B.DENIED)

    def test_the_folder(self):
        from A84PN import mirror
        from A84FS import VFS
        v = VFS()
        v.uid = 0
        self.assertTrue(mirror(v).endswith("/pkgs"))
        with mock.patch.object(v, "lines", lambda p: ["channel = testing"]):
            self.assertTrue(mirror(v).endswith("/pkgs-testing"))

    def test_rows_of_testing_are_not_in_stable(self):
        import mkrepo
        from types import SimpleNamespace as N
        with tempfile.TemporaryDirectory() as d:
            row = lambda b, ch: "\t".join(["arch84", "0.0.9", b, "5", ch])
            put = lambda b, ch: mkrepo.system_rows(d, (N(channel=ch), row(b, ch), []), ch.endswith("testing"))
            self.assertEqual(put("1.a", "native"), [row("1.a", "native")])
            self.assertEqual(put("2.b", "native-testing"), [row("2.b", "native-testing")])
            self.assertEqual(put("2.b", "native"), [row("2.b", "native")])


# (the tests of FastTests itself run in test_net.py)
for _n in dir(N.FastTests):
    if _n.startswith("test_"):
        setattr(InFlashTests, _n, None)

if __name__ == "__main__":
    unittest.main()
