#!/usr/bin/env python3
"""Does the boot leave the heap in one piece? Checks the largest free block at the prompt with heaps around the
calculator's, that all bundles were used, and the smallest heaps that must still boot and save.
   python3 emu/heapcheck.py"""
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emu

LARGEST = 8000      # bytes; 2.5 KB made saves fail after a few commands (2026-12-22)
NORMAL = (155000, 156880, 158500, 161000)   # the calculator without packages is like 158500 here (with them: LIVED_IN)
BOOTS = 110000
SAVES = (124000, 153000)


def one(heap):
    r = emu.Emu().run(["free -l" if heap in NORMAL else "echo hi"], fresh=True, heap=heap)
    m = re.search(r"Mem:\s+\d+\s+\d+\s+(\d+)\s+largest block: (\d+)", r["stdout"])
    return heap, r.get("error"), (int(m.group(1)), int(m.group(2))) if m else None, "Synced filesystem" in r["stdout"]


def again(heap=158500):
    # a reboot from inside must give back what the commands before it loaded
    r = emu.Emu(cpu_s=60).run(["seq 60 > n", "sed -n 's/^5/x/p' n | tail -n 1", "pacman -Q", "for i in 1 2; do echo $i; done",
                               "reboot", "clear", "free -l"], fresh=True, heap=heap)
    m = re.search(r"Mem:\s+\d+\s+\d+\s+(\d+)\s+largest block: (\d+)", r["stdout"])
    return (int(m.group(1)), int(m.group(2))) if m else None


LIVED_IN = (130000, 134000, 138600, 142000, 146000, 150000)   # with packages the lists take RAM, so the heap is smaller


def lived_in():
    # A calculator that is used: eight programs kept in lists, package lists in the heap, 40 lines of history. An empty
    # one started and saved at every size here while the real one could do neither at 134-140 KB (2026-12-23).
    e = emu.Emu(cpu_s=60)
    e.run(["python -c 'for i in range(8): p=\"/usr/bin/p%d\"%i; sh.vfs.write(p,\"x = 1 # text %d\\n\"%i*150); sh.vfs.externalize(p)'",
           "python -c 'for i in range(2): sh.vfs.write(\"/var/lib/pacman/sync/x%d\"%i,\"name\\t1.0\\tdescription %d\\n\"%i*90)'",
           "seq 1000 1012"] + ["echo command number %d" % i for i in range(36)], fresh=True, heap=170000)
    lists = {n: open(os.path.join(e.listdir, n), "rb").read() for n in os.listdir(e.listdir)}

    def one(heap):
        e = emu.Emu(cpu_s=60)
        for n in lists:
            with open(os.path.join(e.listdir, n), "wb") as f:
                f.write(lists[n])
        r = e.run(["touch t1", "clear", "free -l"], heap=heap)
        m = re.search(r"Mem:\s+\d+\s+\d+\s+(\d+)\s+largest block: (\d+)", r["stdout"])
        kept = "t1" in e.run(["ls"], heap=170000)["stdout"].split()
        return heap, r.get("error"), (int(m.group(1)), int(m.group(2))) if m else None, kept
    with ThreadPoolExecutor(6) as p:
        return list(p.map(one, LIVED_IN))


def main():
    bad = 0
    for heap, err, mem, kept in lived_in():
        ok = not err and kept and mem is not None and mem[1] >= 5000
        bad += not ok
        print("in use, heap %d: free/largest %s, saved %s: %s" % (heap, mem, kept, "ok" if ok else "FAILED " + str(err or "")))
    mem = again()
    if mem is None or mem[0] < 48000:
        bad += 1
    print("after a reboot from the prompt:", mem, "FAILED" if bad else "ok")
    with ThreadPoolExecutor(4) as p:
        for heap, err, mem, saved in p.map(one, NORMAL + (BOOTS,) + SAVES):
            ok = not err
            if heap in NORMAL:
                ok = ok and mem is not None and mem[1] >= LARGEST and saved
            elif heap in SAVES:
                ok = ok and saved
            bad += not ok
            print("heap %d: free/largest %s, saved %s: %s" % (heap, mem, saved, "ok" if ok else "FAILED " + str(err or "")))
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
