"""The apps (repo/src: files, notes, todo, calc) on the emulated calculator with key presses: does each fit in memory together
with the programs it starts (edit, less, cp)? Run: python3 emu/apptest.py [heap ...]"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nettest
from emu import BS, CLEAR, DOWN, ENTER, LEFT, RIGHT, SECOND, UP, Emu, keys_for_lines as L, keys_for_text as T

SAVE = [CLEAR]
# package: [(command, keys, a command afterwards, what it must print)]
TRY = {
    "diffutils": [("diff .profile .ashrc > o", [], "grep -c ash o", "1")],
    "files": [("files d", T("a") + [ENTER] + T("q") + T("a") + [RIGHT, DOWN, ENTER] + [BS] * 5 + T("c.txt") + [ENTER, CLEAR], "cat d/c.txt", "one"),
              ("files d", [RIGHT, UP, UP, ENTER] + T("n.txt") + [ENTER] + T("hey") + [CLEAR] + T("wq") + [ENTER, CLEAR], "cat d/n.txt", "hey"),
              ("files d", T("b") + [RIGHT, DOWN, DOWN, DOWN, ENTER, DOWN, ENTER, CLEAR], "ls d | wc -l", "3")],
    "notes": [("todo", [ENTER] + T("milk") + [ENTER, UP, ENTER, CLEAR], "cat .todo", "x milk"),
              ("notes", [CLEAR], "ls -a | grep -c notes", "1")],
    "calc": [("calc", T("1/3+1/6") + [ENTER] + T("*4") + [ENTER, CLEAR], "calc ans+1", "3"),
             ("calc 'sqrt 2'", [], "calc '2/8'", "1/4 = 0.25"),
             # the desktop: calc, then System (its output waits for a key), then the console and back
             ("startx", T("2") + T("1/4*12") + [ENTER, CLEAR, CLEAR, CLEAR], "calc ans+1", "4"),
             ("startx", T("3") + [ENTER, CLEAR], "echo ok3", "ok3"),
             ("startx", [ENTER] + L(["echo hi > f", "exit"]) + [CLEAR], "cat f", "hi")],
}
SETUP = ["mkdir d", "echo one > d/a.txt", "echo two > d/b.txt", "seq 60 > n", "sed -n 's/^5/x/p' n | tail -n 1"]


def one(job):
    heap, pkg = job
    out = []
    net = nettest.Net()
    e = Emu(heap=heap, cpu_s=100)
    try:
        e.run([s.replace("%s", net.server.base) for s in nettest.SETUP], fresh=True)
        r = e.run(["pacman -Sy --noconfirm " + pkg], net=net.dir, exit_at_end=False)
        text = "\n".join(r.get("screen", [])) + r["stderr"]
        out.append(("pacman -Sy " + pkg, "installed " + pkg in text and r["error"] is None, text))
    finally:
        net.close()
    e.run(SETUP)
    for cmd, keys, after, want in TRY[pkg]:
        r = e.run(keys=L([SETUP[-1], cmd]) + keys + L(["clear", after]), exit_at_end=False)
        text = "\n".join(r.get("screen", [])) + r["stderr"]
        ok = any(ln.strip() == want for ln in text.split("\n"))
        out.append((cmd + ", " + after, ok and not any(w in text for w in ("memory", "xception", "rror")) and r["error"] is None, text))
    return heap, out


if __name__ == "__main__":
    heaps = [int(a) for a in sys.argv[1:]] or [139000, 156880, 158500]
    bad = 0
    with ThreadPoolExecutor(6) as p:
        for heap, out in p.map(one, [(h, k) for h in heaps for k in TRY]):
            for cmd, ok, text in out:
                if not ok:
                    print("%d %s FAIL\n%s" % (heap, cmd, text[-600:]))
                    bad += 1
            print("%d %-28s %d tries" % (heap, out[0][0], len(out) - 1))
    print("ALL OK" if not bad else "%d FAILED" % bad)
    sys.exit(1 if bad else 0)
