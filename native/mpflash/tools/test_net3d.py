#!/usr/bin/env python3
"""port/arch84_net.c on the PC: does the nearest cell win at every dot, from every side? python3 test_net3d.py [PICTURE.png]
The answer to compare with: the same cells with a depth for every dot (slow, and simple enough to trust)."""
import ctypes
import math
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
W, H, NONE = 320, 240, -32768


def library(d):
    so = Path(d) / "net.so"
    subprocess.run(["cc", "-O1", "-fsanitize=undefined", "-fno-sanitize-recover", "-shared", "-fPIC", "-DHOST", "-Wall", "-Wextra", "-o", so,
                    HERE.parent / "port/arch84_net.c"], check=True)
    return ctypes.CDLL(str(so))


def heights(f, n):
    r = []
    for j in range(n):
        for i in range(n):
            z = f(2 * i / (n - 1) - 1, 2 * j / (n - 1) - 1)
            r.append(NONE if z is None else round(1000 * z))
    return r


def draw(lib, z, n, turn, tilt, rows=38):
    guard = 5000
    fb = (ctypes.c_uint16 * (W * H + 2 * guard))()
    buf = (ctypes.c_uint16 * (W * rows + 100))(*[9] * (W * rows + 100))
    v = [round(1024 * g(math.radians(a))) for a in (turn, tilt) for g in (math.cos, math.sin)]
    lib.arch84_net_draw(ctypes.byref(fb, 2 * guard), buf, rows, (ctypes.c_int16 * len(z))(*z), n, *v)
    assert not any(fb[:guard + 30 * W]) and not any(fb[guard + W * 220:]) and set(buf[W * rows:]) == {9}, "drew outside its place"
    return fb[guard:guard + W * H]




def slow(z, n, turn, tilt):
    """dot -> middle height of the nearest cell there (at the middle of dots, without edges)"""
    a, b = math.radians(turn), math.radians(tilt)
    ct, st, cl, sl = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
    best = {}

    def p(i, j):
        x, y, h = 2000 * i / (n - 1) - 1000, 2000 * j / (n - 1) - 1000, z[j * n + i]
        u, v = x * ct - y * st, x * st + y * ct
        return 160 + u * .1, 125 - (h * .7 * cl + v * sl) * .06, v * cl - h * .7 * sl
    for j in range(n - 1):
        for i in range(n - 1):
            q = [p(i, j), p(i + 1, j), p(i + 1, j + 1), p(i, j + 1)]
            for t in ((q[0], q[1], q[2]), (q[0], q[2], q[3])):
                (x0, y0, d0), (x1, y1, d1), (x2, y2, d2) = t
                det = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
                if abs(det) < 1e-6:
                    continue
                for y in range(max(30, int(min(y0, y1, y2))), min(220, int(max(y0, y1, y2)) + 2)):
                    for x in range(max(0, int(min(x0, x1, x2))), min(W, int(max(x0, x1, x2)) + 2)):
                        r = ((x - x0) * (y2 - y0) - (x2 - x0) * (y - y0)) / det
                        s = ((x1 - x0) * (y - y0) - (x - x0) * (y1 - y0)) / det
                        if r < 0 or s < 0 or r + s > 1:
                            continue
                        d = d0 + r * (d1 - d0) + s * (d2 - d0)
                        if (x, y) not in best or d < best[x, y][0]:
                            best[x, y] = d, (i, j)
    return best


def main():
    shapes = {"saddle": lambda x, y: x * x - y * y, "waves": lambda x, y: math.sin(5 * x) * math.cos(4 * y), "steep": lambda x, y: math.tanh(8 * x),
              "hill": lambda x, y: 2 * math.exp(-6 * (x * x + y * y)) - 1}
    n = 9
    with tempfile.TemporaryDirectory() as d:
        lib = library(d)
        lib.arch84_net_draw.restype = None
        for name, f in shapes.items():
            z = heights(f, n)
            worst = 0
            for turn in range(0, 360, 20):
                for tilt in (5, 30, 60, 90):
                    fb = draw(lib, z, n, turn, tilt)
                    best = slow(z, n, turn, tilt)
                    # the colour a cell has when it is alone (two colours: filled, edge)
                    own = {}
                    bad = 0
                    for (x, y), (_, (i, j)) in best.items():
                        if (i, j) not in own:
                            one = [NONE] * (n * n)
                            for k in (j * n + i, j * n + i + 1, (j + 1) * n + i, (j + 1) * n + i + 1):
                                one[k] = z[k]
                            own[i, j] = {c for c in draw(lib, one, n, turn, tilt) if c}
                        near = {fb[(y + b) * W + x + a] for a in (-1, 0, 1) for b in (-1, 0, 1) if 0 <= x + a < W and 30 <= y + b < 220}
                        bad += not near & own[i, j]             # (one dot of rounding is allowed)
                    worst = max(worst, bad / max(1, len(best)))
            print("%-7s wrong dots at worst: %.2f %%" % (name, 100 * worst))
            assert worst < .01, name
        for rows in (4, 9, 19, 190):                            # (less memory: more strips, the same picture)
            assert draw(lib, z, n, 40, 30, rows) == draw(lib, z, n, 40, 30)
        hole = heights(lambda x, y: None if x * x + y * y < .1 else 0, 21)
        assert draw(lib, hole, 21, 0, 90)[125 * W + 160] == 0
        draw(lib, [32767, -32767] * 50, 10, 45, 0)              # (heights that nobody should give)
        draw(lib, [NONE] * 100, 10, 45, 30)
        if len(sys.argv) > 1:
            from PIL import Image
            im = Image.new("RGB", (2 * W, 2 * H))
            for k, (f, turn, tilt) in enumerate(((shapes["saddle"], 30, 30), (shapes["waves"], 120, 40), (shapes["hill"], 200, 20), (shapes["steep"], 300, 60))):
                fb = draw(lib, heights(f, 21), 21, turn, tilt)
                p = Image.new("RGB", (W, H))
                p.putdata([((c >> 11) << 3, (c >> 5 & 63) << 2, (c & 31) << 3) for c in fb])
                im.paste(p, (k % 2 * W, k // 2 * H))
            im.save(sys.argv[1])
    print("PASS")


if __name__ == "__main__":
    main()
