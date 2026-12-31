# A84PX: the `pacman` command (Arch84 module, lazily loaded).
# Registers itself into COMMANDS.
#   pacman -U FILE...   install package files      pacman -R NAME...   remove (-Rn: also edited settings)
#   pacman -S NAME...   install from /var/cache/pacman/pkg (with dependencies)
#   pacman -Sy          rebuild the repository index   -Su  upgrade installed packages
#   pacman -Sl          list that repository   -Ss WORD  search   -Si NAME  info
#   pacman -Qu          list packages the repository has newer versions of
#   pacman -Q [NAME]    list installed    -Qi NAME info    -Ql [NAME] files
#   pacman -Qk [NAME]   verify files      -Qo PATH owner   -Qp FILE  inspect a file
import gc
import sys
import A84FS
from A84FS import StorageError, VFSError
from A84CD import BUSY, COMMANDS
from A84KN import together
together("A84B7", 21000, "A84PM", "A84PD")
from A84PM import HOMEDIR, INDEXOF, LOCK, REMOTEDB, PkgError, slot, split_dep
from A84PD import db_read, db_reason, mkdirs

USAGE = ("usage: pacman -U FILE | -R[s] NAME | -S[yu] [NAME] | -Sc[c] | -Sl|-Ss|-Si | -Q[ilkopuedt] [ARG] | -F COMMAND")


def root(sh):
    # what the prompt does later has the rights of now: with sudo they are gone by then
    return " sudo" if sh.k.env.get("SUDO_USER") else ""


def mod(name, again=True):
    # a lazily loaded helper module; collecting first gives the compiler a clean heap
    from A84CD import HELPERS, scrub
    gc.collect()
    had = list(sys.modules)
    try:
        return __import__(name)
    except BaseException as e:
        # MicroPython keeps a module whose import failed (out of memory) half-built, and
        # the helpers it had pulled in with it: later uses would hit "no attribute"
        for m in HELPERS.split(" "):
            m = "A84" + m
            if m not in had:                # (what was there is in use: a second copy would cost its room again)
                sys.modules.pop(m, None)
        sys.modules.pop(name, None)
        if not again or not isinstance(e, MemoryError):
            raise
    had = None
    scrub()             # (often there was enough, but scattered: 27 KB free, and no 768 bytes in one piece)
    return mod(name, False)


def lighten(names, module=""):
    # Functions that this command does not need, or no longer, make room for the parts that are loaded next: pacman is
    # loaded again the next time (unload_pacman). Desktop Python keeps its modules, and so what is in them
    if getattr(sys.implementation, "name", "") != "cpython":
        for m in (__name__, module):
            m = sys.modules.get(m)
            for n in names.split(" "):
                if hasattr(m, n):
                    delattr(m, n)


def net():
    # the network side in two programs instead of five: finding each one takes seconds
    together("A84BE", 30000, "A84NS", "A84NT")
    mod("A84NT")
    together("A84BF", 18000, "A84BM", "A84PN", "A84PC")
    return mod("A84PN")             # (before A84PC: inside the import of that it would be nested too deeply)


def drop_net():
    # the network code is only needed while downloading: free it before the installer loads
    # (desktop Python keeps it: reloading would only slow the tests)
    if getattr(sys.implementation, "name", "") != "cpython":
        sys.modules.pop("A84PC", None)
        sys.modules.pop("A84PN", None)
        sys.modules.pop("A84BM", None)
        if "A84NC" not in sys.modules:
            sys.modules.pop("A84NT", None)
            sys.modules.pop("A84NU", None)
            sys.modules.pop("A84NS", None)
    gc.collect()


def take_lock(vfs):
    if vfs.exists(LOCK):
        raise PkgError("unable to lock database (" + LOCK + " exists)\n"
                       "if no pacman is running, remove it: rm " + LOCK)
    mkdirs(vfs, LOCK[:LOCK.rfind("/")], [])
    vfs.write(LOCK, "pacman\n")


