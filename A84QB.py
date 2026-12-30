# A84QB: plot3d - a surface z = f(x, y) that turns with the arrow keys (Arch84 module, lazily loaded). The algebra is that of cas
# (cas84/core.py), the drawing ti_graphics.net (native/mpflash/port/arch84_net.c): only in the native build.
from A84CD import COMMANDS
USAGE = "usage: plot3d [-n CELLS] 'x^2-y^2' [FROM TO]"
NONE = -32768


def heights(C, a, n, lo, hi):
    # n * n values over the square, None where there is none
    r = []
    e = {}
    for j in range(n):
        e["y"] = lo + (hi - lo) * j / (n - 1)
        for i in range(n):
            e["x"] = lo + (hi - lo) * i / (n - 1)
            try:
                v = C.value(a, e)
                v = v if v - v == 0 else None       # (inf, nan)
            except (ValueError, ZeroDivisionError, OverflowError):
                v = None
            r.append(v)
    return r


def limits(z, n):
    # lowest and highest to show. Next to a pole (1/x) the largest values would make all the rest flat: they are cut. There
    # the neighbours, to the sides or before and behind, are not half as large. A peak that is only narrow stays whole
    s = sorted([v for v in z if v is not None])
    if not s:
        return None
    a = s[len(s) // 4]
    b = s[len(s) * 3 // 4]
    lo, hi = s[0], s[-1]
    if b - a > 1e-4 * (hi - lo):
        for v in (lo, hi):
            i = z.index(v)
            for near in ((i - 1, i % n), (i + 1, (i + 1) % n)), ((i - n, i >= n), (i + n, i + n < n * n)):
                near = [z[k] if v > 0 else -z[k] for k, ok in near if ok and z[k] is not None]
                if near and max(near) < .55 * abs(v):
                    return max(s[0], a - 4 * (b - a)), min(s[-1], b + 4 * (b - a))
    return lo, hi


def packed(z, lo, hi):
    # -1000 to 1000 in two bytes each, as net() wants them
    b = bytearray(2 * len(z))
    for i in range(len(z)):
        v = z[i]
        if v is None:
            k = NONE
        else:
            v = min(max(v, lo), hi)
            k = int(2000 * (v - lo) / (hi - lo)) - 1000 if hi > lo else 0
        b[2 * i] = k & 255
        b[2 * i + 1] = k >> 8 & 255
    return b


def turn(sh, net, b, n, name, note):
    from math import cos, sin
    t = sh.term
    td = t.td
    key = t.ti.get_key
    bar = getattr(t.ti, "bar", None)
    a, w = 30, 30                       # degrees: round, and how far from above
    spin = False
    if bar:
        bar(name)
    td.set_color(0, 0, 0)
    td.fill_rect(0, 0, 320, 210)        # (0 is below the bar)
    td.set_color(170, 170, 170)
    td.draw_text(0, 208, note)        # (its lower edge)
    while True:
        r = a * .017453293
        s = w * .017453293
        net(b, n, int(1024 * cos(r)), int(1024 * sin(r)), int(1024 * cos(s)), int(1024 * sin(s)))
        k = key(0 if spin else 1)
        if k == 45:                     # CLEAR
            break
        if k == 105:                    # ENTER: by itself, until the next key
            spin = not spin
        elif k:
            spin = False
        if k == 24:
            a -= 10
        elif k == 26:
            a += 10
        elif k == 25:
            w = min(90, w + 10)
        elif k == 34:
            w = max(0, w - 10)
        elif spin:
            a += 3
        a %= 360
    if bar:
        bar("ARCH84")
    t.reset()


def cmd_plot3d(sh, args):
    import sys
    n = 21
    if args[:1] == ["-n"] and len(args) > 1 and args[1].isdigit():
        n = int(args[1]) + 1
        args = args[2:]
    try:
        lo, hi = [float(v) for v in args[1:]] or (-3., 3.)
    except ValueError:
        lo = hi = 0.
    if not args or lo >= hi or not 3 <= n <= 41:
        sh.err(USAGE)
        return 2
    try:
        from ti_graphics import net
        C = sh.helper("CAS84C")
    except ImportError:
        sh.err("plot3d: only in the native build")
        return 1
    if not hasattr(sh.term, "td"):
        sh.err("plot3d: needs the calculator's screen")
        return 1
    q = args[0].replace(" ", "")
    if q[:2] == "z=":
        q = q[2:]
    try:
        a = C.read(q)
        for x in C.letters(a):
            if x not in "xy":
                raise C.Bad("only x and y, not " + x)
        z = heights(C, a, n, lo, hi)
    except C.Bad as e:
        sh.err("plot3d: " + str(e))
        return 1
    except ZeroDivisionError:
        sh.err("plot3d: divide by zero")
        return 1
    finally:
        C = None
        sys.modules.pop("CAS84C", None)
    m = limits(z, n)
    if m is None:
        sh.err("plot3d: no values there")
        return 1
    turn(sh, net, packed(z, m[0], m[1]), n, "z = " + q, "z %.4g to %.4g" % m)
    return 0


COMMANDS["plot3d"] = cmd_plot3d
