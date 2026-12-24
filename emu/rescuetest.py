"""After a RAM clear without a computer: all lists are gone, RESTOR84 (tools/a84rescue.py) runs on the emulated calculator,
then Arch84 starts with its files. Run: python3 emu/rescuetest.py"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [HERE, ROOT, os.path.join(ROOT, "tools")]
import a84rescue
from emu import Emu

RUN = """import sys
sys.path.insert(0, "emu")
import ti_system
ti_system.LISTDIR, cut = sys.argv[1], int(sys.argv[3])
if cut:
    ti_system.CUT = cut
answer = sys.argv[4]
def input(p):
    print(p + answer)
    return answer
import builtins
import gc


class Started:
    pass


def imp(name, *a):
    if name == "ARC84BAK":
        gc.collect()
        print("STARTED", gc.mem_alloc() - before)       # what RESTOR84 leaves in memory
        return Started
    return real(name, *a)


real = builtins.__import__
builtins.__import__ = imp
builtins.input = input
sys.path.insert(0, sys.argv[2])
gc.collect()
before = gc.mem_alloc()
import RESTOR84
"""


def lists(e):
    out = {}
    for n in os.listdir(e.listdir):
        with open(os.path.join(e.listdir, n), "rb") as f:
            b = f.read()
        out[n] = list(struct.unpack("<%dd" % b[0], b[101:101 + 8 * b[0]]))
    return out


def ints(e):
    return {n: [int(x) for x in v] for n, v in lists(e).items()}


def rescue(e, text, heap, cut=0, answer="no"):
    with tempfile.TemporaryDirectory() as d:
        for n, t in text + [("run", RUN)]:
            with open(os.path.join(d, n + ".py"), "w") as f:
                f.write(t)
        p = subprocess.run([e.mp, "-X", "heapsize=%d" % heap, d + "/run.py", e.listdir, d, str(cut), answer], cwd=ROOT,
                           capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    return p.stdout + p.stderr


def main():
    bad = 0

    def check(what, ok, more=""):
        nonlocal bad
        bad += not ok
        print("%-52s %s" % (what, "ok" if ok else "FAIL " + more))

    show = ["clear", "wc -c big; tail -n 1 big; cat a/b/c; ls"]
    want = ["2692 big", "700", "it is \\ \" here", "a/  big"]

    def files(e):
        out = e.run(show)["stdout"].replace("\r", "").split("\n")
        return all(w in out for w in want), "\n".join(out)

    e = Emu(heap=143500)
    e.run(["seq 700 > big", "mkdir -p a/b; echo 'it is \\ \" here' > a/b/c", "echo x > y; rm y"], fresh=True)
    check("files made", *files(e))
    was = ints(e)
    text = a84rescue.programs(lists(e), "2026-12-24-101726")
    check("%d lists, %d bytes" % (len(was), len(text[0][1])), all(32 <= ord(c) < 127 or c == "\n" for n, t in text for c in t) and "\\" not in text[0][1])
    for heap in (143500, 110000, 90000):
        n = Emu(heap=143500)                            # (nothing in it)
        out = rescue(n, text, heap)
        check("all lists as they were, heap of %d" % heap, "STARTED" in out and ints(n) == was, out[-300:])
    check("and Arch84 starts with the files", *files(n))
    # and all of it: only what is in the Archive is left, RESTOR84 starts the copy of the launcher
    for heap in (139000, 143500):
        n = Emu(heap=heap, cpu_s=60)
        with open(n.sysdir + "/ARCH84.py") as f:
            launcher = f.read()
        for name, t in text + [("ARC84BAK", launcher), ("ARCH84", "import RESTOR84\n")]:
            with open(n.sysdir + "/" + name + ".py", "w") as f:
                f.write(t)
        r = n.run(show, fresh=True)
        out = r["stdout"].replace("\r", "").split("\n")
        check("RESTOR84 starts Arch84 itself, heap of %d" % heap, all(w in out for w in want) and not r["error"]
              and "skipped" not in r["stdout"], str(r["error"]) + r["stdout"][-600:] + r["stderr"][-300:])
    # with a full save the data must not stay in memory: Arch84 starts from here (it was 26 KB of 23 once)
    full = lists(e)
    full.update(("Z%04d" % i, [float(i * 7919 * (j + 1) % 1099511627776) + 0.5 for j in range(100)]) for i in range(35))
    text2 = a84rescue.programs(full, "2026-12-24-101726")
    size = len(text2[0][1])
    out = rescue(Emu(heap=143500), text2, 143500)
    left = int(out.split("STARTED ")[-1].split()[0]) if "STARTED" in out else size
    check("%d bytes restored, %d stay in memory" % (size, left), size > 25000 and left < 10000, out[-300:])
    n = Emu(heap=143500)
    k = len(was)
    for cut in (1, 2, k // 2, k):
        rescue(n, text, 143500, cut)
        check("switched off after %d lists: no half save" % cut, len(lists(n).get("A84", [])) < 6)
    out = rescue(n, text, 143500)
    check("then again", "STARTED" in out and ints(n) == was, out[-300:])
    n.run(["echo new > new"])
    now = lists(n)
    check("not without a yes", "Replace ALL" in rescue(n, text, 143500) and lists(n) == now and now != lists(e))
    out = rescue(n, text, 143500, answer="yes")
    ok, after = files(n)
    check("yes: the files of the backup, without the new one", "Done. Now run ARCH84" in out and "STARTED" not in out and ok, after)
    print("ALL OK" if not bad else "%d FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
