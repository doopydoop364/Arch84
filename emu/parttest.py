#!/usr/bin/env python3
"""Arch84 without some of its parts (pacman -R gawk ...), as a release sends it: only those programs exist. It must start, say at
once what is missing, save, and start again with the files. Run: python3 emu/parttest.py"""
import contextlib
import os
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "tools")]
os.chdir(ROOT)
import a84release
import a84update as U
import emu
import updtest

BUILD = "1700000001.aaaaaaa"


def flat(r):
    return r["stdout"].replace("\n", "").replace(" ", "")


def check(rel, left, heap, backup=False):
    part = rel.without(left)
    bad = []
    with tempfile.TemporaryDirectory() as d:
        os.symlink(HERE, os.path.join(d, "emu"))
        progs = part.bak[:-1] + [("ARCH84", part.bak[-1][1])] if backup else part.programs
        for n, t in progs:
            with open(os.path.join(d, n + ".py"), "w") as f:
                f.write(t)
        e = updtest.emulator(d)
        kw = {"heap": heap} if heap else {}

        def expect(what, lines, *texts, **k):
            r = e.run(lines, **dict(kw, **k))
            for t in texts:
                if t.replace(" ", "") not in flat(r):
                    bad.append(what + ": no " + repr(t) + " in\n" + r["stdout"][-500:] + r["stderr"][-300:])
        expect("start", ["echo precious > keep", "clear", "cat keep"], "precious", fresh=True)
        expect("files", ["clear", "cat keep", "ls | sort"], "precious")
        for p, cmd, text in (("gawk", "awk 1", "awk is not installed: pacman -S gawk"), ("man-db", "help ls", "man is not installed: pacman -S man-db"),
                             ("selftest", "selftest", "selftest is not installed: pacman -S selftest"), ("desktop", "startx", "startx is not installed"),
                             ("curl", "wget x", "wget is not installed: pacman -S curl")):
            if p in left:
                expect(p, ["clear", cmd], text)
        if not backup:
            expect("pacman", ["clear", "pacman -Q | wc -l"], str(len(rel.parts) + 1 - len(left)))
            expect("required", ["clear", "pacman -R --noconfirm arch84"], "arch84 is the system itself")
        expect("again", ["clear", "cat keep"], "precious")
    return "%-9s %-8s %-6s %s" % (heap or "full", "%d left" % len(left), "backup" if backup else "", "FAIL " + "\n".join(bad) if bad else "ok")


# archinstall: the host name, then Packages: Standard, then Install, y
MENUS = [emu.ENTER] + [emu.BS] * 6 + emu.keys_for_lines(["my-evo"]) + [emu.DOWN, emu.ENTER, emu.DOWN, emu.ENTER, emu.DOWN, emu.DOWN, emu.ENTER] \
    + emu.keys_for_lines(["y"])


def journey(heap):
    # only the core, and the bridge: it updates itself, then a part is added, used, and taken away again
    import subprocess
    import bundle
    import nettest
    new = "1700000002.bbbbbbb"
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as sd:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", sd + "/key"], check=True)
        store = U.Store(sd + "/s", sd + "/key.pub")
        os.symlink(HERE, os.path.join(d, "emu"))
        disk = updtest.Disk(d)
        disk.lock = contextlib.nullcontext
        net = nettest.Net()
        z = {}
        for b, read in ((BUILD, bundle.read_root), (new, updtest.newer)):
            progs = bundle.build(read=read, stamp=b)
            z[b] = a84release.make(b, "testing", progs, parts=a84release.parts_of(progs))
        old = store.add(z[BUILD], a84release.sign(z[BUILD], sd + "/key"))
        core = old.without(list(old.parts))
        for n, t in core.programs + core.bak:
            disk.put(n, t)
        store.note(booted=BUILD)
        net.server.files["/pkgs/index2"] += (a84release.row(U.Release(z[new]), 200000) + "\n").encode()
        net.server.files["/sys/" + U.zip_name(new)] = z[new]
        net.server.files["/sys/" + U.zip_name(new) + ".sig"] = a84release.sign(z[new], sd + "/key")
        asked = []

        class Later(U.Updater):
            def go(self):               # (the real one waits until Arch84 has closed: here run() has returned)
                asked.append(self.rel)
                self.rel = None
        net.bridge.updater = Later(net.bridge.http_get, None, store, net.server.base + "/sys/")
        e = updtest.emulator(d)
        e.run([s.replace("%s", net.server.base) for s in nettest.SETUP] + ["echo channel = testing > /etc/pacman.conf", "echo precious > keep"],
              fresh=True, heap=heap)
        log = []
        good = True
        for line, left, then, want in (("pacman -Syu", 14, "uname -v", "new " + new), ("pacman -S gawk", 13, "echo 2 3 | awk '{print $1*$2}'", "6\n"),
                                       ("pacman -R gawk", 14, "awk 1", "pacman -S gawk"),
                                       (MENUS, 7, "hostname; echo a b | sed 's/a/c/'", "my-evo\nc b\n"),
                                       ("pacstrap /mnt base bc", 13, "echo 2^70 | bc; sed 1", "1180591620717411303424\n")):
            keys = None if isinstance(line, str) else emu.keys_for_lines(["clear", "archinstall"]) + line
            r = e.run(["clear", line, "y"] if keys is None else [], keys=keys, net=net.dir, exit_at_end=False, heap=heap)
            log.append(r["stdout"] + r["stderr"][-300:])
            for i in range(100):        # (the bridge first waits whether its answer arrived)
                if asked:
                    break
                time.sleep(0.05)
            ok = len(asked) == 1 and len(asked[0].left) == left
            if ok:
                ok = U.run(asked.pop(), disk, store)
            r = e.run(["clear", then, "cat keep"], heap=heap)
            log.append(r["stdout"] + r["stderr"][-300:])
            good = good and ok and want.replace(" ", "") in r["stdout"].replace(" ", "").replace("\n", "" if want[-1] != "\n" else "\n") and "precious" in r["stdout"]
            if not good:
                break
        net.close()
    return "%-9d core only: update itself, add and remove a part  %s" % (heap, "ok" if good else "FAIL at %s: %r\n" % (line, [x.left for x in asked]) + "\n".join(log[-2:]))


