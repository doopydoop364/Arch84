# A84E1: evoker - the other programs of EVOKER 2 (games, tools), started from here (Arch84 module, lazily loaded). Only with
# the flash build (time.apps, native/mpflash/port/arch84_evapp.c). A program that crashes takes Arch84 along: save first.
from A84CD import COMMANDS, evict
from A84FS import StorageError


def key(s):
    return s.lower().replace(" ", "")


def cmd_evoker(sh, args):
    import time
    if args and args[0][:1] == "-":
        sh.err("usage: evoker [list | NAME]")
        return 2
    apps = getattr(time, "apps", None)
    if apps is None or apps() is None:
        sh.err("evoker: this needs EVOKER 2")
        return 1
    if not args or args == ["list"]:
        for t, d in apps():
            sh.out("%-15s %s\n" % (t, d))
        return 0
    name = "".join([key(a) for a in args])
    if hasattr(sh.term, "job"):
        sh.err("evoker: not in the background")
        return 1
    if name not in [key(t) for t, d in apps()]:
        sh.err("evoker: " + " ".join(args) + ": no such program (evoker list)")
        return 127
    try:
        sh.k.sync()
    except StorageError as e:
        sh.err("evoker: not started, saving failed: " + str(e))
        return 1
    import gc
    evict()
    gc.collect()
    i = [key(t) for t, d in apps()].index(name)         # (now: saving may have moved it)
    try:
        return apps(i) & 255
    except MemoryError:
        sh.err("evoker: " + " ".join(args) + " needs more memory than there is")
    except ValueError as e:
        sh.err("evoker: " + " ".join(args) + ": " + str(e))
    finally:
        if hasattr(sh.term, "td"):
            sh.term.prev = []           # the screen is empty now
            sh.term.col = sh.term.vis = None
    return 1


COMMANDS["evoker"] = cmd_evoker
