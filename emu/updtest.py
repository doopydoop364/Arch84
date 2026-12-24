#!/usr/bin/env python3
"""A system update stopped after every single program sent: each of the two launchers must be a whole
system or say what to do, never start a mix; then the update is continued. Also `pacman -Syu` itself: it asks the bridge,
saves and closes. Run: python3 emu/updtest.py"""
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
os.chdir(ROOT)
import a84release
import a84update as U
import bundle
import deploy
sys.path.insert(0, HERE)
import emu
import nettest

OLD, NEW = "1700000001.aaaaaaa", "1700000002.bbbbbbb"


def newer(name):
    # the new version: a change in a merged part that is always loaded, in one loaded on demand, and a new kernel line
    s = bundle.read_root(name)
    for module, a, b in (("A84CD", "cd: OLDPWD not set", "cd: OLDPWD is not set"),
                         ("A84C7", '"v": BUILD or "development"', '"v": "new " + BUILD'), ("A84RM", "", "")):
        if name == module:
            if a not in s:
                raise ValueError(name + " has no " + a + " any more: this test needs a change it can see")
            return s.replace(a, b) if a else s + "\nNEW = 1\n"
    return s


class Disk:
    """the calculator's programs as files"""
    def __init__(self, path, stop=None):
        self.path = path
        self.stop = stop
        self.sent = []

    def read(self, name):
        try:
            with open(os.path.join(self.path, name + ".py"), "rb") as f:
                return f.read()
        except OSError:
            return None

    def put(self, name, text, archive=True):
        if self.stop is not None and len(self.sent) >= self.stop:
            raise U.UpdateError("cable")
        self.sent.append(name)
        with open(os.path.join(self.path, name + ".py"), "w") as f:
            f.write(text)

    def leave(self):
        pass

    def save_files(self):
        pass

    def start(self):
        return True


def emulator(path):
    # only the programs in `path` exist (not the ones of this tree)
    e = emu.Emu(bundled=False)
    e.root = path
    return e


def one(args):
    stop, rels = args
    old, new = rels
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as sd:
        os.symlink(HERE, os.path.join(d, "emu"))
        disk = Disk(d)
        for n, t in old.programs + [("ARC84BAK", old.programs[-1][1])]:
            disk.put(n, t)
        disk.sent = []
        disk.stop = stop
        store = U.Store(sd, KEYS + "/key.pub")
        for r in rels:
            store.add(*DATA[r.build])
        store.note(booted=OLD)
        e = emulator(d)
        r0 = e.run(["echo precious > f", "clear", "uname -v"], fresh=True)
        assert OLD in r0["stdout"], r0["stdout"] + r0["stderr"]
        try:
            U.install(new, disk, store)
            done = True
        except U.UpdateError:
            done = False
        good = True
        for name in ("ARCH84", "ARC84BAK"):
            text = disk.read(name).decode()
            whole = [r.build for r in rels if text == r.programs[-1][1] and all(disk.read(n) == t.encode() for n, t in r.programs[:-1])]
            good = good and (text == U.STUB or len(whole) == 1)
        t = ""
        if disk.read("ARCH84").decode() == U.STUB:
            t = subprocess.run([e.mp, "ARCH84.py"], cwd=d, capture_output=True, text=True, timeout=20, stdin=subprocess.DEVNULL).stdout
            good = good and "Update not finished" in t and "--finish" in t and stop and not done
        else:
            r1 = e.run(["echo more > g", "clear", "uname -v; cat f; seq 3 | grep '[2]'"])
            t = r1["stdout"] + r1["stderr"]
            good = good and "precious\n2\n" in t and "Synced" in t and not r1["error"] and ("new " + NEW if done else OLD) in t
        disk.stop = None
        U.install(new, disk, store)
        r2 = e.run(["clear", "cat f; uname -v"])
        good = good and "precious\nnew " + NEW in r2["stdout"]
        return stop, done, list(disk.sent), good, t + r2["stdout"] + r2["stderr"]


def request(heap):
    # pacman -Syu on the emulated calculator with the old build, at its real memory size
    net = nettest.Net()
    data, sig = DATA[NEW]
    rel = U.Release(data)
    net.server.files["/pkgs/index2"] += (a84release.row(rel, 200000) + "\n").encode()
    net.server.files["/sys/" + U.zip_name(NEW)] = data
    net.server.files["/sys/" + U.zip_name(NEW) + ".sig"] = sig
    with tempfile.TemporaryDirectory() as sd:
        class Later(U.Updater):
            asked = None

            def go(self):
                Later.asked, self.rel = self.rel.build, None
        net.bridge.updater = Later(net.bridge.http_get, None, U.Store(sd, KEYS + "/key.pub"), net.server.base + "/sys/")
        e = emu.Emu(heap=heap, cpu_s=60)
        with open(os.path.join(e.sysdir, "ARCH84.py")) as f:
            s = f.read()
        with open(os.path.join(e.sysdir, "ARCH84.py"), "w") as f:
            f.write(s.replace(bundle.build_id(), OLD))
        e.run([s.replace("%s", net.server.base) for s in nettest.SETUP] + ["echo channel = testing > /etc/pacman.conf"], fresh=True)
        r = e.run(nettest.BEFORE + ["echo kept > k", "pacman -Syu", "y"], net=net.dir, exit_at_end=False)
        net.close()
        t = r["stdout"]
        r2 = e.run(["pacman -Q nothing; cat k"])
        checks = (Later.asked == NEW, "Leave the cable" in t, "Reached target Shutdown" in t, "FAILED" not in t,
                  "kept\n" in r2["stdout"], "pacman is" not in r2["stdout"])
        good = False not in checks
        return heap, good, str(checks) + t + r["stderr"] + r2["stdout"]


if __name__ == "__main__":
    tmp = tempfile.TemporaryDirectory()
    KEYS = tmp.name
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", KEYS + "/key"], check=True)
    DATA = {}
    RELS = []
    for b, progs in ((OLD, bundle.build(stamp=OLD)), (NEW, bundle.build(read=newer, stamp=NEW))):
        z = a84release.make(b, "testing", progs)
        DATA[b] = (z, a84release.sign(z, KEYS + "/key"))
        RELS.append(U.Release(z))
    now = dict(RELS[0].programs)
    n = sum(1 for p, t in RELS[1].programs[:-1] if now.get(p) != t) + 4      # (both launchers, twice)
    bad = 0
    with ThreadPoolExecutor(5) as p:
        for stop, done, sent, good, text in p.map(one, [(k, RELS) for k in range(n + 1)]):
            print("stopped after %d of %d: %s, then finished: %s" % (stop, n, "new version" if done else
                  "nothing starts" if stop else "old version", "ok" if good and done == (stop == n) else "FAIL " + text[-900:]))
            bad += not good or done != (stop == n)
        for heap, good, text in p.map(request, (156880, 158500, 161000)):
            print("pacman -Syu asks, saves and closes at %d: %s" % (heap, "ok" if good else "FAIL " + text))
            bad += not good
    print("ALL OK" if not bad else "%d FAILED" % bad)
    sys.exit(1 if bad else 0)
