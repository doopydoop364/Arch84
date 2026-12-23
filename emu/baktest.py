#!/usr/bin/env python3
"""Does the backup system stand on its own? Boots with ONLY the *BAK programs present (deploy.py --bak-only) and the small
launcher an update sends first, and uses commands that load modules by name in every way there is.
   python3 emu/baktest.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import deploy
import emu

HEAP = 156880       # (at the 139,000 of the calculator with five packages `pacman -S` runs out of memory here)
STUB = "print('Update not finished: plug in the PC')\nfrom " + deploy.BAK_LAUNCHER + " import *\n"
STEPS = (
    (["echo hello > f", "grep '^h.l*o$' f", "echo ab | sed 's/\\(a\\)\\(b\\)/\\2\\1/'"], ("hello\n", "ba\n")),
    (["if [[ abc =~ b+ ]]; then echo yes; fi", "for i in 1 2; do echo n$((i*3)); done"], ("yes\n", "n3\nn6\n")),
    (["mkdir -p p/usr/bin", "echo echo packed > p/usr/bin/hi", "makepkg p hi 1.0 x"], ("built",)),
    (["pacman -Sy"], ("synchronized 1 packages",)),
    (["pacman -S --noconfirm hi", "hi"], ("installed hi 1.0", "packed\n")),
    (["python -c 'print(6*7)'", "df", "cat f"], ("hello\n", "42\n", "rootfs")),
    (["man grep", "seq 3 | less"], ("1\n2\n3\n",)),
)


def main():
    ok = True
    with tempfile.TemporaryDirectory() as d:
        os.symlink(HERE, os.path.join(d, "emu"))
        for n in deploy.MODULES + [deploy.LAUNCHER]:
            with open(os.path.join(ROOT, n + ".py")) as f:
                text = deploy.bak_source(f.read())
            with open(os.path.join(d, deploy.bak_name(n) + ".py"), "w") as f:
                f.write(text)
        with open(os.path.join(d, deploy.LAUNCHER + ".py"), "w") as f:
            f.write(STUB)
        os.environ["MICROPYPATH"] = "."
        e = emu.Emu(heap=HEAP, bundled=False)
        e.root = d
        first = True
        for lines, want in STEPS:
            r = e.run(lines, fresh=first)
            first = False
            t = r["stdout"]
            good = not r.get("error") and not r.get("crash") and "Reached target Shutdown" in t and "FAILED" not in t and "out of memory" not in t
            for w in want:
                good = good and w in t
            print("%-60s %s" % (lines[0], "ok" if good else "FAIL"))
            if not good:
                print("   ", r.get("error"), repr(t[-700:]), r["stderr"][-500:])
            ok = ok and good
    print("backup system on its own:", "ok" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
