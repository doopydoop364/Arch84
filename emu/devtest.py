"""The apps and packages by key presses on whole emulated calculators (native/evoemu), several at a time, each its own copy of one snapshot
with all packages installed. Pictures to look at: OUT/PACKAGE.png, a row for each try (it started, before it was left, a command afterwards).
Run: python3 emu/devtest.py FLASH STATE OUT [PACKAGE ...]"""
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.dirname(HERE)
sys.path[:0] = [HERE, WT, WT + "/tools"]
from PIL import Image
from apptest import SETUP, TRY
from csc import GK2CSC
from emu import CLEAR, DOWN, ENTER, LEFT, RIGHT, UP, keys_for_lines as L

MORE = {
    # the desktop with everything installed: its last page, System (its output waits for a key), Quit
    "desktop": [("startx", [DOWN] * 4 + [CLEAR], "echo ok0", "ok0"), ("startx", [DOWN] * 4 + [RIGHT] * 3 + [ENTER], "echo ok1", "ok1"),
                ("startx", [DOWN] * 4 + [RIGHT] * 2 + [ENTER], "", "")],
    "small": [(c, [], "echo $?", "0") for c in ("ascii", "cowsay hi", "fortune", "hello", "cowfortune", "tree", "echo a | md5sum")],
    "more": [(c, [], "echo $?", "0") for c in ("solve 'x^2-4=0'", "cal", "printf 'b\\na\\n' | shuf | wc -l", "seq 3 | tac", "man snake")],
    "games": [("snake", [RIGHT, DOWN, CLEAR], "echo ok1", "ok1"), ("cmatrix", [CLEAR], "echo ok2", "ok2"),
              ("clock", [CLEAR], "echo ok3", "ok3"), ("quest", [ENTER, CLEAR, CLEAR], "echo ok4", "ok4")],
}


def one(job):
    flash, state, out, pkg = job
    d = os.path.join(out, pkg)
    os.makedirs(d, exist_ok=True)
    tool = [WT + "/tools/evoemu.sh", d]
    subprocess.run(tool + ["start", flash, state], check=True, stdout=subprocess.DEVNULL)

    def usb(*a):
        for _ in range(4):
            r = subprocess.run(tool + ["run", "timeout", "20", "python3", WT + "/evo_usb.py"] + list(a), cwd=WT, capture_output=True, text=True)
            if r.returncode == 0:
                return
            time.sleep(1)
        raise RuntimeError(pkg + ": " + (r.stdout + r.stderr)[-200:])

    def press(keys):
        part = []
        for k in keys:
            part.append(GK2CSC[k])
            if k in (ENTER, CLEAR, UP, DOWN, LEFT, RIGHT):
                usb("--keys", ",".join(map(str, part)))
                part = []
                time.sleep(0.6 if k in (ENTER, CLEAR) else 0.1)
        if part:
            usb("--keys", ",".join(map(str, part)))

    n = [0]

    def shot():
        n[0] += 1
        p = "%s/%02d.png" % (d, n[0])
        usb("--screenshot", p)
        return Image.open(p).convert("RGB")

    try:
        time.sleep(1)
        press(L(["clear"] + (SETUP if pkg in TRY else [])))
        time.sleep(1)
        rows = []
        for cmd, keys, after, want in dict(TRY, **MORE)[pkg]:
            if cmd == "startx" and pkg != "desktop":
                continue                    # (its numbers are for a desktop with one app)
            press(L(["clear", cmd]))
            time.sleep(1.5)
            row = [shot()]
            end = len(keys)
            while end and keys[end - 1] == CLEAR:
                end -= 1
            press(keys[:end])
            time.sleep(0.7)
            row.append(shot())
            press(keys[end:] + L([after]))
            time.sleep(1)
            rows.append(row + [shot()])
        s = Image.new("RGB", (990, 250 * len(rows)), "red")
        for y, row in enumerate(rows):
            for x, i in enumerate(row):
                s.paste(i, (330 * x, 250 * y))
        s.save(os.path.join(out, pkg + ".png"))
        return pkg, "%d tries" % len(rows)
    except Exception as e:
        return pkg, "FAILED " + repr(e)
    finally:
        subprocess.run(tool + ["ctl", "quit"], stdout=subprocess.DEVNULL)


if __name__ == "__main__":
    flash, state, out = [os.path.abspath(a) for a in sys.argv[1:4]]
    with ThreadPoolExecutor(5) as p:
        for pkg, r in p.map(one, [(flash, state, out, k) for k in sys.argv[4:] or list(TRY) + list(MORE)]):
            print(pkg, r, flush=True)
