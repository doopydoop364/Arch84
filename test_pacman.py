"""pacman / makepkg and the .ar84 package format (A84PM PD PI PB PX)."""
import random
import sys
import unittest

from testutil import *
from A84SH import Shell
from A84KN import Kernel
from A84MS import MemStorage
from A84PM import PkgError, Sum, esc, ok_path, ok_name, ok_ver, vkey, MAGIC
import A84PI
import A84PR
from A84PS import scan


class T:
    def __init__(self):
        self.text = ""

    def write(self, s):
        self.text += s.replace("\x01", "E:")

    def post(self, s, pending=False):
        pass

    def busy(self):
        pass

    def clear(self):
        pass


def mk(storage=None):
    t = T()
    sh = Shell(Kernel(storage or MemStorage()), t)
    return sh, t


def run(sh, t, line):
    t.text = ""
    sh.execute(line)
    if "prompt" in vars(sh):        # pacman -Su: something for the next prompt
        try:
            sh.prompt()
        except MemoryError:
            pass
    return t.text


def pkg_lines(name, version, entries, desc="", depends=(), chunk=256):
    """valid package lines; entries: ("D", path) | ("F", path, text)"""
    lines = [MAGIC, "name " + name, "version " + version]
    if desc:
        lines.append("desc " + esc(desc))
    if depends:
        lines.append("depends " + " ".join(depends))
    n = 0
    for e in entries:
        n += 1
        if e[0] == "D":
            lines.append("D\t" + e[1])
        else:
            s = Sum()
            s.add(e[2])
            lines.append("F\t%s\t%d\t%s" % (e[1], len(e[2]), s.hex()))
            for i in range(0, len(e[2]), chunk):
                lines.append("+\t" + esc(e[2][i:i + chunk]))
    return lines, n


def seal(lines, n, bad_sum=False, bad_n=None):
    tot = Sum()
    for l in lines:
        tot.add(l + "\n")
    return lines + ["END\t%d\t%s" % (n if bad_n is None else bad_n, "0-0" if bad_sum else tot.hex())]


def pkg_text(name, version, entries, **kw):
    seal_kw = {k: kw.pop(k) for k in ("bad_sum", "bad_n") if k in kw}
    lines, n = pkg_lines(name, version, entries, **kw)
    return "\n".join(seal(lines, n, **seal_kw)) + "\n"


def install_text(sh, text, path="/home/evo/p.ar84"):
    sh.vfs.write(path, text)
    return A84PI.install(sh.vfs, path)


BASIC = [("D", "/usr/bin"), ("D", "/opt/hi"), ("F", "/usr/bin/hi", "echo hi $1\n"), ("F", "/opt/hi/data", "d\ta\\b\n\x01é€")]


