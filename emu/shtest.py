#!/usr/bin/env python3
"""The shell-language snippets of test_shell_vs_bash.py on MicroPython with a calculator-sized heap: output and
status must be the same as on desktop Python (which is compared with bash there).
   python3 emu/shtest.py [HEAP]"""
import json
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tools"))
from emu import find_mp
import bundle
import test_shell_vs_bash as T
import test_text_vs_real as X

HEAP = 156880       # all snippets run in one session without a prompt (no A84NM.grow): too much for the calculator's
                    # 139,000, where emu/needtest.py tries the heavy commands
PROGRAM = r'''
import sys, gc
gc.threshold(8192)
sys.path.insert(0, %r)
HOOK
for b in ("A84B1", "A84B2", "A84B3"):
    __import__(b)
from A84KN import Kernel
from A84SH import Shell
from A84MS import MemStorage
class Term:
    def write(self, s): self.e = (self.e + s)[-300:]
    def post(self, s, pending=False): pass
    def busy(self): pass
    def clear(self): pass
t = Term()
import json
for line in open(%r):
    code, files = json.loads(line)
    t.e = ""
    sh = Shell(Kernel(MemStorage()), t)
    for n in list(sh.vfs.listdir(sh.cwd)):
        sh.vfs.remove(sh.cwd + "/" + n)
    for n in files:
        if "/" in n:
            sh.vfs.mkdir(sh.cwd + "/" + n.split("/")[0])
        sh.vfs.write(sh.cwd + "/" + n, files[n])
    sh.vfs.write("/tmp/s", code + "\n")
    sh._sink = box = [""]
    st = sh.run_script(sh.vfs.lines("/tmp/s"), ["s"])
    sh.flush_out()
    d = box[0]
    print(json.dumps([d if isinstance(d, str) else "".join(d), st, t.e]))
'''


def main():
    heap = int(sys.argv[1]) if len(sys.argv) > 1 else HEAP
    cases = [(c, {}) for c in T.cases()] + [(c, X.FILES) for c in X.CASES]     # (and those of grep and sed)
    bad = 0
    with tempfile.TemporaryDirectory() as d:
        for prog, text in bundle.build():
            with open(os.path.join(d, prog + ".py"), "w") as f:
                f.write(text)
        cf, pf = os.path.join(d, "cases"), os.path.join(d, "main_.py")
        with open(cf, "w") as f:
            f.write("".join(json.dumps(c) + "\n" for c in cases))
        with open(pf, "w") as f:
            f.write(PROGRAM.replace("HOOK\n", bundle.hook()) % (d, cf))
        p = subprocess.run([find_mp(), "-X", "heapsize=%d" % heap, pf], capture_output=True, text=True, timeout=300)
    got = [json.loads(x) for x in p.stdout.splitlines()]
    for (c, files), g in zip(cases, got):
        want = X.ours(c) if files else T.ours(c)
        if want[0] != g[0] or want[1] != g[1]:
            bad += 1
            print("DIFFERENT %s\n  desktop: %r\n  small:   %r" % (c, want, g))
    if len(got) != len(cases):
        bad += 1
        print("stopped after %d of %d: %s" % (len(got), len(cases), p.stderr[-600:]))
    print("shell language on MicroPython, heap %d: %d snippets, %s" % (heap, len(got), "ok" if not bad else "FAILED"))
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
