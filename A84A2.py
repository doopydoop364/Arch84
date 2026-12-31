# A84A2: the launcher of the desktop (Arch84 module, see A84A0): a bar, and the programs as icons, 8 to a page.
# A program is a file in /usr/share/applications or ~/.local/share/applications, NAME.desktop, with Name=, Exec= and
# Icon=: a colour, then five characters for each box drawn: a colour and x y width height, 0-9 a-z, in a square of 36.
import gc
from A84FS import TI, VERSION, mono_s, ms_since, now_ms

COL = {"w": (225, 225, 225), "g": (0, 200, 0), "r": (235, 60, 60), "y": (230, 200, 0), "b": (60, 120, 235),
       "d": (125, 125, 125), "m": (200, 80, 220), "n": (0, 190, 200), "k": (35, 38, 46), "o": (245, 140, 30)}
W = 80
H = 85


def box(td, c, x, y, w, h):
    c = COL.get(c) or COL["w"]
    td.set_color(c[0], c[1], c[2])
    td.fill_rect(x, y, w, h)


def icon(td, s, x, y):
    box(td, s[:1], x, y, 44, 40)
    for i in range(1, len(s) - 4, 5):
        a = [int(c, 36) for c in s[i + 1:i + 5]]
        box(td, s[i], x + 4 + a[0], y + 2 + a[1], max(2, a[2]), max(2, a[3]))


def apps(sh):
    # [[name, command, icon]...]: Terminal first, the ones of the system last
    v = sh.vfs
    out = []
    for d in ("/usr/share/applications", sh.resolve("~/.local/share/applications")):
        if v.isdir(d):
            for f in sorted(v.listdir(d)):
                if f[-8:] == ".desktop":
                    a = [f[:-8], "", "d"]
                    for ln in v.lines(d + "/" + f):
                        k, s, t = ln.partition("=")
                        if k in ("Name", "Exec", "Icon"):
                            a[("Name", "Exec", "Icon").index(k)] = t
                    if a[1] and a[1] != "software":         # (a package once, now of the system)
                        out.append(a)
    if v.isdir("/usr/share/chip8") and v.listdir("/usr/share/chip8"):
        out.append(["CHIP-8", "chip8 -l", "ow484kw48c4w4oc4wm84kww84kwm8e4wmge4wmoe4"])
    own = [x.split("|") for x in SYSTEM.split("\n")]
    from A84SF import there
    if not (hasattr(TI, "part") and there("cas")):
        own.pop(1)
    out.append(own[1]) if len(own) > 4 else None
    return own[:1] + out + own[-3:]


SYSTEM = """Console|terminal|kg5854gac54gfg54gak54g5o54wkqb3
Algebra|cas|nw56i3w5933w8c33wbf34w8j33w5m33w5pi3yog33ywg33yqj33yuj33ysl33yqn33yun33yoq33ywq33
Store|software|bw4cskwb439wm439wb4e3ggf49gcmc3gfp63
System|system|bw45sjk78mdg9h33gde36ghb39wfo63wbre3
Quit|poweroff|rw8a3gwpa3gw8qk3w8a63wma63wh53c"""


