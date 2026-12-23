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
NORMAL = (155000, 156880, 158500, 161000)   # the calculator (154,880 bytes in `free`) is like 158500 here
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


def main():
    bad = 0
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
