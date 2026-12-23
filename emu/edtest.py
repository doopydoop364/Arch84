#!/usr/bin/env python3
"""Editor on the emulated device: typing, saving, a big file, memory."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu import Emu, keys_for_text, keys_for_lines, ENTER, CLEAR

def edit_session(pre, typed, post, **kw):
    ks = keys_for_lines(pre) + keys_for_lines(["edit note"]) + typed + keys_for_lines(post)
    return ks

def main():
    e = Emu()
    ok = True
    # 1. create a file through the editor, save, cat it back
    typed = keys_for_text("hello") + [ENTER] + keys_for_text("world") + [CLEAR] + keys_for_text("wq") + [ENTER]
    r = e.run(keys=edit_session([], typed, ["cat note"]), fresh=True)
    good = "hello\nworld\n" in r["stdout"] and "Traceback" not in r["stderr"] + r["stdout"]
    print("create+save+cat:", "ok" if good else "FAIL"); ok &= good
    # 2. big file (about 10 KB) opens, one edit, saves, persists after exit/reboot
    pre = ["echo " + "x" * 70 + " > a"] + ["cat a a > b", "cat b b > a"] * 3
    typed = [CLEAR] + keys_for_text("200") + [ENTER] + keys_for_text("zz") + [CLEAR] + keys_for_text("wq") + [ENTER]
    r = e.run(keys=edit_session(pre, [], []) [:0] + keys_for_lines(pre) + keys_for_lines(["wc a", "edit a"]) + typed + keys_for_lines(["wc a", "sync"]), fresh=True)
    t = r["stdout"]
    print("big file:", [l for l in t.split("\n") if l.strip().endswith(" a")], "minfree", r["min_free_gc"],
          "errors:", [w for w in ("out of memory", "Traceback", "too large") if w in t])
    # 3. random key fuzz inside the editor
    import random
    bad = 0
    for seed in range(12):
        rng = random.Random(seed)
        codes = [105, 105, 24, 25, 26, 34, 23, 45, 21, 31, 41, 42, 55, 72, 95, 102]
        typed = [rng.choice(codes) for _ in range(800)]
        r = e.run(keys=keys_for_lines(["edit z"]) + typed, fresh=True)
        txt = r["stdout"] + r["stderr"]
        if any(w in txt for w in ("Traceback", "internal error", "terminal error")) or r.get("crash"):
            bad += 1
            print("editor key fuzz seed", seed, "FAIL", txt[-200:])
    print("editor key fuzz: 12 runs,", bad, "failures"); ok &= bad == 0
    # 4. less: scrolls, searches, goes back to the start of a pipe, leaves; the history search
    s = ["seq 60 > n", "less n"]
    for keys, want in (("", "n 1"), ("/4.\n", "n 40"), ("/4.\nnn", "2"), (" ", "n 11"), (" g", "n 1")):
        ks = []
        for part in keys.split("\n"):
            ks += (([ENTER] if ks else []) + keys_for_text(part)) if part or ks else []
        r = e.run(keys=keys_for_lines(s) + ks, fresh=True, exit_at_end=False, shots=True)
        # the status row at the bottom has the number of the first line; only what changed in it is drawn again
        last = r["screens"][-1][-1].strip()
        if last != want:
            ok = False
            print("less", repr(keys), "FAIL: status", repr(last), "wanted", repr(want))
        r2 = e.run(keys=keys_for_lines(s) + ks + keys_for_text("q") + keys_for_lines(["echo left"]), fresh=True)
        t = r2["stdout"]
        good = "left\n" in t and "rror" not in t + r2["stderr"] and "out of memory" not in t
        if not good:
            print(repr(keys), t[-300:], r2["stderr"][-200:])
        print("less", repr(keys), "ok" if good else "FAIL"); ok &= good
    r = e.run(keys=keys_for_lines(["seq 60 | less"]) + keys_for_text(" /5.") + [ENTER] + keys_for_text("ggq") + keys_for_lines(["echo left"]), fresh=True)
    good = "left\n" in r["stdout"] and "rror" not in r["stdout"]
    print("less in a pipe:", "ok" if good else "FAIL " + r["stdout"][-300:]); ok &= good
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