SURE = [False]


def agreed(sh, names, what):
    # lists the packages and asks, as pacman does; --noconfirm, input from a pipe and simple terminals: just go
    if SURE[0] or not hasattr(sh.term, "cancelled") or sh.stdin is not None:
        return True
    sh.out("Packages (" + str(len(names)) + "): " + " ".join(names) + "\n")
    a = sh.ask(":: " + what + "? [Y/n] ")
    return a is not None and a.strip().lower() in ("", "y", "yes")


def snapshot(sh, what):
    # so that `snapshot restore` can undo it. The lock must not be in it
    sh.vfs.remove(LOCK)
    try:
        mod("A84D2").auto(sh, "before pacman " + what)
    finally:
        sh.vfs.write(LOCK, "pacman\n")
        lighten("agreed snapshot")
        sys.modules.pop("A84D2", None)


def uninstall(sh, mods, rest):
    vfs = sh.vfs
    pi = mod("A84PR")
    metas = pi.removal_set(sh, rest, mods)
    if not metas:
        return 0
    if not agreed(sh, [n + "-" + metas[n]["version"] for n in metas], "Remove"):
        return 1
    snapshot(sh, "-R " + " ".join(rest))
    for n in pi.remove_order(metas):
        m = pi.remove(vfs, n, "n" not in mods, metas.pop(n))
        for w in m["notes"]:
            sh.err("warning: " + w)
        sh.out("removed " + n + " " + m["version"] + "\n")
    if vfs.isfile("/var/lib/evoker"):
        sh.then = root(sh) + " evoker --sync"       # (a program of EVOKER goes with its package)
    return 0


def refresh(sh, look):
    lighten("uninstall")
    net()
    n, why = mod("A84PC").refresh(sh)
    drop_net()
    if n is None:
        if why is not None:
            sh.err("warning: package index not downloaded: " + why + " (using the local repository)")
    else:
        sh.vfs.write(INDEXOF, A84FS.BUILD)
        sh.out("downloaded the package index (" + str(n) + " packages)\n")
    n, bad = mod("A84PV").sync(sh.vfs, look)
    if getattr(sys.implementation, "name", "") != "cpython":
        sys.modules.pop("A84PV", None)
    sh.out("synchronized " + str(n) + " packages" + (" (" + str(bad) + " skipped)" if bad else "") + "\n")


