# A84E1: evoker - the other programs of EVOKER 2 (games, tools), started from here (Arch84 module, lazily loaded). Only with
# the flash build (time.apps, native/mpflash/port/arch84_evapp.c). A program that crashes takes Arch84 along: save first.
from A84CD import COMMANDS, evict
from A84FS import StorageError


def key(s):
    return s.lower().replace(" ", "")


def lend(sh, apps, i, name):
    # it does not fit beside us: Arch84 saves and ends, the program gets all the memory, then Arch84 starts again
    try:
        apps(i, 1)
    except (MemoryError, TypeError):    # (TypeError: an interpreter from before this)
        sh.err("evoker: " + name + " needs more memory than there is")
        return 1
    if sh._depth and not sh._starting and not sh.then:
        apps(-1, 1)
        sh.then = "evoker " + name      # (a script cannot end Arch84, like that of the package doom: from the prompt, right after it)
        return 0
    done = False
    try:
        if sh.ask(name + " needs all the memory: Arch84 closes and starts again afterwards. Go on? [Y/n] ") in ("", "y", "Y", "yes"):
            done = sh.shutdown("reboot")
    finally:
        if not done:
            apps(-1, 1)
    return int(not done)


def cmd_evoker(sh, args):
    import time
    if args and args[0][:1] == "-" and args != ["--sync"]:
        sh.err("usage: evoker [list | NAME]")
        return 2
    if args == ["--sync"]:              # (pkginst and pacman -R, when a package with a program of EVOKER came or went)
        return __import__("A84EP").sync(sh)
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
        return lend(sh, apps, i, " ".join(args))
    except ValueError as e:
        sh.err("evoker: " + " ".join(args) + ": " + str(e))
    finally:
        if hasattr(sh.term, "td"):
            sh.term.prev = []           # the screen is empty now
            sh.term.col = sh.term.vis = None
    return 1


COMMANDS["evoker"] = cmd_evoker
