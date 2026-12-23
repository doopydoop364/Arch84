#!/usr/bin/env python3
"""Does every heavy command work from a fresh prompt with the memory the calculator really has (emu.HEAP) and somewhat
less? Python gets the RAM that is left there, so one more package makes the heap smaller. The result must be the same
as with plenty of memory.
   python3 emu/needtest.py [HEAP...]"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import emu

HEAPS = (135000, emu.HEAP)
COMMANDS = ("for i in 1 2; do echo a$i | sed 's/a/b/'; done", "[[ abc =~ b(.) ]] && echo ${BASH_REMATCH[1]}",
            "for i in 1 2; do echo a$i | grep 'a[12]'; done", "if echo abc | grep -q 'b.'; then echo yes; fi",
            "seq 5 | awk '{s+=$1} END {print s}'", "f() { local a=$1; echo $((a*2)); }; f 21", "case abc in a*) echo A;; esac",
            "seq 30 | grep -E '^2[0-9]$' | tail -n 1", "seq 9 | sed 's/5/x/' | tail -n 5", "echo '2^64' | bc",
            "man ls", "find / -name 'p*' | head -n 2", "useradd bob; id bob", "seq 20 | sort -r | head -n 2")


def result(command, heap):
    r = emu.Emu(heap=heap, cpu_s=60).run(["clear", command], fresh=True)
    return r["error"], r["stdout"]


def main():
    heaps = [int(a) for a in sys.argv[1:]] or HEAPS
    bad = 0
    with ThreadPoolExecutor(4) as p:
        for command, want, got in p.map(lambda c: (c, result(c, 220000), [result(c, h) for h in heaps]), COMMANDS):
            good = want[0] is None and "Reached target Shutdown" in want[1] and "memory" not in want[1]
            for h, g in zip(heaps, got):
                ok = good and g == want
                bad += not ok
                print("%d %-60s %s" % (h, command[:60], "ok" if ok else "FAIL\n    %r" % (g,)))
    print("ALL OK" if not bad else "%d FAILED" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