def change(sh, op, mods, rest):
    vfs = sh.vfs
    if op == "R":
        return uninstall(sh, mods, rest)
    if op == "S" and "c" in mods:
        return mod("A84PQ").clean(sh, mod, "cc" in mods)
    if op == "S" and "y" in mods:         # before the planner is loaded: downloading needs the room
        refresh(sh, "yy" in mods)
        if "u" not in mods and not rest:
            return 0
    sh.k.spin("Looking at the packages")
    if op == "S" and "u" not in mods:
        lighten("uninstall refresh")      # 3 KB that only others need: here the planner ran out
    files, asdep, named, size, down = mod("A84PB").choose(sh, op, mods, rest)
    sh.k.stop_spin()
    if files is None:
        return 0
    if down and "u" in mods and not rest and not (sh._starting or sh._depth):
        pu = mod("A84PU")
        o = pu.offer(vfs, pu.channel(vfs))
        if o and pu.newer(o[1]):
            # the new Arch84 brings its packages as programs: no need to download them by key presses
            sh.out(str(len(files)) + " packages to upgrade: they come with the new Arch84. After it: pacman -Su\n")
            return 0
    if files:
        what = "Install"
        if down:
            # measured: about 15 s for each request and 30 characters a second
            t = 15 * down + size // 30
            what = "Download " + str(size) + " characters (about " + (str(t) + " s" if t < 100 else str((t + 30) // 60) + " min") + ") and install"
        if not agreed(sh, [f.split("/")[-1].split(":")[-1].replace(".ar84", "") for f in files], what):
            return 1
        snapshot(sh, "-" + op + ("u" if "u" in mods else "") + " " + " ".join(rest))
        if op == "S" and alone(sh) and " " not in "".join(files):
            # the prompt downloads and installs them, when all of this has left the memory (A84PH)
            names = [split_dep(n)[0] for n in named]
            sh.then = root(sh) + " pkginst"
            for f in files:
                n = f.split("/")[-1].split(":")[-1]
                sh.then += " " + ("=" if n[:n.rfind("-")] in names else "+" if f in asdep else "") + (n if f[:4] == "net:" and slot(n) else f)
            for n in names:
                db_reason(vfs, n, "explicit")
            return 0
        # planning is done: its code makes room for the installer's
        sys.modules.pop("A84PB", None)
        sys.modules.pop("A84PV", None)
        if down and getattr(sys.implementation, "name", "") != "cpython":
            sys.modules.pop("A84PS", None)
        lighten("agreed take_lock refresh")
        pg = mod("A84PG")
        pg.install(sh, files, asdep, down)
        pg = None
        sys.modules.pop("A84PG", None)
    if op == "S":
        for n in named:
            db_reason(vfs, split_dep(n)[0], "explicit")      # naming a package makes it explicit
            if not files:
                sh.out(n + " is up to date\n")
    return 0 if files or "y" in mods else None      # None: nothing to do


def locked(sh, op, mods, rest):
    vfs = sh.vfs
    take_lock(vfs)
    try:
        return change(sh, op, mods, rest)
    finally:
        sh.k.stop_spin()
        pl = sys.modules.get("A84PL")
        if pl is not None and hasattr(pl, "free_modules"):    # (a module that failed to load is half-built)
            pl.free_modules()
        if vfs.isfile(LOCK):
            vfs.remove(LOCK)
        try:
            _seen[0] += "." * 18    # counts as 6 programs more: 190 names, the prompt looks at their table sooner (A84SH.run)
        except NameError:
            pass


def transaction(sh, op, mods, rest):
    if hasattr(gc, "mem_free") and gc.mem_free() < 60000:
        # the parts of this need most of the heap: whatever other commands left loaded goes first
        from A84CD import evict
        evict((__name__, "A84PX", "A84PM", "A84PD"))
        t = sh.term
        if hasattr(t, "lines") and hasattr(t, "rows"):
            t.lines = t.lines[-t.rows:]         # the scrollback can hold 4 KB
    if op == "S" and "y" not in mods and "u" not in mods and "c" not in mods and not rest:
        sh.err("error: no targets specified")
        return 1
    if op != "S" and not rest:
        sh.err("error: no targets specified")
        return 1
    st = locked(sh, op, mods, rest)
    if op == "S" and "u" in mods and not rest and not st:
        # the system after the packages (they may need this version of it, never a newer one)
        if hasattr(sh.term, "job"):
            return mod("A84PU").update(sh, SURE[0], st is None)
        if sh._starting or sh._depth:
            sh.err("error: the system can only be updated from the prompt")
            return 1
        pu = mod("A84PU")
        if getattr(sh, "then", "")[:8] == " pkginst":       # the packages are still to come
            o = pu.offer(sh.vfs, pu.channel(sh.vfs))
            if o and pu.newer(o[1]):
                sh.then += " -Su" + ("!" if SURE[0] else "")
            return 0
        pu.follow(sh, SURE[0], st is None)
        return 0
    if st is None:
        sh.out("nothing to do\n")
    return st or 0


def alone(sh):
    # can the prompt go on after this command (sh.then)? Not in a script, nor when the line has another command after it
    # (the desktop coming back does not count: it waits)
    s = getattr(sh, "line", ";")
    if s[-11:] == "; startx -k":
        s = s[:-11]
    return not (sh._depth or sh._starting or [c for c in ";|&<>$`(\n" if c in s])


def run_pacman(sh, args):
    HOMEDIR[0] = sh.k.env.get("HOME", "/home/evo")
    if not args or args[0][:1] != "-" or len(args[0]) < 2:
        sh.err(USAGE)
        return 1
    SURE[0] = "--noconfirm" in args
    args = [a for a in args if a != "--noconfirm" and a != "--needed"]      # (what is here is never installed again)
    for a in args:
        if a[:2] == "--":
            sh.err("error: unrecognized option '" + a + "'")
            return 1
    if not args:
        args = ["-"]
    op = args[0][1:2]
    mods = args[0][2:]
    rest = args[1:]
    vfs = sh.vfs
    if op != "Q":                           # (after that all of this may stay: A84PQ.stay)
        if op != "R":
            lighten("uninstall")
        if "y" not in mods:
            lighten("refresh")
        if op == "R":                       # (A84PG, the installer, takes these from here)
            lighten("net drop_net")
    try:
        for c in mods:
            if c not in {"Q": "ilkopuedtsm", "S": "yuclsi", "R": "nscd"}.get(op, ""):
                sh.err("error: invalid option '-" + c + "'")
                return 1
        if op == "Q":
            if "u" in mods:
                for n, o, v, p in mod("A84PB").upgrades(vfs):
                    sh.out(n + " " + o + " -> " + v + "\n")
                return 0
            return mod("A84PQ").query(sh, mods, rest)
        if op == "S" and ("l" in mods or "s" in mods or "i" in mods):
            return mod("A84PQ").search(sh, mod, mods, rest)
        if op == "F" and rest:
            return mod("A84YS").which(sh, rest[0])
        if op == "R" and "arch84" in rest:
            raise PkgError("arch84 is the system itself")
        if op == "U" or op == "S" or op == "R":
            if sh.vfs.uid:
                raise PkgError("you cannot perform this operation unless you are root.")
            return transaction(sh, op, mods, rest)
    except (PkgError, VFSError, StorageError) as e:
        if "memory" in str(e):
            sh.tight = 2 if len(rest) < 2 else 1    # (the prompt makes room, and tries again)
        sh.err("error: " + str(e))
        return 1
    sh.err(USAGE)
    return 1


PKG_MODULES = ("A84PX", "A84PB", "A84PV", "A84PG", "A84PD", "A84PI", "A84PR", "A84PS", "A84PQ", "A84PM", "A84PL", "A84PC", "A84PN", "A84YS", "A84BM")


def unload_pacman():
    # The package tools are about 30 KB of heap once loaded and are rarely used: on the calculator they
    # leave again when the command ends and the next pacman loads them afresh (desktop Python
    # keeps them: the tests hold references to these modules).
    if getattr(sys.implementation, "name", "") == "cpython":
        return
    COMMANDS.pop("pacman", None)
    for m in PKG_MODULES:
        sys.modules.pop(m, None)
    if "A84NC" not in sys.modules:          # (the network commands hold on to their copy of A84NT)
        sys.modules.pop("A84NT", None)
        sys.modules.pop("A84NS", None)
    gc.collect()


def cmd_pacman(sh, args):
    if "pacman" in BUSY:                    # (what it notes while it works is there once)
        sh.err("error: unable to lock database: pacman runs in the background")
        return 1
    BUSY.append("pacman")
    sh.k.release_spare()                    # the reserved block is the one contiguous piece of heap left
    try:
        return run_pacman(sh, args)
    except MemoryError:
        # each package is done or undone as a whole, so the prompt may try the same line again (A84NM.make_room)
        sh.tight = 2 if len(args) < 4 else 1
        sh.err("error: out of memory")
        return 1
    finally:
        BUSY.remove("pacman")
        unload_pacman()
        sh.k.hold_spare()


COMMANDS["pacman"] = cmd_pacman
