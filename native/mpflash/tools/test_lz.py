#!/usr/bin/env python3
"""The C versions of lz_compress, lz_decompress and adler (port/arch84_lz.c) and the interpreter's arithmetic with floats:
one program runs here, with Arch84's Python versions, and in the emulator, with the C ones. Every line must be the same."""
import contextlib, io, os, re, subprocess, sys, tempfile
from pathlib import Path
T = Path(__file__).resolve().parent
SRC = T.parents[2]
ROOT = Path.home() / "arch84-mpflash"
IMG, MP = ROOT / "image", ROOT / "micropython"
PROG = r'''
import gc
from A84CM import lz_compress
from A84CZ import lz_decompress
from A84ST import adler
S = [84]
def rnd(n):
    S[0] = (S[0] * 16807) % 2147483647
    return S[0] % n
def data(n, kind):
    b = bytearray(n)
    for i in range(n):
        if kind == 0: b[i] = rnd(256)
        elif kind == 1: b[i] = 97 + rnd(3)
        elif kind == 2: b[i] = (i // 7) & 255
        elif kind == 3: b[i] = 65
        else: b[i] = b[i - 1 - rnd(min(i, 60))] if i and rnd(9) else rnd(256)
    return bytes(b)
def show(name, *v): print("<" + name, *v, end=">\n")
for kind in range(5):
    for n in (0, 1, 2, 3, 4, 17, 18, 19, 63, 64, 65, 500, 2048, 5000):
        d = data(n, kind)
        c = lz_compress(d)
        past = bytearray(n + 10)
        lz_decompress(b"##" + c + b"!", n, 2, 2 + len(c), past, 7)
        show("lz", kind, n, len(c), adler(1, 0, c), lz_decompress(c, n) == d, bytes(past[7:7 + n]) == d, bytes(past[:7]) == bytes(7), bytes(past[7 + n:]) == bytes(3))
        for cut in (0, 1, len(c) // 2, len(c) - 1):     # damaged data: an error, or something of the right length
            for x in (c[:cut], c[:cut] + bytes([rnd(256)]) + c[cut + 1:]):
                try: r = adler(1, 0, lz_decompress(x, n))
                except ValueError: r = "error"
                show("bad", kind, n, cut, r)
        gc.collect()
show("adler", adler(65520, 65520, b"\xff" * 3000), adler(1, 0, bytearray(b"abc")), adler(5, 6, memoryview(b"xabc")[1:]), adler(7, 8, b""))
def num(): return (1 + rnd(1073741824) / 1073741824.0 + rnd(4194304) / 4503599627370496.0)
H = [1, 0]
def dig(x):
    neg = x < 0
    if neg: x = -x
    x = int(x)
    H[0], H[1] = adler(H[0], H[1], bytes([(x >> (8 * i)) & 255 for i in range(7)] + [neg]))
for i in range(1500):
    a = num(); b = num()
    e = 2.0 ** rnd(40)
    dig((a + b) * 2251799813685248.0); dig((a - b) * 4503599627370496.0); dig(a * b * 2251799813685248.0)
    dig(a / b * 9007199254740992.0); dig((a * e + b) / e * 2251799813685248.0); dig((b - a * e) / e * 4503599627370496.0)
    H[0] = (H[0] + (a < b) + 2 * (a <= b) + 4 * (a == a) + 8 * (a > e)) % 65521
    if i % 100 == 99: show("float", i, H[0], H[1])
show("zero", 0.0 == -0.0, 1.5 - 1.5 == 0, -(1.5 - 1.5) == 0, 1e308 * 10 > 1e308, 5e-324 / 2 == 0, float(-7), int(-7.9), round(2.5), 7.5 // 2, -7.5 % 2)
'''


def lines(s): return re.findall(r"<(.*?)>", s)


with tempfile.TemporaryDirectory(prefix="a84lz") as d:
    d = Path(d)
    (d / "ARCH84.py").write_text(PROG)
    files = []
    for f in [d / "ARCH84.py"] + sorted(SRC.glob("A84*.py")):
        files.append(d / (f.stem + ".mpy"))
        subprocess.run([MP / "mpy-cross/mpy-cross", "-s", f.name, "-o", files[-1], f], check=True)
    subprocess.run([sys.executable, T / "mk_xip.py", MP / "ports/minimal/build/genhdr/qstrdefs.generated.h", d, *files, "--code", IMG / "code3.bin"],
                   check=True, stdout=subprocess.DEVNULL)
    sys.path.insert(0, str(SRC))
    here = io.StringIO()
    with contextlib.redirect_stdout(here): exec(compile(PROG, "PROG", "exec"), {"__name__": "prog"})
    p = subprocess.run([ROOT / ".venv-emu/bin/python3", T / "emu2_heap.py", IMG / "mpim.bin", IMG / "mpix.bin", "0x1A000",
                        *sorted(d.glob("pack?.bin"))], capture_output=True, text=True)
a, b = lines(here.getvalue()), lines(p.stdout)
diff = [(x, y) for x, y in zip(a, b) if x != y]
print("%d lines, %d differ" % (len(a), len(diff) + abs(len(a) - len(b))))
for x, y in diff[:8]: print("  here:", x, "\n  C:   ", y)
if a != b: print(p.stdout[-600:], p.stderr[-600:])
print("PASS" if a == b and a else "FAILED")
sys.exit(a != b or not a)