class FormatTests(unittest.TestCase):
    def test_name_version_path_rules(self):
        for n in ("a", "foo-bar", "x.y_z+1", "0ad"):
            self.assertTrue(ok_name(n), n)
        for n in ("", "-a", "A", "a b", "a/b", "x" * 25, "é"):
            self.assertFalse(ok_name(n), n)
        for v in ("1", "1.0.2", "r5_a+b", "2024Q1"):
            self.assertTrue(ok_ver(v), v)
        for v in ("", "1-2", "a b", "1" * 17, "é"):
            self.assertFalse(ok_ver(v), v)
        good = ["/usr/bin/x", "/opt/a/b", "/etc/x.conf", "/home/evo/x", "/var/lib/foo/x", "/usr/share/a b"]
        bad = ["usr/bin/x", "/usr/bin/../x", "/usr/./x", "/usr//x", "/usr/x/", "/", "/usr", "/etc", "/dev/x", "/proc/x",
               "/tmp/x", "/boot/x", "/run/x", "/root/x", "/etc/version", "/etc/hostname", "/etc/profile", "/etc/clock",
               "/home/evo/.profile", "/home/evo/.ashrc", "/home/evo/.ash_history", "/var/lib/pacman/local/x/files",
               "/var/lib/pacman", "/var/cache/pacman/pkg/x", "/usr/b\tin/x", "/usr/b\nin/x", "/" + "a" * 200]
        for p in good:
            self.assertTrue(ok_path(p), p)
        for p in bad:
            self.assertFalse(ok_path(p), p)

    def test_version_ordering(self):
        order = ["0.9", "1.0", "1.0.1", "1.2", "1.10", "2"]
        for i in range(len(order) - 1):
            self.assertLess(vkey(order[i]), vkey(order[i + 1]), order[i])

    def test_scan_reports_everything(self):
        sh, t = mk()
        sh.vfs.write("/home/evo/p.ar84", pkg_text("demo", "1.2", BASIC, desc="A\tdemo\nx", depends=("a", "b")))
        m = scan(sh.vfs, "/home/evo/p.ar84")
        self.assertEqual((m["name"], m["version"], m["desc"], m["depends"]), ("demo", "1.2", "A\tdemo\nx", ["a", "b"]))
        self.assertEqual(m["dirs"], ["/usr/bin", "/opt/hi"])
        self.assertEqual([f[0] for f in m["files"]], ["/usr/bin/hi", "/opt/hi/data"])


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()

    def r(self, line):
        return run(self.sh, self.t, line)

    def snap(self):
        return walk(self.sh.vfs)

    def test_install_query_remove_roundtrip(self):
        before = self.snap()
        meta, old = install_text(self.sh, pkg_text("demo", "1.0", BASIC, desc="demo pkg"))
        self.assertIsNone(old)
        self.assertEqual(self.sh.vfs.read("/opt/hi/data"), "d\ta\\b\n\x01é€")
        self.assertEqual(self.r("pacman -Qm"), "demo 1.0\n")
        self.assertIn("Description : demo pkg", self.r("pacman -Qi demo"))
        self.assertEqual(self.r("pacman -Ql demo"), "demo /usr/bin/hi\ndemo /opt/hi/data\n")
        self.assertEqual(self.r("pacman -Qk demo"), "demo: 2 total files, 0 altered files\n")
        self.assertEqual(self.r("pacman -Qo /usr/bin/hi"), "/usr/bin/hi is owned by demo 1.0\n")
        self.assertEqual(self.r("hi there"), "hi there\n")
        self.assertEqual(self.r("pacman -R demo"), "removed demo 1.0\n")
        after = self.snap()
        after.pop("/home/evo/p.ar84", None); before.pop("/home/evo/p.ar84", None)
        # only the empty pacman database directories remain from the install
        for k in list(after):
            if k.startswith("/var/lib/pacman"):
                after.pop(k)
        self.assertEqual(after, before)

    def test_created_dirs_are_removed_existing_dirs_kept(self):
        install_text(self.sh, pkg_text("demo", "1.0", BASIC))
        self.assertTrue(self.sh.vfs.isdir("/opt/hi"))
        self.r("pacman -R demo")
        self.assertFalse(self.sh.vfs.exists("/opt/hi"))
        self.assertTrue(self.sh.vfs.isdir("/usr/bin"))
        self.assertFalse(self.sh.vfs.exists("/opt"))                # /opt was created by the package too
        self.sh.vfs.mkdir("/opt")
        install_text(self.sh, pkg_text("demo", "1.0", BASIC))
        self.sh.vfs.write("/opt/hi/mine", "user file")
        self.r("pacman -R demo")
        self.assertTrue(self.sh.vfs.isfile("/opt/hi/mine"))         # a dir with foreign content stays

    def test_upgrade_removes_stale_files_and_updates_db(self):
        install_text(self.sh, pkg_text("demo", "1.0", BASIC))
        v2 = [("D", "/usr/bin"), ("F", "/usr/bin/hi", "echo v2\n"), ("F", "/usr/bin/new", "echo new\n")]
        meta, old = install_text(self.sh, pkg_text("demo", "2.0", v2))
        self.assertEqual(old, "1.0")
        self.assertFalse(self.sh.vfs.exists("/opt/hi/data"))
        self.assertFalse(self.sh.vfs.exists("/opt/hi"))
        self.assertEqual(self.r("hi"), "v2\n")
        self.assertEqual(self.r("pacman -Qm"), "demo 2.0\n")
        self.assertEqual(self.r("pacman -Qk demo"), "demo: 2 total files, 0 altered files\n")
        meta, old = install_text(self.sh, pkg_text("demo", "1.0", BASIC))      # downgrade
        self.assertEqual(old, "2.0")
        self.assertFalse(self.sh.vfs.exists("/usr/bin/new"))

    def test_conflicts(self):
        self.sh.vfs.write("/usr/bin/hi", "mine")
        with self.assertRaises(PkgError) as c:
            install_text(self.sh, pkg_text("demo", "1.0", BASIC))
        self.assertIn("exists in filesystem", str(c.exception))
        self.assertEqual(self.sh.vfs.read("/usr/bin/hi"), "mine")
        self.sh.vfs.remove("/usr/bin/hi")
        install_text(self.sh, pkg_text("demo", "1.0", BASIC))
        with self.assertRaises(PkgError) as c:
            install_text(self.sh, pkg_text("other", "1.0", [("F", "/usr/bin/hi", "x")]))
        self.assertIn("owned by demo", str(c.exception))
        self.sh.vfs.mkdir("/usr/bin/adir")
        with self.assertRaises(PkgError):
            install_text(self.sh, pkg_text("o2", "1", [("F", "/usr/bin/adir", "x")]))
        self.sh.vfs.write("/opt/f", "x")
        with self.assertRaises(PkgError):
            install_text(self.sh, pkg_text("o3", "1", [("F", "/opt/f/inner", "x")]))
        self.assertEqual(self.r("pacman -Qm"), "demo 1.0\n")

    def test_dependencies(self):
        with self.assertRaises(PkgError) as c:
            install_text(self.sh, pkg_text("app", "1", [("F", "/usr/bin/app", "x")], depends=("lib",)))
        self.assertIn("missing dependency: lib", str(c.exception))
        install_text(self.sh, pkg_text("lib", "1", [("F", "/usr/lib/lib.txt", "L")]))
        install_text(self.sh, pkg_text("app", "1", [("F", "/usr/bin/app", "x")], depends=("lib",)))
        self.assertIn("required by app", self.r("pacman -R lib"))
        self.assertTrue(self.sh.vfs.exists("/usr/lib/lib.txt"))
        self.r("pacman -R app")
        self.assertIn("removed lib", self.r("pacman -R lib"))

    def test_repo_install_resolves_dependencies_and_picks_latest(self):
        v = self.sh.vfs
        v.mkdir("/tmp/s")
        for name, ver, deps, body in (("lib", "1.9", "", "old"), ("lib", "1.10", "", "new"), ("app", "1", "-d lib", "app")):
            for d in ("/tmp/s/usr", "/tmp/s/usr/bin"):
                if not v.exists(d):
                    v.mkdir(d)
            v.write("/tmp/s/usr/bin/" + name, body)
            self.assertIn("built", self.r("makepkg %s /tmp/s %s %s" % (deps, name, ver)).replace("makepkg: ", ""))
            v.remove("/tmp/s/usr/bin/" + name)
        out = self.r("pacman -S app")
        self.assertEqual(out, "installed lib 1.10 (1 files)\ninstalled app 1 (1 files)\n")
        self.assertEqual(v.read("/usr/bin/lib"), "new")
        self.assertEqual(self.r("pacman -Sl"), "app 1\nlib 1.10\nlib 1.9\n")
        self.assertIn("target not found: nosuch", self.r("pacman -S nosuch"))

    def test_dependency_loop_is_reported(self):
        v = self.sh.vfs
        for name, dep in (("a", "b"), ("b", "a")):
            v.write("/home/evo/x", "x")
            v.mkdir("/tmp/" + name); v.mkdir("/tmp/%s/usr" % name); v.write("/tmp/%s/usr/%s" % (name, name), name)
            self.r("makepkg -d %s /tmp/%s %s 1" % (dep, name, name))
        self.assertIn("dependency loop", self.r("pacman -S a"))

    def test_verify_detects_changes(self):
        install_text(self.sh, pkg_text("demo", "1.0", BASIC))
        self.sh.vfs.write("/usr/bin/hi", "echo hi $1\n")           # same text: fine
        self.assertIn("0 altered", self.r("pacman -Qk"))
        self.sh.vfs.write("/usr/bin/hi", "echo ho $1\n")
        self.assertIn("(modified)", self.r("pacman -Qk demo"))
        self.sh.vfs.remove("/opt/hi/data")
        out = self.r("pacman -Qk demo")
        self.assertIn("(missing)", out)
        self.assertIn("2 altered", out)
        self.assertEqual(self.sh.status, 1)

    def test_state_survives_sync_and_reload(self):
        ms = MemStorage()
        sh, t = mk(ms)
        install_text(sh, pkg_text("demo", "1.0", BASIC))
        sh.k.sync()
        sh2, t2 = mk(ms)
        self.assertEqual(run(sh2, t2, "pacman -Qk demo"), "demo: 2 total files, 0 altered files\n")
        self.assertEqual(run(sh2, t2, "hi z"), "hi z\n")
        self.assertEqual(run(sh2, t2, "pacman -R demo"), "removed demo 1.0\n")

    def test_big_and_odd_data_roundtrip(self):
        rng = random.Random(3)
        data = "".join(rng.choice("ab\\\n\t\r é€漢.") for _ in range(5000))
        install_text(self.sh, pkg_text("blob", "1", [("F", "/opt/blob", data)]))
        self.assertEqual(self.sh.vfs.read("/opt/blob"), data)
        from A84BL import Ext
        self.assertIsInstance(self.sh.vfs.get("/opt/blob").data, Ext)
        install_text(self.sh, pkg_text("empty", "1", [("F", "/opt/empty", "")]))
        self.assertEqual(self.sh.vfs.read("/opt/empty"), "")

    def test_large_file_install_streams_without_appending_to_the_vfs(self):
        data = "ab漢\n" * 1500
        self.sh.vfs.write("/home/evo/stream.ar84", pkg_text("stream", "1", [
            ("F", "/opt/stream", data)]))
        real = self.sh.vfs.append

        def no_large_append(path, text):
            if path == "/opt/stream":
                raise AssertionError("large file used heap append")
            return real(path, text)

        self.sh.vfs.append = no_large_append
        try:
            A84PI.install(self.sh.vfs, "/home/evo/stream.ar84")
        finally:
            self.sh.vfs.append = real
        self.assertEqual(self.sh.vfs.read("/opt/stream"), data)

    def test_list_failure_during_stream_restores_old_package(self):
        install_text(self.sh, pkg_text("demo", "1", BASIC))
        self.sh.vfs.write("/home/evo/stream.ar84", pkg_text("demo", "2", [
            ("F", "/usr/bin/hi", "new" * 2000)]))
        before = walk(self.sh.vfs)
        busy_before = set(getattr(self.sh.vfs, "blob_busy", set()))
        real = self.sh.vfs.store.put
        calls = [0]

        def fail_second_blob(name, values):
            if name.startswith("X"):
                calls[0] += 1
                if calls[0] == 2:
                    raise MemoryError("list full")
            return real(name, values)

        self.sh.vfs.store.put = fail_second_blob
        try:
            with self.assertRaises(PkgError):
                A84PI.install(self.sh.vfs, "/home/evo/stream.ar84")
        finally:
            self.sh.vfs.store.put = real
        self.assertEqual(walk(self.sh.vfs), before)
        self.assertEqual(self.sh.vfs.blob_busy, busy_before)
        self.assertEqual(run(self.sh, self.t, "pacman -Qm"), "demo 1\n")


