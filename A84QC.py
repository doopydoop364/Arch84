# A84QC: chip8 - plays CHIP-8 games (Arch84 module, lazily loaded). The machine is C: ti_graphics.chip8 (native/mpflash/port/arch84_chip8.c),
# only in the native build. A game is a text of hex digits; # begins a remark (tools/c8asm.py makes them).
from A84CD import COMMANDS
USAGE = "usage: chip8 [-l | [-m] [-s STEPS] [GAME]]"
GAMES = "/usr/share/chip8"
SIZE = 4672             # of the machine, with its 4 KB
WHY = ("", "", "an instruction that does not exist", "calls too deep")


def program(text):
    # hex digits -> the machine before its start, or None
    h = "".join([ln.split("#")[0].strip() for ln in text.split("\n")]).replace(" ", "")
    if not h or len(h) & 1 or len(h) > 7168:
        return None
    b = bytearray(SIZE)
    try:
        for i in range(0, len(h), 2):
            b[512 + i // 2] = int(h[i:i + 2], 16)
    except ValueError:
        return None
    return b


def play(sh, chip8, b, steps, name):
    # -> why it ended (0: CLEAR)
    from time import sleep
    from A84FS import ms_since, now_ms
    t = sh.term
    td = t.td
    bar = getattr(t.ti, "bar", None)
    if bar:
        bar(name)
    td.set_color(0, 0, 0)
    td.fill_rect(0, 0, 320, 210)
    td.set_color(125, 125, 125)
    td.draw_text(0, 208, "CLEAR ends")
    t0, done, why = now_ms(), 0, 0
    while not why and t.ti.get_key(0) != 45:
        n = ms_since(t0) * 60 // 1000 - done
        if n < 1:
            sleep(.004)
            continue
        done += n
        why = chip8(b, steps, min(n, 6))        # (after a pause it does not catch up)
        if done > 3600:
            t0, done = now_ms(), 0
    if why:
        td.set_color(125, 125, 125)
        td.draw_text(120, 208, "- it has ended")
        while t.ti.get_key(1) not in (45, 105):
            pass
    if bar:
        bar("ARCH84")
    t.reset()
    return why


def pick(sh, args):
    # the program on the desktop: a list of the games, and after a game the list again
    from A84TK import App
    ui = App(sh, "CHIP-8")
    if not ui.ok():
        sh.err("chip8: -l needs the screen")
        return 1
    i = 0
    while True:
        L = sorted(sh.vfs.listdir(GAMES)) if sh.vfs.isdir(GAMES) else []
        k, i = ui.choose(L, i, "ENTER plays, CLEAR ends")
        if k != "enter":
            sh.term.reset()
            return 0
        if cmd_chip8(sh, args + [GAMES + "/" + L[i]]):
            ui.msg = "It stopped: chip8 " + L[i]
        sh.term.reset()


def cmd_chip8(sh, args):
    if "-l" in args:
        return pick(sh, [a for a in args if a != "-l"])
    steps, new = 11, 0
    while args and args[0][:1] == "-":
        if args[0] == "-m":
            new = 1
        elif args[0] == "-s" and len(args) > 1 and args[1].isdigit() and 0 < int(args[1]) <= 1000:
            steps = int(args[1])
            args = args[1:]
        else:
            break
        args = args[1:]
    v = sh.vfs
    if not args:
        if not v.isdir(GAMES) or not v.listdir(GAMES):
            sh.err("chip8: no games here: pacman -S bricks")
            return 1
        sh.out("\n".join(sorted(v.listdir(GAMES))) + "\n")
        return 0
    if len(args) > 1 or args[0][:1] == "-":
        sh.err(USAGE)
        return 2
    p = sh.resolve(args[0])
    if not v.isfile(p) and "/" not in args[0]:
        p = GAMES + "/" + args[0]
    if not v.isfile(p):
        sh.err("chip8: " + args[0] + ": no such game")
        return 1
    try:
        from ti_graphics import chip8
    except ImportError:
        chip8 = None
    if not chip8 or not hasattr(sh.term, "td"):
        sh.err("chip8: only in the native build, on the calculator's screen")
        return 1
    b = program(v.read(p))
    if not b:
        sh.err("chip8: " + args[0] + ": not hex digits, or more than 3584 bytes")
        return 1
    from A84FS import now_ms
    n = now_ms() or 1
    for i in range(4):
        b[i] = n >> 8 * i & 255
    b[4] = new
    why = play(sh, chip8, b, steps, p[p.rfind("/") + 1:])
    if why > 1:
        sh.err("chip8: stopped: " + WHY[why])
        return 1
    return 0


COMMANDS["chip8"] = cmd_chip8
