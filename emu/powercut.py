#!/usr/bin/env python3
"""Power-cut sweep: kill the emulated calculator after k list stores during a
sync (k = 0..), reboot, and require the filesystem to be exactly the old save or
the new one - never corrupt, never a mix. Lists are the only persistent state.
   python3 emu/powercut.py [nfiles]"""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from emu import Emu, ROOT

def saved(listdir):
    # every saved file, read from the lists by the desktop build. The command history is left out:
    # it differs with the commands typed, not with where the power was cut.
    sys.path.insert(0, ROOT)
    from A84KN import Kernel
    import A84BT
    from A84ST import ListStore

    def get(name):
        with open(os.path.join(listdir, name), "rb") as f:
            d = f.read()
        return [int(x) if d[1 + i] else x for i, x in enumerate(struct.unpack_from("<%dd" % d[0], d, 101))]

    def put(name, data):
        raise RuntimeError("reading only")
    k = Kernel(ListStore(put, get, "ti-lists"))
    A84BT.boot(k)
    if not k.sync_ok:
        return "does not load"
    out = {}
    todo = ["/"]
    while todo:
        p = todo.pop()
        for n in k.vfs.listdir(p):
            q = p.rstrip("/") + "/" + n
            if q in ("/proc", "/dev"):
                continue                # made up on the spot (uptime ...), never saved
            if k.vfs.isdir(q):
                out[q] = None
                todo.append(q)
            elif n != ".ash_history":
                out[q] = k.vfs.read(q)
    return out


def state(e):
    # -> (saved files, problems seen while the emulated calculator boots from them)
    files = saved(e.listdir)
    txt = e.run(["cat f0 f7 g0"])["stdout"]
    return files, [w for w in ("FAILED", "Corrupt", "Saving off", "out of memory") if w in txt]

def main(n=40, mode="cut"):
    base = [f"echo A{i} > f{i}" for i in range(n)] + ["sync"]
    change = [f"echo B{i} > f{i}" for i in range(0, n, 3)] + ["echo BB > g0", "sync"]
    e0 = Emu()
    e0.run(base, fresh=True)
    ref_old, _ = state(e0)
    # reference new state (no cut)
    import shutil
    snap = e0.listdir + ".snap"
    shutil.copytree(e0.listdir, snap)
    e0.run(change, exit_at_end=False)
    ref_new, _ = state(e0)
    home = "/home/evo/"
    if (len([p for p in ref_old if p.startswith(home + "f")]) != n or ref_old[home + "f0"] != "A0\n"
            or home + "g0" in ref_old or ref_new[home + "f0"] != "B0\n" or ref_new[home + "g0"] != "BB\n"):
        print("the reference saves are wrong: this check would prove nothing")
        return 1
    bad = 0
    k = 0
    while True:
        shutil.rmtree(e0.listdir); shutil.copytree(snap, e0.listdir)
        if mode == "cut":
            r = e0.run(change, exit_at_end=False, cut=k)
            cut_happened = r.get("error") and "SystemExit" in r["error"]
        else:
            r = e0.run(change, exit_at_end=False, fail=k)
            cut_happened = k < r["stores"] + 1 and ("store_list failed" in r["stdout"] or "out of memory" in r["stdout"])
        files, boot_bad = state(e0)
        verdict = "OLD" if files == ref_old else "NEW" if files == ref_new else "MIXED/OTHER"
        if verdict == "MIXED/OTHER" or boot_bad:
            bad += 1
            print("k=%d cut=%s -> %s %s %s" % (k, bool(cut_happened), verdict, boot_bad, files if isinstance(files, str) else len(files)))
        if not cut_happened:
            print("no cut at k=%d (sync needs %d stores); final state %s" % (k, k, verdict))
            break
        k += 1
    shutil.rmtree(snap, ignore_errors=True)
    print("powercut: %d cut points tested, %d bad" % (k, bad))
    return bad

if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    sys.exit(1 if main(int(a[0]) if a else 40, "fail" if "--fail" in sys.argv else "cut") else 0)
