# A84A0: startx, the desktop (Arch84 module, lazily loaded). While a program runs, the launcher (A84A2) stays when there is
# room (loading it takes seconds); without room only this loop stays, and it comes back after. "Terminal" is the normal prompt; `exit` returns (A84EN).
import gc
import time
from A84CD import COMMANDS, roomy, unload


ROOM = 24000        # free bytes to keep the launcher while a program runs


_on = 0             # is the desktop running? (A84CD.evict)


def say(t, text):
    t.reset()
    t.lines = [text + " ..."]
    t.busy()
    t.lines = []


def pause(sh, long=False):
    # what a command said stays a moment, then it goes on by itself; an error stays until a key is pressed
    t = sh.term
    if long or sh.status not in (0, 130):
        t.lines.append("(any key: back)")
        t.busy()
        t.read_key()
        return
    t.busy()
    for i in range(30):
        if t.keys or t.ti.get_key(0) not in (0, None, 32):      # (32: the bridge's)
            break
        time.sleep(.05)
    t.keys = []


def show(sh, cmd):
    # a program with the normal screen
    t = sh.term
    t.lastkey = 0
    say(t, "opening " + cmd.split(" ")[0].strip(";"))       # (a game takes 15 seconds to load)
    try:
        sh.execute(cmd)
        sh.flush_out()
    except KeyboardInterrupt:
        sh.stopped()
    except (MemoryError, RuntimeError) as e:
        sh.trouble(e)
    sh._jump = ""
    if t.lines and t.lastkey != 45 and sh.running and not sh.then:      # (left with CLEAR: it was read)
        pause(sh, len(t.lines) > 6)     # (a program that prints a lot: it is there to be read)
    if sh.running:
        say(t, "back to the desktop")


def cmd_startx(sh, args):
    t = sh.term
    if sh._starting and hasattr(t, "td"):
        sh.then = "startx"      # `startx` in ~/.ashrc: when the system is up
        return 0
    if not hasattr(t, "td") or sh._sink is not None or sh._depth:
        sh.err("startx: needs the calculator's colour screen")
        return 1
    i = getattr(sh, "desktop", None) or 0
    sh.desktop = None
    if sh.then:                 # (pacman goes on first)
        sh.then += "; startx -k"
        return 0
    if args and t.lines:        # startx -k: back after a command
        pause(sh)
    global _on
    _on = 1
    try:
        i = loop(sh, t, i)
    finally:
        _on = 0
    t.lines = []
    t.reset()
    if sh.then:
        sh.desktop = i          # a program wants a command to run with all of the memory; then back to here
        sh.then += "; startx -k"
    elif sh.desktop is not None:
        sh.out("exit: back to the desktop\n")
    return 0


def loop(sh, t, i):
    # -> the place of the last program
    again = getattr(sh, "again", None)      # the Store, after what it wanted is done
    sh.again = None
    while sh.running and not sh.then:
        if again:
            cmd = again
            again = None
        else:
            cmd, i = roomy("A84A2").pick(sh, i)
        if cmd == "system":
            cmd = roomy("A84A2").system(sh)
            if cmd is None:
                continue
            again = "system"
            if cmd[:6] == "pacman":     # (wants the memory: after the desktop, as from the Store)
                sh.again = again
                sh.then = cmd
                break
        gc.collect()
        if hasattr(gc, "mem_free") and gc.mem_free() < ROOM:
            unload("", "A84A2")
        t.mod = ""
        t.up = False
        if cmd == "terminal":
            sh.desktop = i
            break
        if cmd is None:
            break
        show(sh, cmd)
        if sh.then and cmd == "software":
            sh.again = cmd
    return i


COMMANDS["startx"] = cmd_startx
