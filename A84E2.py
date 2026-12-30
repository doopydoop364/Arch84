# A84E2: several prompts at a time, and the cards of 2nd + mode (Arch84 module, lazily loaded). Only with the flash build:
# time.front, time.cards and time.screen (native/mpflash/port/arch84_front.c). Each prompt is a job (A84PJ) with a shell and
# a terminal of its own; the first is the main stack. The one in front runs, the others stand still where they waited.
import time
from A84CD import BUSY, COMMANDS, JOBS
from A84GX import TEXT_DY

OPEN = {}           # slot -> its shell; 0 is the first prompt
LAST = [0]          # the prompt that was in front before this one
UNIT = "session"
_on = 0             # 1: prompts are open, A84CD.evict must leave this module alone


def live():
    global _on
    n = [j.slot for j in JOBS if j.unit == UNIT and j.status is None]
    for i in list(OPEN):
        if i and i not in n:
            del OPEN[i]
    _on = 1 if n else 0
    return n


def first(main):
    OPEN.clear()
    OPEN[0] = main


def fresh(t):
    # the 2nd of 2nd + mode is used up
    t.mod = ""
    t.up = False
    while t.keys and t.keys[-1] == 21:
        t.keys.pop()


def go(sh, n, pic=None):
    # show prompt n (0: the first), and stay here until this one is in front again. sh: the one that is now
    pj = sh.helper("A84PJ")
    me = time.front()
    pic = pic or time.screen()      # (first: when there is no memory for it, nothing has happened yet)
    LAST[0] = me
    time.front(n)
    back(sh, pj, me, pic)


def back(sh, pj, me, pic):
    # in front again
    pj.ON[2] = sh.term
    sh.term.col = None              # (the colour is not what it set last)
    if time.front() == me:          # (else: 2nd + ON)
        try:
            time.screen(pic)
        except MemoryError:
            sh.term.stale = True    # (the next drawing starts anew)
    live()


def new(sh, main, pic=None):
    # another prompt -> could it be opened?
    import gc
    pj = sh.helper("A84PJ")
    who, uid, env = main.login
    me = time.front()
    pic = pic or time.screen()
    gc.collect()
    big = gc.mem_free() > 150000 if hasattr(gc, "mem_free") else True
    term = type(main.term)(main.term.ti, main.term.td)

    def run(c):
        k = c.k
        k.who = who
        k.vfs.uid = uid
        k.env.clear()
        k.env.update(env)
        k.log = term.post
        n = time.front(-1)
        OPEN[n] = c
        pj.ON[2] = term
        c.cwd = env.get("HOME", "/")
        c.run(False)

    j = pj.start(sh, run, "prompt", UNIT, term, 36 if big else 20)
    if j is None:
        return False
    if j.status is None:
        live()
        LAST[0] = me
        time.front(j.slot)
    back(sh, pj, me, pic)
    return True


def stopped():
    # the commands that stand still in the prompts behind this one: [(number of the prompt, line)] (jobs, fg)
    live()
    out = []
    for i, n in enumerate(sorted(OPEN)):
        t = getattr(OPEN[n], "line", "").strip()
        if n != time.front() and t and t.split(" ")[0] not in ("openvt", "chvt", "fg"):
            out.append((i + 1, t))
            if n == LAST[0]:
                out.insert(0, out.pop())        # (first: what `fg` alone means)
    return out


def rows(sh):
    # (what ENTER does, title, text) for each card
    out = []
    live()
    for n in sorted(OPEN):
        c = OPEN[n]
        doing = getattr(c, "line", "")
        out.append((n, "Prompt " + str(len(out) + 1), doing.strip() or "at the prompt, " + c.cwd))
    for j in JOBS:
        if j.unit is None:
            out.append((j, "Job " + str(j.n), j.show().split("] ", 1)[1]))
        elif j.unit != UNIT:
            out.append((j, "Services", "systemctl"))
    out.append(("new", "+ New prompt", ""))
    return out