class RejectTests(unittest.TestCase):
    """every malformed package must fail with PkgError and change nothing"""

    def setUp(self):
        self.sh, self.t = mk()
        install_text(self.sh, pkg_text("keep", "1", [("F", "/opt/keep", "k")]))
        self.before = walk(self.sh.vfs)

    def reject(self, text, expect=None):
        self.sh.vfs.write("/home/evo/bad.ar84", text)
        self.before["/home/evo/bad.ar84"] = text
        with self.assertRaises(PkgError) as c:
            A84PI.install(self.sh.vfs, "/home/evo/bad.ar84")
        if expect:
            self.assertIn(expect, str(c.exception))
        self.assertEqual(walk(self.sh.vfs), self.before)

    def test_bad_paths(self):
        for p in ("usr/x", "/usr/../etc/x", "/dev/x", "/proc/x", "/etc/version", "/etc/profile", "/tmp/x",
                  "/var/lib/pacman/local/keep/files", "/var/cache/pacman/pkg/x", "/usr", "/", "/home/evo/.ash_history"):
            self.reject(pkg_text("bad", "1", [("F", p, "x")]), "path not allowed")
            self.reject(pkg_text("bad", "1", [("D", p)]), "path not allowed")

    def test_bad_header_values(self):
        self.reject(pkg_text("Bad", "1", [("F", "/opt/x", "x")]), "bad package name")
        self.reject(pkg_text("bad", "1-2", [("F", "/opt/x", "x")]), "bad package version")
        self.reject(pkg_text("bad", "1", [("F", "/opt/x", "x")], depends=("A b",)), "dependency")

    def test_structure_errors(self):
        ok_lines, n = pkg_lines("bad", "1", [("F", "/opt/x", "hello")])
        self.reject("", "empty")
        self.reject("not a package\n", "not an .ar84")
        self.reject("\n".join(ok_lines) + "\n", "truncated")
        self.reject("\n".join(seal(ok_lines, n, bad_sum=True)) + "\n", "checksum")
        self.reject("\n".join(seal(ok_lines, n, bad_n=5)) + "\n", "entry count")
        self.reject("\n".join(seal(ok_lines, n)) + "\nextra\n", "after END")
        lines = list(ok_lines)
        lines[4] = "+\t" + esc("hellx")                       # data differs from the file sum
        self.reject("\n".join(seal(lines, n)) + "\n", "file checksum")
        lines = list(ok_lines)
        lines[3] = lines[3].replace("\t5\t", "\t4\t")
        self.reject("\n".join(seal(lines, n)) + "\n", "size mismatch")
        lines = [ok_lines[0], "D\t/opt/d"] + ok_lines[1:]
        self.reject("\n".join(seal(lines, n + 1)) + "\n", "missing name")

    def test_duplicates_and_nesting(self):
        self.reject(pkg_text("bad", "1", [("F", "/opt/x", "a"), ("F", "/opt/x", "b")]), "duplicate")
        self.reject(pkg_text("bad", "1", [("F", "/opt/x", "a"), ("D", "/opt/x")]), "duplicate")
        self.reject(pkg_text("bad", "1", [("F", "/opt/x", "a"), ("F", "/opt/x/y", "b")]), "file used as directory")

    def test_limits(self):
        self.reject(pkg_text("bad", "1", [("F", "/opt/f%d" % i, "x") for i in range(301)]), "too many")
        self.reject(pkg_text("bad", "1", [("F", "/opt/big", "x" * 20001)]), "too large")

    def test_header_after_entries_and_bad_escape(self):
        lines, n = pkg_lines("bad", "1", [("F", "/opt/x", "a")])
        lines.append("desc late")
        self.reject("\n".join(seal(lines, n)) + "\n", "header after")
        s = Sum(); s.add("a")
        lines = [MAGIC, "name bad", "version 1", "F\t/opt/x\t1\t" + s.hex(), "+\ta\\q"]
        self.reject("\n".join(seal(lines, 1)) + "\n")

    def test_oversized_record_is_rejected_before_installation(self):
        self.reject(pkg_text("bad", "1", [("F", "/opt/x", "x")],
                             desc="d" * 1500), "record too long")

    def test_package_cannot_overwrite_itself(self):
        text = pkg_text("bad", "1", [("F", "/home/evo/bad.ar84", "x")])
        self.reject(text, "contains itself")

    def test_nothing_of_a_conflicting_package_is_written(self):
        self.sh.vfs.write("/opt/clash", "mine")
        self.before = walk(self.sh.vfs)
        self.reject(pkg_text("bad", "1", [("D", "/opt/newdir"), ("F", "/opt/newdir/a", "a"), ("F", "/opt/clash", "x")]),
                    "exists in filesystem")

    def test_random_damage_never_corrupts(self):
        good = pkg_text("fz", "1.0", BASIC, desc="d", depends=("keep",))
        rng = random.Random(8)
        installed = rejected = 0
        for _ in range(500):
            lines = good.split("\n")
            kind = rng.randrange(6)
            i = rng.randrange(len(lines))
            if kind == 0:
                del lines[i]
            elif kind == 1:
                lines.insert(i, lines[rng.randrange(len(lines))])
            elif kind == 2 and lines[i]:
                j = rng.randrange(len(lines[i]))
                lines[i] = lines[i][:j] + rng.choice("x\t \\/.0") + lines[i][j + 1:]
            elif kind == 3:
                lines[i], lines[rng.randrange(len(lines))] = lines[rng.randrange(len(lines))], lines[i]
            elif kind == 4 and lines[i]:
                lines[i] = lines[i][:rng.randrange(len(lines[i]))]
            else:
                lines = lines[:rng.randrange(len(lines))]
            text = "\n".join(lines)
            sh, t = mk()
            install_text(sh, pkg_text("keep", "1", [("F", "/opt/keep", "k")]))
            snap = walk(sh.vfs)
            sh.vfs.write("/home/evo/p.ar84", text)
            snap["/home/evo/p.ar84"] = text
            try:
                meta, old = A84PI.install(sh.vfs, "/home/evo/p.ar84")
                installed += 1
                for p, size, s in meta["files"]:
                    self.assertTrue(sh.vfs.isfile(p))
                self.assertIn(run(sh, t, "pacman -Qk fz"), ("fz: 2 total files, 0 altered files\n",))
            except PkgError:
                rejected += 1
                self.assertEqual(walk(sh.vfs), snap, text)
        self.assertGreater(rejected, 300)