def starter(heap):
    # an empty calculator: the starter, a file, archinstall (Standard) with the cable pulled now and then
    import subprocess
    import bundle
    import nettest
    log = []
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as sd:
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", sd + "/key"], check=True)
        store = U.Store(sd + "/s", sd + "/key.pub")
        os.symlink(HERE, os.path.join(d, "emu"))
        disk = updtest.Disk(d)
        disk.lock = contextlib.nullcontext
        progs = bundle.build(stamp=BUILD)
        z = a84release.make(BUILD, "testing", progs, parts=a84release.parts_of(progs))
        rel = store.add(z, a84release.sign(z, sd + "/key"))
        U.begin(rel, disk, store)
        first = len(disk.sent)
        net = nettest.Net()
        asked = []

        class Later(U.Updater):
            def go(self):
                asked.append(self.rel)
                self.rel = None
        net.bridge.updater = Later(net.bridge.http_get, None, store, net.server.base + "/sys/")
        e = updtest.emulator(d)
        good = []

        def step(what, r, *texts):
            log.append(what + "\n" + r["stdout"] + r["stderr"][-300:])
            good.append(all(t.replace(" ", "") in flat(r) for t in texts) and not r["error"])
        step("start", e.run([], fresh=True, exit_at_end=False, heap=heap), "type archinstall", "root@archiso ~ #")
        step("files", e.run(["echo precious > keep", "sync", "clear", "sort keep"], heap=heap), "sort is not installed: archinstall")
        step("again", e.run(["clear", "cat keep"], heap=heap), "precious", "root@archiso")
        keys = emu.keys_for_lines(["clear", "archinstall"]) \
            + [emu.DOWN, emu.DOWN, emu.ENTER] + [emu.UP] * 4 + [emu.ENTER] + [emu.DOWN] * 3 + [emu.ENTER] \
            + [emu.DOWN, emu.ENTER] + emu.keys_for_lines(["y"])
        step("archinstall", e.run([], keys=keys, net=net.dir, exit_at_end=False, heap=heap), "Leave the cable in")
        for i in range(100):
            if asked:
                break
            time.sleep(0.05)
        net.close()
        if asked:
            for n in (0, 1, 30, 60, 40):            # the cable: what is there must start, and the same again goes on
                disk.stop = len(disk.sent) + n
                try:
                    U.install(asked[0], disk, store)
                except U.UpdateError:
                    pass
                step("cable %d" % n, e.run(["clear", "cat keep"], heap=heap), "precious", "root@archiso")
            disk.stop = None
            good.append(U.run(asked[0], disk, store))
            log.append("the update: " + str(good[-1]))
            step("installed", e.run(["clear", "cat keep; echo ab | sed s/a/x/; awk 1"], heap=heap), "precious", "xb", "pacman -S gawk", "evo@arch84")
            names = {f[:-3] for f in os.listdir(d) if f.endswith(".py")}
            want = {n for n, t in asked[0].programs + asked[0].bak}
            log.append("programs: missing %s, too many %s, left out %s" % (sorted(want - names), sorted(names - want), U.installed_left(disk)))
            good.append(want == names and "archiso" not in U.installed_left(disk))
    return "%-9d starter (%d programs), archinstall, pulled cable  %s" % (heap, first, "ok" if all(good) else
                                                                         "FAIL %r\n" % good + "\n".join(log[good.index(False):][:1] + log[-1:]))


def main():
    rel = U.Release(a84release.make(BUILD, "testing"))
    every = sorted(rel.parts)
    some = ["desktop", "gawk", "makepkg", "selftest", "vm"]
    jobs = [(rel, every, 0), (rel, every, 139000), (rel, some, 139000), (rel, [], 139000), (rel, every, 0, True)]
    with ThreadPoolExecutor(4) as pool:
        far = [pool.submit(journey, h) for h in (139000, 141000)]
        far += [pool.submit(starter, h) for h in (139000, 141000, 158500)]
        out = list(pool.map(lambda j: check(*j), jobs)) + [f.result() for f in far]
    print("\n".join(out))
    bad = sum("FAIL" in x for x in out)
    print("ALL OK" if not bad else "%d FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