def draw(td, r, at, now, msg):
    td.set_color(0, 0, 0)
    td.fill_rect(0, 0, 320, 240)
    top = max(0, at - 3)
    for i in range(top, min(len(r), top + 4)):
        y = 4 + (i - top) * 45
        sel = i == at
        td.set_color(23, 147, 209) if sel else td.set_color(48, 52, 56)
        td.fill_rect(6, y, 308, 41)
        td.set_color(255, 255, 255)
        td.draw_text(14, y + 4 - 1 + TEXT_DY, r[i][1] + ("  *" if r[i][0] is now else ""))
        td.set_color(225, 235, 240) if sel else td.set_color(160, 165, 170)
        td.draw_text(14, y + 22 - 1 + TEXT_DY, r[i][2][:29])
    td.set_color(200, 200, 120) if msg else td.set_color(130, 135, 140)
    td.draw_text(6, 186 + TEXT_DY, (msg or "enter open  del end  clear back")[:31])


def cards(main):
    # 2nd + mode: time.cards calls this in the program that is in front, with the first shell
    now = time.front()
    if not live():
        first(main)
    sh = OPEN[now]
    t = sh.term
    if not hasattr(t, "td"):
        return
    fresh(t)
    pic = time.screen()
    sure = 0
    at = [x[0] for x in rows(sh)]           # the one before, as Alt + Tab does; with one prompt: a new one
    at = at.index(LAST[0] if LAST[0] in at and LAST[0] != now else 0 if now else at[1] if len(OPEN) > 1 else "new")
    msg = "wait: " + BUSY[0] + " is busy here" if BUSY else ""
    try:
        while True:
            r = rows(sh)
            at = min(at, len(r) - 1)
            draw(t.td, r, at, now, msg)
            k = t.ti.get_key(1)
            what = r[at][0]
            if k == 45 or k == 22:
                return
            if k == 25 or k == 34:
                at = (at + (1 if k == 34 else -1)) % len(r)
                msg = ""
            elif 0 < "\x5c\x5d\x5e\x52\x53".find(chr(k)) + 1 <= len(OPEN):
                at = "\x5c\x5d\x5e\x52\x53".find(chr(k))        # 1 to 5
            elif k == 23 and what == 0:
                msg = "the first one: use exit"
            elif k == 23 and what != "new":
                if isinstance(what, int) and sure != r[at][1]:
                    sure = r[at][1]
                    msg = "del again: ends it, unsaved too"
                    continue
                msg = end(sh, now, what)
            elif k == 105:
                if what is now:
                    return
                if BUSY:
                    msg = "wait: " + BUSY[0] + " is busy here"
                elif what == "new":
                    n = len(t.lines)
                    if new(sh, main, pic):
                        pic = None
                        return
                    msg = "no room for another one"
                    del t.lines[n:]         # (what `&` would say)
                elif isinstance(what, int):
                    keep, pic = pic, None
                    go(sh, what, keep)
                    return
                else:
                    msg = "fg " + str(what.n) + " shows its output" if what.unit is None else "see systemctl"
    except MemoryError:
        pass
    finally:
        t.col = None
        if pic and time.front() == now:
            try:
                time.screen(pic)
            except MemoryError:
                t.stale = True


def end(sh, now, what):
    # DEL on a card -> what to say
    pj = sh.helper("A84PJ")
    if what is now:
        return "this one: use exit"
    if not isinstance(what, int):
        if what.unit is not None:
            return "use systemctl stop"
        pj.stop([what])
        return ""
    OPEN[what].running = False
    pj.stop([j for j in JOBS if j.unit == UNIT and j.slot == what])
    return "" if what not in live() else "it does not end"


def ready(sh, cmd):
    # may this shell do that? The first prompt is known to the cards; a command comes from it as long as it is the only one
    if not hasattr(time, "front") or not hasattr(sh.term, "td") or sh._starting:
        sh.err(cmd + ": not here")
    elif BUSY:
        sh.err(cmd + ": " + BUSY[0] + " is busy")
    else:
        if not live():
            first(sh)
        return True


def cmd_openvt(sh, args):
    if args:
        sh.err("usage: openvt")
        return 2
    return 0 if ready(sh, "openvt") and new(sh, OPEN[0]) else 1


def cmd_chvt(sh, args):
    if len(args) != 1 or not args[0].isdigit():
        sh.err("usage: chvt N")
        return 2
    if not ready(sh, "chvt"):
        return 1
    n = int(args[0])
    if not 0 < n <= len(OPEN):
        sh.err("chvt: no prompt " + args[0] + " (openvt)")
        return 1
    n = sorted(OPEN)[n - 1]
    if n != time.front():
        go(sh, n)


COMMANDS.update({"openvt": cmd_openvt, "chvt": cmd_chvt})
