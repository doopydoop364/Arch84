# A84XS: startx, the desktop (Arch84 module, lazily loaded). Only this loop stays in memory while a program runs:
# the launcher (A84XD) goes before and comes back after. "Terminal" is the normal prompt; `exit` returns (A84EN).
import gc
import sys
from A84CD import COMMANDS, roomy


def show(sh, cmd):
    # a program with the normal screen; what it printed stays until a key is pressed
    t = sh.term
    t.lines = []
    t.reset()
    try:
        sh.execute(cmd)
        sh.flush_out()
    except KeyboardInterrupt:
        sh.stopped()
    except (MemoryError, RuntimeError) as e:
        sh.trouble(e)
    sh._jump = ""
    if t.lines and sh.running:
        t.busy()
        t.read_key()


def cmd_startx(sh, args):
    t = sh.term
    if not hasattr(t, "td") or sh._sink is not None or sh._depth:
        sh.err("startx: needs the calculator's colour screen")
        return 1
    i = getattr(sh, "desktop", None) or 0
    sh.desktop = None
    while sh.running:
        pick = roomy("A84XD").pick
        cmd, i = pick(sh, i)
        pick = None
        if getattr(sys.implementation, "name", "") != "cpython":
            sys.modules.pop("A84XD", None)
        gc.collect()
        t.mod = ""
        t.up = False
        if cmd == "terminal":
            sh.desktop = i
            break
        if cmd is None:
            break
        show(sh, cmd)
    t.lines = []
    t.reset()
    if sh.desktop is not None:
        sh.out("exit: back to the desktop\n")
    return 0


COMMANDS["startx"] = cmd_startx