def bar(sh, td):
    # name, time, free memory; a * when something is not saved yet
    box(td, "k", 0, 0, 320, 18)
    td.set_color(90, 150, 255)
    td.draw_text(4, 19, "Arch84")
    td.set_color(225, 225, 225)
    v = sh.vfs
    n = 0 if v.clk is None else (v.clk + mono_s()) // 60 % 1440
    if v.clk is not None:
        td.draw_text(135, 19, ("0" + str(n // 60))[-2:] + ":" + ("0" + str(n % 60))[-2:])
    gc.collect()
    m = gc.mem_free() // 1024 if hasattr(gc, "mem_free") else 0
    td.draw_text(250, 19, ("* " if v.dirty else "  ") + (str(m) + "K" if m < 10000 else str(m // 1024) + "M"))     # (7 fit; much: in a browser)
    return n


def frame(td, k, c):
    # around place k of the page
    x = k % 4 * W + 2
    y = k // 4 * H + 20
    for a in ((x, y, W - 4, 2), (x, y + H - 4, W - 4, 2), (x, y, 2, H - 2), (x + W - 6, y, 2, H - 2)):
        td.set_color(c[0], c[1], c[2])
        td.fill_rect(a[0], a[1], a[2], a[3])


def page(td, L, i):
    td.set_color(0, 0, 0)
    td.fill_rect(0, 18, 320, 222)
    p = i // 8 * 8
    for k in range(p, min(len(L), p + 8)):
        x = k % 4 * W
        y = (k - p) // 4 * H + 20
        icon(td, L[k][2], x + 18, y + 8)
        n = L[k][0][:7]
        td.set_color(225, 225, 225)
        td.draw_text(x + 40 - 5 * len(n), y + 72, n)
    td.set_color(125, 125, 125)
    td.draw_text(4, 209, "ENTER open  CLEAR leave" + ("  " + str(i // 8 + 1) + "/" + str((len(L) + 7) // 8) if len(L) > 8 else ""))


def wait(sh, td, n):
    # the next key; the clock goes on for two minutes (after that the calculator may sleep)
    t = sh.term
    t0 = now_ms()
    while sh.vfs.clk is not None and not t.keys and t0 is not None and ms_since(t0) < 120000:
        k = t.ti.get_key(0)
        if k:
            t.keys.append(k)
        elif (sh.vfs.clk + mono_s()) // 60 % 1440 != n:
            n = bar(sh, td)
    return t.read_key(), n


def meter(td, y, name, part, all, text):
    # a name, what there is to say, and below it a bar: green, yellow from 3/4 on, red from 9/10
    td.set_color(125, 125, 125)
    td.draw_text(10, y + 19, name)
    td.set_color(225, 225, 225)
    td.draw_text(100, y + 19, text)
    box(td, "k", 10, y + 20, 300, 10)
    box(td, "r" if part * 10 >= all * 9 else "y" if part * 4 >= all * 3 else "g", 10, y + 20, max(2, min(300, 300 * part // max(1, all))), 10)


def battery():
    # 0 (full) to 7, with 8 more while it is charging; None: only the flash build on a calculator knows
    if hasattr(TI, "part"):
        import ti_system
        return ti_system.bar() if hasattr(ti_system, "bar") else None


def system(sh):
    # the program "System": everything on one page, drawn here (as commands it took four programs to load)
    # -> None, or the command to run: sync, reboot, pacman -Syu
    t = sh.term
    td = t.td
    v = sh.vfs
    while True:
        t.reset()
        n = bar(sh, td)
        for y in range(12):                     # the arch
            box(td, "n", 40 - 3 * y, 24 + 4 * y, 6 * y + 4, 4)
        box(td, "k", 34, 54, 16, 18)
        for s, c, y in ((sh.k.env.get("USER", "evo") + "@" + sh.k.hostname(), "g", 22), ("Arch84 " + VERSION, "n", 40)):
            box(td, c, 86, y + 3, 4, 14)        # (box sets the colour)
            td.draw_text(96, y + 19, s[:22])
        up = (ms_since(sh.k.t0) or 0) // 60000
        td.draw_text(96, 77, "TI-84 Evo, up " + (str(up // 60) + " h " if up > 59 else "") + str(up % 60) + " min")
        free = all = 0
        if hasattr(gc, "mem_free"):
            gc.collect()
            free = gc.mem_free()
            all = free + gc.mem_alloc()
        meter(td, 82, "Memory", all - free, all, str(free // 1024) + "K of " + str(all // 1024) + "K free")
        try:
            m = sh.k.storage._meta()            # the saved copy: lists, bytes
        except Exception:
            m = None
        rows = (("Files", str(v.count()) + ("" if m is None else ", " + str(m[4]) + " bytes saved")),
                ("Apps", str(len(v.listdir("/var/lib/pacman/local")) if v.isdir("/var/lib/pacman/local") else 0) + " packages"),
                ("Saved", "no: press S" if v.dirty else "yes, everything"))
        b = battery()
        if b is not None:
            rows += ("Battery", "charging" if b > 7 else "about " + str((100, 80, 60, 40, 20, 10, 5, 0)[b]) + "%"),     # (A84D1.LEVELS)
        y = 114
        for a, b in rows:
            td.set_color(125, 125, 125)
            td.draw_text(10, y + 19, a)
            c = COL["y" if b[:2] == "no" else "w"]
            td.set_color(c[0], c[1], c[2])
            td.draw_text(100, y + 19, b)
            y += 19
        td.set_color(125, 125, 125)
        td.draw_text(4, 209, "S save  R restart  U update")
        a = t.translate(wait(sh, td, n)[0])
        if a == "clear" or a == "enter":
            return None
        a = {"s": "sync", "r": "reboot", "u": "pacman -Syu"}.get(str(a).lower())
        if a:
            return a


def pick(sh, i):
    # -> (command or None, its place)
    t = sh.term
    td = t.td
    L = apps(sh)
    i = min(i, len(L) - 1)
    t.reset()
    n = bar(sh, td)
    page(td, L, i)
    frame(td, i % 8, COL["y"])
    while True:
        k, n = wait(sh, td, n)
        a = t.translate(k)
        j = i
        if a == "clear":
            return None, i
        if a == "enter":
            return L[i][1], i
        if a == "right":
            j += 1
        elif a == "left":
            j -= 1
        elif a == "down":
            j += 4
        elif a == "up":
            j -= 4
        elif a is not None and len(a) == 1 and "1" <= a <= "8" and i // 8 * 8 + int(a) <= len(L):
            return L[i // 8 * 8 + int(a) - 1][1], i // 8 * 8 + int(a) - 1
        elif a is not None and len(a) == 1 and a.isalpha():
            for m in range(1, len(L) + 1):
                if L[(i + m) % len(L)][0][:1].lower() == a.lower():
                    j = (i + m) % len(L)
                    break
        if a == "down" and j >= len(L) and i // 4 < (len(L) - 1) // 4:
            j = len(L) - 1
        if 0 <= j < len(L) and j != i:
            if j // 8 != i // 8:
                page(td, L, j)
            else:
                frame(td, i % 8, (0, 0, 0))
            i = j
            frame(td, i % 8, COL["y"])
