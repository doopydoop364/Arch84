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
exec(open(sys.argv[2]).read(), {"input": input})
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
        for n, t in (("r.py", text), ("run.py", RUN)):
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        p = subprocess.run([e.mp, "-X", "heapsize=%d" % heap, d + "/run.py", e.listdir, d + "/r.py", str(cut), answer], cwd=ROOT,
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
    text = a84rescue.program(lists(e), "2026-12-24-101726")
    check("%d lists, %d bytes" % (len(was), len(text)), all(32 <= ord(c) < 127 or c == "\n" for c in text) and "\\" not in text)
    for heap in (143500, 110000, 90000):
        n = Emu(heap=143500)                            # (nothing in it)
        out = rescue(n, text, heap)
        check("all lists as they were, heap of %d" % heap, "Done. Now run ARC84BAK" in out and ints(n) == was, out[-300:])
    check("and Arch84 starts with the files", *files(n))
    n = Emu(heap=143500)
    k = len(was)
    for cut in (1, 2, k // 2, k):
        rescue(n, text, 143500, cut)
        check("switched off after %d lists: no half save" % cut, len(lists(n).get("A84", [])) < 6)
    out = rescue(n, text, 143500)
    check("then again", "Done." in out and ints(n) == was, out[-300:])
    n.run(["echo new > new"])
    now = lists(n)
    check("not without a yes", "Replace ALL" in rescue(n, text, 143500) and lists(n) == now and now != lists(e))
    out = rescue(n, text, 143500, answer="yes")
    ok, after = files(n)
    check("yes: the files of the backup, without the new one", "Done." in out and ok, after)
    print("ALL OK" if not bad else "%d FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
