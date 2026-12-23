#!/usr/bin/env python3
"""The program packages of repo/src on the emulated device: installed by pacman, started from the prompt, with the
calculator's heap and a smaller one.
   python3 emu/gametest.py"""
import os, re, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from emu import Emu, ENTER, CLEAR, keys_for_lines
import ar84pack
import mkrepo

# get_key(0) never sees a key in the emulator: Snake runs into the wall by itself, cmatrix gets an end
CHANGED = {"cmatrix": ("while (key(0) or 32) == 32:", "for _ in range(80):")}
HEAPS = (139000, 153000, 158500, 161000)      # the calculator is like 139000 with five packages, 159000 without


def main():
    ok = True
    with tempfile.TemporaryDirectory() as d:
        src, mods = os.path.join(d, "src"), os.path.join(d, "mods")
        os.makedirs(mods)
        files = []
        for name in ("snake", "cmatrix"):
            p = os.path.join(src, name)
            shutil.copytree(os.path.join(ROOT, "repo/src", name), p)
            if name in CHANGED:
                f = os.path.join(p, "root/usr/bin", name)
                text = open(f).read()
                assert CHANGED[name][0] in text
                with open(f, "w") as h:
                    h.write(text.replace(*CHANGED[name]))
            info, text = mkrepo.build_package(p, name)
            files.append(os.path.join(d, name + "-" + info["version"] + ".ar84"))
            with open(files[-1], "w", encoding="utf-8", newline="") as h:
                h.write(text)
        allm = ar84pack.build_repo("core", files, mods)
        allm["R84REG.py"] = ar84pack.registry_source(["core"])
        for fn, text in allm.items():
            with open(os.path.join(mods, fn), "w", encoding="utf-8") as h:
                h.write(text)
        os.environ["MICROPYPATH"] = ".:" + mods
        for heap in HEAPS:
            e = Emu(heap=heap)
            r = e.run(["pacman -Syy", "pacman -S snake cmatrix", "y"], fresh=True)
            keys = keys_for_lines(["snake 9"]) + [26, ENTER, CLEAR] + keys_for_lines(["cmatrix", "free -l"])
            r2 = e.run(keys=keys)
            t = r2["stdout"]
            good = re.search(r"score \d+  best \d+", t.replace("\n", "")) and "largest block" in t and "Reached target Shutdown" in t and "FAILED" not in t
            good = good and not r.get("error") and not r2.get("error") and "rror" not in t and "out of memory" not in t
            ok = ok and good
            print("heap", heap, "ok" if good else "FAIL\n" + r["stdout"][-600:] + "\n----\n" + t[-900:] + r2["stderr"][-300:])
            if good:
                print("   ", [l for l in t.split("\n") if "Mem:" in l or "largest" in l])
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