class RollbackTests(unittest.TestCase):
    def test_large_file_database_failure_restores_external_state(self):
        sh, t = mk()
        sh.vfs.write("/home/evo/p.ar84", pkg_text("demo", "1", [
            ("F", "/opt/demo/data", "x" * 1400)]))
        before = walk(sh.vfs)
        external_before = sh.vfs.ext
        real = A84PI.db_write
        A84PI.db_write = lambda vfs, meta: (_ for _ in ()).throw(MemoryError())
        try:
            with self.assertRaises(PkgError):
                A84PI.install(sh.vfs, "/home/evo/p.ar84")
        finally:
            A84PI.db_write = real
        self.assertEqual(walk(sh.vfs), before)
        self.assertEqual(sh.vfs.ext, external_before)

    def test_remove_database_failure_restores_files(self):
        sh, t = mk()
        install_text(sh, pkg_text("demo", "1.0", BASIC))
        before = walk(sh.vfs)
        real = A84PR.db_remove
        A84PR.db_remove = lambda vfs, name: (_ for _ in ()).throw(MemoryError())
        try:
            with self.assertRaises(PkgError) as caught:
                A84PR.remove(sh.vfs, "demo")
        finally:
            A84PR.db_remove = real
        self.assertIn("rolled back", str(caught.exception))
        self.assertEqual(walk(sh.vfs), before)

    def test_upgrade_database_failure_restores_old_files_and_entry(self):
        sh, t = mk()
        install_text(sh, pkg_text("demo", "1.0", BASIC))
        old_db = sh.vfs.read("/var/lib/pacman/local/demo")
        sh.vfs.write("/home/evo/p2.ar84", pkg_text("demo", "2.0", [
            ("F", "/usr/bin/hi", "new"), ("F", "/usr/bin/added", "added")]))
        before = walk(sh.vfs)
        real = A84PI.db_write
        A84PI.db_write = lambda vfs, meta: (_ for _ in ()).throw(MemoryError())
        try:
            with self.assertRaises(PkgError):
                A84PI.install(sh.vfs, "/home/evo/p2.ar84")
        finally:
            A84PI.db_write = real
        self.assertEqual(walk(sh.vfs), before)
        self.assertEqual(sh.vfs.read("/var/lib/pacman/local/demo"), old_db)
        self.assertFalse(sh.vfs.exists("/usr/bin/added"))

    def test_archive_changed_after_scan_rolls_back(self):
        sh, t = mk()
        good = pkg_text("demo", "1", [("F", "/opt/one", "one")])
        changed = pkg_text("demo", "1", [("F", "/opt/two", "two")])
        sh.vfs.write("/home/evo/p.ar84", good)
        before = walk(sh.vfs)
        real = A84PI.scan

        def swap_after_scan(vfs, path):
            result = real(vfs, path)
            vfs.write(path, changed)
            return result

        A84PI.scan = swap_after_scan
        try:
            with self.assertRaises(PkgError) as caught:
                A84PI.install(sh.vfs, "/home/evo/p.ar84")
        finally:
            A84PI.scan = real
        self.assertIn("changed between validation", str(caught.exception))
        before["/home/evo/p.ar84"] = changed
        self.assertEqual(walk(sh.vfs), before)

    def test_interrupted_sync_selects_old_or_new_package_snapshot(self):
        st = MemStorage()
        sh, t = mk(st)
        install_text(sh, pkg_text("demo", "1.0", BASIC))
        sh.k.sync()
        install_text(sh, pkg_text("demo", "2.0", [
            ("F", "/usr/bin/hi", "new"), ("F", "/usr/bin/added", "added")]))
        real = st.put

        def fail_meta(name, data):
            if name == "A84":
                raise OSError("interrupted meta write")
            return real(name, data)

        st.put = fail_meta
        try:
            with self.assertRaises(Exception):
                sh.k.sync()
        finally:
            st.put = real
        old = Kernel(st)
        self.assertEqual(old.vfs.read("/usr/bin/hi"), "echo hi $1\n")
        self.assertFalse(old.vfs.exists("/usr/bin/added"))
        sh.k.sync()
        new = Kernel(st)
        self.assertEqual(new.vfs.read("/usr/bin/hi"), "new")
        self.assertEqual(new.vfs.read("/usr/bin/added"), "added")

    def test_package_snapshot_at_each_store_boundary(self):
        old_text = "old" * 450
        new_text = "new" * 450
        for after in (False, True):
            for cut in range(1, 18):
                st = MemStorage()
                sh, t = mk(st)
                install_text(sh, pkg_text("demo", "1", [
                    ("F", "/opt/pkg/data", old_text)]))
                sh.k.sync()
                install_text(sh, pkg_text("demo", "2", [
                    ("F", "/opt/pkg/data", new_text)]))
                real = st.put
                calls = [0]

                def interrupt(name, data):
                    calls[0] += 1
                    if after:
                        real(name, data)
                    if calls[0] == cut:
                        raise OSError("power cut")
                    if not after:
                        real(name, data)

                st.put = interrupt
                try:
                    try:
                        sh.k.sync()
                    except Exception:
                        pass
                finally:
                    st.put = real
                if calls[0] < cut:
                    break
                recovered = Kernel(st)
                meta = A84PI.db_read(recovered.vfs, "demo")
                content = recovered.vfs.read("/opt/pkg/data")
                self.assertIn((meta["version"], content),
                              (("1", old_text), ("2", new_text)), (after, cut))

    def test_failure_midway_restores_everything(self):
        for fail_at in range(1, 9):
            sh, t = mk()
            install_text(sh, pkg_text("demo", "1.0", BASIC))
            sh.vfs.write("/home/evo/keepme", "mine")
            v2 = [("D", "/usr/bin"), ("D", "/opt/newd"), ("F", "/usr/bin/hi", "echo v2 " * 40),
                  ("F", "/opt/newd/file", "n" * 700), ("F", "/opt/hi/data", "changed")]
            sh.vfs.write("/home/evo/p2.ar84", pkg_text("demo", "2.0", v2))
            before = walk(sh.vfs)
            real = sh.vfs.append
            count = [0]

            def flaky(path, data, real=real, count=count, fail_at=fail_at):
                if not path.startswith("/home/evo/p2") and not path.startswith("/var/lib"):
                    count[0] += 1
                    if count[0] == fail_at:
                        raise MemoryError()
                return real(path, data)
            sh.vfs.append = flaky
            try:
                A84PI.install(sh.vfs, "/home/evo/p2.ar84")
                done = True
            except PkgError as e:
                done = False
                self.assertIn("rolled back", str(e))
            sh.vfs.append = real
            if not done:
                self.assertEqual(walk(sh.vfs), before, fail_at)
        self.assertTrue(True)

    def test_database_write_failure_rolls_back(self):
        sh, t = mk()
        sh.vfs.write("/home/evo/p.ar84", pkg_text("demo", "1.0", BASIC))
        before = walk(sh.vfs)
        real = A84PI.db_write
        A84PI.db_write = lambda vfs, meta: (_ for _ in ()).throw(MemoryError())
        try:
            with self.assertRaises(PkgError):
                A84PI.install(sh.vfs, "/home/evo/p.ar84")
        finally:
            A84PI.db_write = real
        after = walk(sh.vfs)
        for k in list(after):
            if k.startswith("/var/lib/pacman"):
                after.pop(k)
        for k in list(before):
            if k.startswith("/var/lib/pacman"):
                before.pop(k)
        self.assertEqual(after, before)


class MakepkgTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.v = self.sh.vfs

    def r(self, line):
        return run(self.sh, self.t, line)

    def stage(self):
        for d in ("/tmp/s", "/tmp/s/usr", "/tmp/s/usr/bin", "/tmp/s/opt", "/tmp/s/opt/app", "/tmp/s/opt/app/empty"):
            self.v.mkdir(d)
        self.v.write("/tmp/s/usr/bin/tool", "echo tool\n")
        self.v.write("/tmp/s/opt/app/readme", "r" * 600)

    def test_build_scan_install(self):
        self.stage()
        out = self.r("makepkg /tmp/s tool 0.1 A tool for tests")
        self.assertEqual(out, "built /var/cache/pacman/pkg/tool-0.1.ar84 (2 files, 610 chars)\n")
        m = scan(self.v, "/var/cache/pacman/pkg/tool-0.1.ar84")
        self.assertEqual(m["desc"], "A tool for tests")
        self.assertEqual(m["dirs"], ["/opt/app", "/opt/app/empty", "/usr/bin"])
        self.assertIn("installed tool 0.1", self.r("pacman -U /var/cache/pacman/pkg/tool-0.1.ar84"))
        self.assertTrue(self.v.isdir("/opt/app/empty"))
        self.assertEqual(self.v.read("/opt/app/readme"), "r" * 600)
        self.assertEqual(self.r("tool"), "tool\n")

    def test_build_errors(self):
        self.stage()
        self.assertIn("usage", self.r("makepkg /tmp/s tool"))
        self.assertIn("bad package name", self.r("makepkg /tmp/s Tool 1"))
        self.assertIn("bad package name", self.r("makepkg /tmp/s tool 1-2"))
        self.assertIn("No such file", self.r("makepkg /nodir tool 1"))
        self.v.mkdir("/tmp/s/tmp")
        self.assertIn("path not allowed", self.r("makepkg /tmp/s tool 1"))
        self.v.remove("/tmp/s/tmp")
        self.v.write("/tmp/s/usr/bin/big", "x" * 20001)
        self.assertIn("too large", self.r("makepkg /tmp/s tool 1"))

    def test_usage_and_unknown_flags(self):
        self.assertIn("usage: pacman", self.r("pacman"))
        self.assertIn("usage: pacman", self.r("pacman -X"))
        self.assertIn("no targets", self.r("pacman -U"))
        self.assertIn("No such file", self.r("pacman -U /nope.ar84"))
        self.assertIn("was not found", self.r("pacman -Qi nope"))
        self.assertIn("No package owns", self.r("pacman -Qo /etc/hostname"))


class RepoTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.v = self.sh.vfs

    def r(self, line):
        return run(self.sh, self.t, line)

    def make(self, name, ver, deps="", desc="d"):
        self.v.mkdir("/tmp/%s%s" % (name, ver)) if not self.v.exists("/tmp/%s%s" % (name, ver)) else None
        base = "/tmp/%s%s" % (name, ver)
        for d in (base + "/usr", base + "/usr/bin"):
            if not self.v.exists(d):
                self.v.mkdir(d)
        self.v.write(base + "/usr/bin/" + name, "echo %s %s\n" % (name, ver))
        self.assertIn("built", self.r("makepkg %s %s %s %s %s" % (deps, base, name, ver, desc)))

    def test_lock_blocks_and_is_released(self):
        self.make("aa", "1")
        self.assertIn("installed aa 1", self.r("pacman -S aa"))
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))
        self.assertIn("removed aa", self.r("pacman -R aa"))
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))
        self.v.write("/var/lib/pacman/pacman.lock", "x")
        out = self.r("pacman -S aa")
        self.assertIn("unable to lock database", out)
        self.assertIn("rm /var/lib/pacman/pacman.lock", out)
        self.assertTrue(self.v.exists("/var/lib/pacman/pacman.lock"))     # not ours: left alone
        self.assertFalse(self.v.exists("/usr/bin/aa"))
        self.assertEqual(self.r("pacman -Qm"), "")                         # queries ignore the lock
        self.r("rm /var/lib/pacman/pacman.lock")
        self.assertIn("installed aa", self.r("pacman -S aa"))

    def test_fsck_clears_stale_lock(self):
        self.r("pacman -Qm")
        self.v.mkdir("/var/lib/pacman") if not self.v.isdir("/var/lib/pacman") else None
        self.v.write("/var/lib/pacman/pacman.lock", "pacman\n")
        self.assertIn("stale pacman lock\n", self.r("fsck"))
        self.assertIn("stale pacman lock removed", self.r("fsck -r"))
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))
        self.assertIn("no problems found", self.r("fsck"))

    def test_lock_released_after_failure(self):
        self.assertIn("target not found", self.r("pacman -S nothere"))
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))
        self.assertIn("not found", self.r("pacman -R nothere"))
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))

    def test_index_search_info_and_staleness(self):
        self.make("aa", "1", desc="the first tool")
        self.make("bb", "2", "-d aa", "second")
        self.assertFalse(self.v.exists("/var/lib/pacman/sync/repo.db"))   # makepkg drops it
        self.assertEqual(self.r("pacman -Sy"), "synchronized 2 packages\n")
        self.assertTrue(self.v.isfile("/var/lib/pacman/sync/repo.db"))
        self.assertEqual(self.r("pacman -Sl"), "aa 1\nbb 2\n")
        self.assertEqual(self.r("pacman -Ss first"), "aa 1\n    the first tool\n")
        self.assertIn("Depends On  : aa", self.r("pacman -Si bb"))
        self.assertIn("not found", self.r("pacman -Si zz"))
        # a file added behind the index's back is noticed
        self.v.write("/var/cache/pacman/pkg/junk.ar84", "not a package")
        self.assertEqual(self.r("pacman -Sl"), "aa 1\nbb 2\n")
        self.assertIn("(1 skipped)", self.r("pacman -Sy"))
        self.assertIn("installed aa 1", self.r("pacman -S bb").replace("installed bb 2", ""))
        self.assertEqual(self.r("pacman -Qm"), "aa 1\nbb 2\n")
        self.v.remove("/var/lib/pacman/sync/repo.db")                     # missing index: rebuilt
        self.assertEqual(self.r("pacman -Sl"), "aa 1\nbb 2\n")

    def test_upgrade(self):
        self.make("aa", "1")
        self.make("cc", "1")
        self.r("pacman -S aa cc")
        self.assertEqual(self.r("pacman -Qu"), "")
        self.make("aa", "1.1")
        self.make("cc", "0.9")
        self.assertEqual(self.r("pacman -Qu"), "aa 1 -> 1.1\n")
        out = self.r("pacman -Syu")
        self.assertIn("upgraded aa 1 -> 1.1", out)
        self.assertEqual(self.r("pacman -Qu"), "")
        self.assertEqual(self.r("aa"), "aa 1.1\n")
        self.assertEqual(self.r("pacman -Su"), "nothing to do\n")
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))


class DependencyTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.v = self.sh.vfs

    def r(self, line):
        return run(self.sh, self.t, line)

    def make(self, name, ver, deps=(), desc="d"):
        base = "/tmp/%s%s" % (name, ver)
        for d in (base, base + "/usr", base + "/usr/bin"):
            if not self.v.exists(d):
                self.v.mkdir(d)
        self.v.write(base + "/usr/bin/" + name, "echo %s %s\n" % (name, ver))
        flags = " ".join("-d '" + d + "'" for d in deps)
        self.assertIn("built", self.r("makepkg %s %s %s %s %s" % (flags, base, name, ver, desc)))

    def chain(self):
        # app -> lib -> core ; tool is standalone
        self.make("core", "1")
        self.make("lib", "1", ["core"])
        self.make("app", "1", ["lib"])
        self.make("tool", "1")

    def test_dependencies_are_marked_and_listed(self):
        self.chain()
        out = self.r("pacman -S app")
        self.assertEqual(out.count("installed"), 3)
        self.assertEqual(self.r("pacman -Qe"), "app 1\n")
        self.assertEqual(self.r("pacman -Qd"), "core 1\nlib 1\n")
        self.assertEqual(self.r("pacman -Qt"), "app 1\n")
        self.assertEqual(self.r("pacman -Qdt"), "")
        info = self.r("pacman -Qi lib")
        self.assertIn("Reason      : Installed as a dependency", info)
        self.assertIn("Required By : app", info)
        self.assertIn("Reason      : Explicitly installed", self.r("pacman -Qi app"))

    def test_remove_refuses_needed_and_removes_set(self):
        self.chain()
        self.r("pacman -S app")
        self.assertIn("lib is required by app", self.r("pacman -R lib"))
        self.assertIn("core is required by lib", self.r("pacman -R core"))
        self.assertEqual(self.r("pacman -Qm"), "app 1\ncore 1\nlib 1\n")
        self.assertEqual(self.r("pacman -R app lib"), "removed app 1\nremoved lib 1\n")     # dependents first
        self.assertEqual(self.r("pacman -Qdt"), "core 1\n")                                 # now an orphan
        self.assertEqual(self.r("pacman -R core"), "removed core 1\n")

    def test_rns_removes_unneeded_dependencies_only(self):
        self.chain()
        self.make("shared", "1")
        self.make("app2", "1", ["lib", "shared"])
        self.r("pacman -S app app2 tool")
        out = self.r("pacman -Rns app")
        self.assertEqual(out, "removed app 1\n")                  # lib is still needed by app2
        out = self.r("pacman -Rns app2")
        self.assertEqual(out, "removed app2 1\nremoved lib 1\nremoved core 1\nremoved shared 1\n")
        self.assertEqual(self.r("pacman -Qm"), "tool 1\n")
        self.assertFalse(self.v.exists("/usr/bin/core"))

    def test_rns_keeps_explicit_dependencies(self):
        self.chain()
        self.r("pacman -S lib")
        self.r("pacman -S app")                                  # lib is explicit (named first)
        self.assertEqual(self.r("pacman -Rns app"), "removed app 1\n")
        self.assertEqual(self.r("pacman -Qe"), "lib 1\n")
        self.assertEqual(self.r("pacman -Qd"), "core 1\n")

    def test_naming_a_dependency_makes_it_explicit(self):
        self.chain()
        self.r("pacman -S app")
        self.assertEqual(self.r("pacman -S lib"), "lib is up to date\nnothing to do\n")
        self.assertEqual(self.r("pacman -Qe"), "app 1\nlib 1\n")
        self.assertEqual(self.r("pacman -Rns app"), "removed app 1\n")
        self.assertEqual(self.r("pacman -Qm"), "core 1\nlib 1\n")

    def test_rn_flag_alone_is_accepted(self):
        self.chain()
        self.r("pacman -S lib")
        self.assertEqual(self.r("pacman -Rn lib"), "removed lib 1\n")
        self.assertEqual(self.r("pacman -Qm"), "core 1\n")        # -Rn does not take dependencies along

    def test_missing_dependencies_are_all_reported(self):
        self.chain()
        self.make("multi", "1", ["core", "lib", "tool"])
        self.make("multi", "2", ["core", "lib", "tool"])
        out = self.r("pacman -U /var/cache/pacman/pkg/multi-1.ar84")
        self.assertIn("missing dependency: core, lib, tool", out)
        self.assertEqual(self.r("pacman -Qm"), "")
        self.assertEqual(self.r("pacman -S multi").count("installed"), 4)

    def test_version_constraints(self):
        self.make("lib", "1.0")
        self.make("lib", "2.0")
        self.make("app", "1", ["lib>=2.0"])
        self.make("old", "1", ["lib<2.0"])
        self.make("eq", "1", ["lib=2.0"])
        self.assertEqual(self.r("pacman -S 'lib>=1.5'").count("installed lib 2.0"), 1)   # newest satisfies
        self.assertIn("installed app 1", self.r("pacman -S app"))
        self.assertIn("missing dependency: lib<2.0 (installed 2.0)", self.r("pacman -U /var/cache/pacman/pkg/old-1.ar84"))
        self.assertIn("installed eq 1", self.r("pacman -S eq"))
        self.assertIn("cannot satisfy lib>3", self.r("pacman -S 'lib>3'"))
        self.assertIn("lib is required by app eq", self.r("pacman -R lib"))

    def test_constraint_triggers_upgrade_of_installed_dependency(self):
        self.make("lib", "1.0")
        self.r("pacman -S lib")
        self.make("lib", "2.0")
        self.make("app", "1", ["lib>=2.0"])
        out = self.r("pacman -S app")
        self.assertIn("upgraded lib 1.0 -> 2.0", out)
        self.assertIn("installed app 1", out)
        self.assertEqual(self.r("pacman -Qe"), "app 1\nlib 2.0\n")     # lib stayed explicit

    def test_bad_dependency_syntax_is_rejected(self):
        self.make("ok", "1")
        base = "/tmp/ok1"
        for dep in ("a>=", "a>=1-2", ">=1", "A", "a==1"):
            self.assertIn("bad dependency", self.r("makepkg -d '%s' %s x 1" % (dep, base)), dep)

    def test_cycle_is_reported(self):
        self.make("aa", "1", ["bb"])
        self.make("bb", "1", ["aa"])
        self.assertIn("dependency loop", self.r("pacman -S aa"))
        self.assertEqual(self.r("pacman -Qm"), "")
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))


    # -Su / -U look at everything installed before they change anything

    def test_upgrade_that_would_break_an_installed_package_is_refused(self):
        self.make("lib", "1.0")
        self.make("old", "1", ["lib<2.0"])
        self.make("tool", "1")
        self.r("pacman -S old tool")
        self.make("lib", "2.0")
        self.make("tool", "2")
        for cmd in ("pacman -Su", "pacman -Syu", "pacman -U /var/cache/pacman/pkg/lib-2.0.ar84"):
            out = self.r(cmd)
            self.assertIn("installing lib 2.0 breaks dependency 'lib<2.0' required by old", out, cmd)
            self.assertEqual(self.r("pacman -Qm"), "lib 1.0\nold 1\ntool 1\n", cmd)
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))

    def test_moving_both_at_once_is_fine(self):
        self.make("lib", "1.0")
        self.make("old", "1", ["lib<2.0"])
        self.r("pacman -S old")
        self.make("lib", "2.0")
        self.make("old", "2", ["lib>=2.0"])
        self.assertNotIn("E:", self.r("pacman -Su"))
        self.assertEqual(self.r("pacman -Qm"), "lib 2.0\nold 2\n")

    def test_upgrade_installs_dependencies_first_and_new_ones_too(self):
        self.make("lib", "1")
        self.make("app", "1", ["lib"])
        self.r("pacman -S app")
        self.make("lib", "2")
        self.make("extra", "1")
        self.make("app", "2", ["lib>=2", "extra"])      # app sorts before lib
        self.assertNotIn("E:", self.r("pacman -Su"))
        self.assertEqual(self.r("pacman -Qm"), "app 2\nextra 1\nlib 2\n")
        self.assertEqual(self.r("pacman -Qd"), "extra 1\nlib 2\n")
        self.assertEqual(self.r("app"), "app 2\n")


class ConfigFileTests(unittest.TestCase):
    """edited files under /etc and /home survive upgrades and removal, as with Arch's pacman"""
    def setUp(self):
        self.sh, self.t = mk()
        self.v = self.sh.vfs

    def r(self, line):
        return run(self.sh, self.t, line)

    def put(self, ver, conf, name="x"):
        ents = [("F", "/usr/bin/x", "echo " + ver + "\n")]
        if conf is not None:
            ents = [("D", "/etc/x"), ("F", "/etc/x/conf", conf)] + ents
        self.v.write("/home/evo/x.ar84", pkg_text(name, ver, ents))
        return self.r("pacman -U /home/evo/x.ar84")

    def read(self, p):
        return self.r("cat " + p)

    def test_unedited_is_replaced(self):
        self.put("1", "a=1\n")
        self.assertNotIn("pacnew", self.put("2", "a=2\n"))
        self.assertEqual(self.read("/etc/x/conf"), "a=2\n")
        self.assertEqual(self.v.listdir("/etc/x"), ["conf"])

    def test_edited_is_kept_and_the_new_one_lands_beside_it(self):
        for size in (1, 900):           # small files go through the tree, big ones stream into lists
            self.setUp()
            self.put("1", "a=1\n" * size)
            self.v.write("/etc/x/conf", "mine\n")
            out = self.put("2", "a=2\n" * size)
            self.assertIn("/etc/x/conf installed as /etc/x/conf.pacnew", out)
            self.assertEqual(self.read("/etc/x/conf"), "mine\n")
            self.assertEqual(self.read("/etc/x/conf.pacnew"), "a=2\n" * size)
            self.assertEqual(self.r("x"), "2\n")
            # the next version that does not change the default leaves both alone
            self.assertNotIn("pacnew", self.put("3", "a=2\n" * size))
            self.assertEqual(self.read("/etc/x/conf"), "mine\n")

    def test_edited_but_default_unchanged_or_already_the_same(self):
        self.put("1", "a=1\n")
        self.v.write("/etc/x/conf", "a=2\n")
        self.assertNotIn("pacnew", self.put("1.1", "a=1\n"))
        self.assertEqual(self.read("/etc/x/conf"), "a=2\n")
        self.assertNotIn("pacnew", self.put("2", "a=2\n"))
        self.assertEqual(self.read("/etc/x/conf"), "a=2\n")
        self.assertEqual(self.v.listdir("/etc/x"), ["conf"])

    def test_program_files_are_always_replaced(self):
        self.put("1", "a\n")
        self.v.write("/usr/bin/x", "echo broken\n")
        self.put("2", "a\n")
        self.assertEqual(self.r("x"), "2\n")

    def test_remove_saves_an_edited_one(self):
        self.put("1", "a=1\n")
        self.v.write("/etc/x/conf", "mine\n")
        out = self.r("pacman -R x")
        self.assertIn("/etc/x/conf saved as /etc/x/conf.pacsave", out)
        self.assertEqual(self.read("/etc/x/conf.pacsave"), "mine\n")
        self.assertFalse(self.v.exists("/etc/x/conf"))
        self.assertFalse(self.v.exists("/usr/bin/x"))

    def test_remove_unedited_or_with_n_saves_nothing(self):
        for cmd, edit in (("-R", False), ("-Rn", True), ("-Rns", True)):
            self.put("1", "a=1\n")
            if edit:
                self.v.write("/etc/x/conf", "mine\n")
            self.assertNotIn("pacsave", self.r("pacman " + cmd + " x"))
            self.assertFalse(self.v.exists("/etc/x"), cmd)

    def test_file_dropped_by_the_new_version_is_saved_when_edited(self):
        self.put("1", "a=1\n")
        self.v.write("/etc/x/conf", "mine\n")
        self.assertIn("saved as /etc/x/conf.pacsave", self.put("2", None))
        self.assertEqual(self.read("/etc/x/conf.pacsave"), "mine\n")

    def test_kept_files_survive_sync_and_reload(self):
        st = self.sh.k.storage
        self.put("1", "a=1\n")
        self.v.write("/etc/x/conf", "mine\n")
        self.put("2", "a=2\n")
        self.r("sync")
        sh, t = mk(st)
        self.assertEqual(run(sh, t, "cat /etc/x/conf /etc/x/conf.pacnew"), "mine\na=2\n")


class CleanTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.v = self.sh.vfs

    def r(self, line):
        return run(self.sh, self.t, line)

    def make(self, name, ver):
        base = "/tmp/%s%s" % (name, ver)
        for d in (base, base + "/usr", base + "/usr/bin"):
            if not self.v.exists(d):
                self.v.mkdir(d)
        self.v.write(base + "/usr/bin/" + name, "echo %s %s\n" % (name, ver))
        self.assertIn("built", self.r("makepkg %s %s %s d" % (base, name, ver)))

    def cache(self):
        return self.v.listdir("/var/cache/pacman/pkg")

    def test_sc_keeps_only_installed_versions(self):
        self.make("aa", "1")
        self.make("aa", "2")
        self.make("bb", "1")
        self.r("pacman -S aa")                                   # installs aa 2
        self.v.write("/var/cache/pacman/pkg/notes.txt", "keep me")
        out = self.r("pacman -Sc")
        self.assertIn("removed aa-1.ar84", out)
        self.assertIn("removed bb-1.ar84", out)
        self.assertNotIn("aa-2", out)
        self.assertIn("cache cleaned: 2 packages", out)
        self.assertEqual(sorted(self.cache()), ["aa-2.ar84", "notes.txt"])
        self.assertEqual(self.r("pacman -Sl"), "aa 2\n")
        self.assertFalse(self.v.exists("/var/lib/pacman/pacman.lock"))

    def test_scc_removes_everything_and_installed_stay_installed(self):
        self.make("aa", "1")
        self.r("pacman -S aa")
        self.assertIn("cache cleaned: 1 packages", self.r("pacman -Scc"))
        self.assertEqual(self.cache(), [])
        self.assertEqual(self.r("pacman -Qm"), "aa 1\n")
        self.assertEqual(self.r("aa"), "aa 1\n")
        self.assertEqual(self.r("pacman -Sc"), "cache cleaned: 0 packages, 0 chars\n")

    def test_sc_without_a_cache_and_lock(self):
        self.assertEqual(self.r("pacman -Sc"), "cache cleaned: 0 packages, 0 chars\n")
        self.v.write("/var/lib/pacman/pacman.lock", "x") if self.v.isdir("/var/lib/pacman") else None
        if self.v.isfile("/var/lib/pacman/pacman.lock"):
            self.assertIn("unable to lock", self.r("pacman -Sc"))


class TabAndHelpTests(unittest.TestCase):
    def test_commands_are_lazy_and_listed(self):
        from A84CD import LAZY, all_commands
        self.assertEqual(LAZY["pacman"], "A84PX")
        self.assertEqual(LAZY["makepkg"], "A84PK")
        self.assertIn("pacman", all_commands())


class LoaderTests(unittest.TestCase):
    def load(self, *results):
        import A84PX
        from unittest import mock
        results = list(results)
        calls = []
        real = __import__

        def imp(name, *a):
            if name != "A84ZZ":
                return real(name, *a)
            calls.append(name)
            r = results.pop(0)
            if isinstance(r, BaseException):
                raise r
            return r
        # what mod() forgets after a failure stays loaded for the other tests
        with mock.patch.dict(sys.modules), mock.patch.object(A84PX, "__import__", imp, create=True):
            try:
                return A84PX.mod("A84ZZ"), len(calls)
            except (MemoryError, ImportError) as e:
                return type(e), len(calls)

    def test_a_part_that_did_not_fit_is_loaded_once_more(self):
        self.assertEqual(self.load(MemoryError(), "module"), ("module", 2))
        self.assertEqual(self.load(MemoryError(), MemoryError(), "never"), (MemoryError, 2))

    def test_a_missing_part_is_not_looked_for_twice(self):
        self.assertEqual(self.load(ImportError("no"), "never"), (ImportError, 1))


class AgainTests(unittest.TestCase):
    def test_only_an_installation_goes_on_and_not_for_ever(self):
        import types
        import A84PX

        def sh(**kw):
            return types.SimpleNamespace(**dict({"then": "", "_depth": 0, "_starting": False, "tight": 0}, **kw))
        A84PX.SURE[0] = True
        s = sh(err=lambda x: None)
        got = []
        for i in range(5):
            s.then = ""
            A84PX.again(s, ["-S"] + (["b"] if i > 2 else ["a", "b"]))
            got.append(s.then)
        self.assertEqual(got, ["pacman -S --noconfirm a b"] * 2 + ["pacman -S --noconfirm b"] * 2 + ["pacman -S --noconfirm b"])
        for args in (["-Sl"], ["-Ss", "x"], ["-Si", "x"], ["-Sc"], ["-R", "a"], ["-Q"]):
            s = sh()
            A84PX.again(s, args)
            self.assertEqual(s.then, "", args)
        s = sh(_depth=1)
        A84PX.again(s, ["-S", "a"])
        self.assertEqual(s.then, "")


if __name__ == "__main__":
    unittest.main()
