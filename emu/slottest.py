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
            flat = text.replace("\n", "")
            ok = pkg + ": " in flat and " total files, 0 altered" in flat and r["error"] is None
            if ok:
                break
        out.append("%d %-20s %s" % (heap, pkg, ("ok" if n == 1 else "ok, try %d" % n) if ok else "FAIL\n" + text[-500:]))
        e.run(["pacman -R --noconfirm " + pkg])
    return out


if __name__ == "__main__":
    heaps = [int(a) for a in sys.argv[1:]] or [137500, 139000, 158500]
    jobs = [(h, NAMES[i::2]) for h in heaps for i in (0, 1)]
    with ThreadPoolExecutor(4) as p:
        out = [x for part in p.map(one, jobs) for x in part]
    print("\n".join(out))
    bad = sum("FAIL" in x for x in out)
    print("ALL OK" if not bad else "%d FAILED" % bad)
    sys.exit(1 if bad else 0)
