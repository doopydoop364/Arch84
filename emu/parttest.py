#!/usr/bin/env python3
"""Arch84 without some of its parts (pacman -R gawk ...), as a release sends it: only those programs exist. It must start, say at
once what is missing, save, and start again with the files. Run: python3 emu/parttest.py"""
import os
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "tools")]
os.chdir(ROOT)
import a84release
import a84update as U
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


def main():
    rel = U.Release(a84release.make(BUILD, "testing"))
    every = sorted(rel.parts)
    some = ["desktop", "gawk", "makepkg", "selftest", "vm"]
    jobs = [(rel, every, 0), (rel, every, 139000), (rel, some, 139000), (rel, [], 139000), (rel, every, 0, True)]
    with ThreadPoolExecutor(4) as pool:
        out = list(pool.map(lambda j: check(*j), jobs))
    print("\n".join(out))
    bad = sum("FAIL" in x for x in out)
    print("ALL OK" if not bad else "%d FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
