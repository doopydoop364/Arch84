"""Packages that came with Arch84 as programs (A84K0..): installed from those, with no package file on the mirror.
   python3 emu/slottest.py [HEAP ...]
The calculator has about 139,000 with packages in use. At 136,000 the largest ones (quest, snake) do not fit any more."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from emu import Emu
from nettest import PKGS, SETUP, Net

NAMES = [n.rsplit("-", 1)[0] for n in sorted(os.listdir(PKGS)) if n.endswith(".ar84")]


def one(job):
    heap, names = job
    out = []
    e = Emu(heap=heap, cpu_s=60, packs=True)
    with open(os.path.join(PKGS, "index2"), "rb") as f:
        net = Net({"/pkgs/index2": f.read()})
    try:
        e.run([s.replace("%s", net.server.base) for s in SETUP], fresh=True)
        e.run(["pacman -Sy"], net=net.dir)
    finally:
        net.close()
    for pkg in names:                   # no network any more: a download would fail
        for n in range(1, 4 if heap < 150000 else 2):       # (as in nettest.install: an install now and then runs out there)
            r = e.run(["clear", "pacman -S --noconfirm " + pkg, "pacman -Qk " + pkg], exit_at_end=False)
            text = "\n".join(r.get("screen", [])) + r["stderr"]
            flat = "".join(text.split())        # (a line breaks at a space, and that one is not shown)
            ok = pkg + ":" in flat and "totalfiles,0altered" in flat and r["error"] is None
            if ok:
                break
        out.append("%d %-20s %s" % (heap, pkg, ("ok" if n == 1 else "ok, try %d" % n) if ok else "FAIL\n" + text[-500:]))
        r = e.run(["pacman -R --noconfirm " + pkg])
        if os.path.basename(pkg) + " " in e.run(["clear", "pacman -Qm"], heap=170000)["stdout"]:
            out.append("%d %-20s FAIL: still there after pacman -R and one exit\n%s" % (heap, pkg, r["stdout"][-500:]))
    return out


def no_cable(heap):
    """a new system that was never plugged in: the index came with the build, as the packages did"""
    e = Emu(heap=heap, cpu_s=60, packs=True)
    r = e.run(["pacman -S --noconfirm snake", "clear", "pacman -Qk snake"], fresh=True, exit_at_end=False)
    ok = "snake:2totalfiles,0altered" in "".join((r["stdout"] + "\n".join(r.get("screen", []))).split()) and r["error"] is None
    return "%d %-20s %s" % (heap, "without a cable", "ok" if ok else "FAIL\n" + r["stdout"][-500:] + r["stderr"][-500:])


def in_a_row(heap):
    """installs, one after the other, in one session, then a command that needs room: what they made must not split the memory"""
    e = Emu(heap=heap, cpu_s=90, packs=True)
    with open(os.path.join(PKGS, "index2"), "rb") as f:
        net = Net({"/pkgs/index2": f.read()})
    try:
        e.run([s.replace("%s", net.server.base) for s in SETUP], fresh=True)
        e.run(["pacman -Sy"], net=net.dir)
    finally:
        net.close()
    r = e.run(["pacman -S --noconfirm " + p for p in ("calc", "tree", "fortune", "notes")] + ["clear", "pacman -Qm", "reboot", "echo it is up"],
              exit_at_end=False)
    up = "\nit is up" in r["stdout"].replace("\r", "")
    there = e.run(["clear", "pacman -Qm"], heap=170000)["stdout"]
    missing = [p for p in ("calc", "tree", "fortune", "notes") if p + " " not in there]
    ok = up and not missing and r["error"] is None
    return "%d %-20s %s" % (heap, "four in a row", "ok" if ok else "FAIL up: %s missing: %s\n%s" % (up, missing, r["stdout"][-400:]))


def questions(heap):
    """after a question the core of pacman stays in memory (A84PX.unload_pacman): whatever comes next still works"""
    e = Emu(heap=heap, cpu_s=90, packs=True)
    r = e.run(["pacman -Q | wc -l > o", "pacman -S --noconfirm tree >> o", "pacman -Q tree >> o", "pacman -Si calc | head -n 1 >> o",
               "tree /etc | tail -n 1 >> o", "pacman -Q | grep -c tree >> o", "pacman -R --noconfirm tree >> o", "pacman -Qm >> o; echo end >> o"],
              fresh=True, exit_at_end=False)
    # (one line: only the last screen can be seen)
    out = e.run(["clear", "tr '\\n' '|' < o"], heap=170000)["stdout"]
    out = "".join(out.split())
    want = ("installedtree1.", "|tree1.", "Name:calc", "director", "|1|removedtree1.2")
    missing = [w for w in want if w not in out]
    ok = not missing and r["error"] is None and "removedtree1.2|end|" in out
    return "%d %-20s %s" % (heap, "questions between", "ok" if ok else "FAIL missing: %s %s\n%s" % (missing, r["error"], out[-600:]))


def saved_at_exit(heap):
    """after an install and some work nothing may be lost by `exit` (typed a second time when it asks for that)"""
    e = Emu(heap=heap, cpu_s=60, packs=True)
    with open(os.path.join(PKGS, "index2"), "rb") as f:
        net = Net({"/pkgs/index2": f.read()})
    try:
        e.run([s.replace("%s", net.server.base) for s in SETUP], fresh=True)
        e.run(["pacman -Sy"], net=net.dir)
    finally:
        net.close()
    r = e.run(["pacman -S --noconfirm calc", "seq 60 > n", "sed -n 's/^5/x/p' n", "df", "find /etc | head -n 2", "calc 2+3",
               "echo precious > keep", "exit", "exit"], exit_at_end=False)
    ok = "\nprecious" in e.run(["clear", "cat keep"], heap=170000)["stdout"].replace("\r", "")
    return "%d %-20s %s" % (heap, "saved at exit", "ok" if ok else "FAIL\n" + r["stdout"][-400:])


if __name__ == "__main__":
    heaps = [int(a) for a in sys.argv[1:]] or [137500, 139000, 158500]
    jobs = [(h, NAMES[i::2]) for h in heaps for i in (0, 1)]
    with ThreadPoolExecutor(4) as p:
        out = [x for part in p.map(one, jobs) for x in part] + list(p.map(in_a_row, [h for h in heaps if h >= 139000])) + list(
            p.map(no_cable, heaps)) + list(
            p.map(questions, (143500, 147000, 151000))) + list(
            p.map(saved_at_exit, sorted({h - d for h in heaps for d in (0, 1500, 3000)})))
    print("\n".join(out))
    bad = sum("FAIL" in x for x in out)
    print("ALL OK" if not bad else "%d FAILED" % bad)
    sys.exit(1 if bad else 0)
