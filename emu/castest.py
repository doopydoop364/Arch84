"""CAS84 as it is sent, in the small memory of the calculator: python3 emu/castest.py [HEAP]
Types some lines with steps on, says how much memory stays free. The calculator gives a program about 139,000 bytes."""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "cas84"))
import build

DRAW = '''
def set_color(r, g, b): pass
def fill_rect(x, y, w, h):
    assert w > 1 and h > 1 and x >= -1 and y >= -1 and x + w <= 320 and y + h <= 210
def draw_text(x, y, s): pass
'''
SYSTEM = '''
import gc
K = {"x": 32, "^": 51, "/": 55, "(": 63, ")": 64, "*": 65, "-": 75, "+": 85, "=": 91, ",": 62, "<": 95, "7": 72, "8": 73, "9": 74, "4": 82, "5": 83, "6": 84, "1": 92, "2": 93, "3": 94, "0": 102, ".": 103, "y": 44, "s": 52, "l": 81}
L = ["x^2-5x+6=0", "s2x)*x", "1/(x^2-1)", "x+y=3,x-y=1", "x^4-10x^2+1=0", "(x+y+1)^5", "x^2-4<0", "l x+1)/x", "s x)=1/2", "x^3-3x-1=0"]
q = [22]
low = [10 ** 9]
def get_key(n):
    if not q:
        gc.collect()
        low[0] = min(low[0], gc.mem_free())
        if not L:
            print("free", low[0])
            return 45
        s = L.pop(0)
        for c in s:
            if c != " ":
                q.append(K[c])
        q.append(105)
        if len(L) == 4:
            q.extend([13, 45, 14, 26, 85, 45])
    return q.pop(0)
def disp_clr(): pass
'''


def run(heap):
    with tempfile.TemporaryDirectory() as d:
        for n, t in (("CAS84", build.STARTER), ("CAS84D", build.program()), ("ti_draw", DRAW), ("ti_system", SYSTEM)):
            with open(os.path.join(d, n + ".py"), "w") as f:
                f.write(t)
        r = subprocess.run([os.environ["A84_MICROPYTHON"], "-X", "heapsize=%d" % heap, "CAS84.py"], cwd=d, capture_output=True,
                           text=True, timeout=100, stdin=subprocess.DEVNULL)
    last = (r.stdout + r.stderr).strip().split("\n")[-1]
    ok = r.returncode == 0 and last[:5] == "free " and int(last[5:]) > 15000
    print(heap, last, "ok" if ok else "BAD")
    return ok


if __name__ == "__main__":
    heaps = [int(a) for a in sys.argv[1:]] or [125000, 136000, 139000]
    sys.exit(0 if all([run(h) for h in heaps]) else 1)
