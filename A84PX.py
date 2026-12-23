# A84PX: the `pacman` and `makepkg` commands (Arch84 module, lazily loaded).
# Registers itself into COMMANDS.
#   pacman -U FILE...   install package files      pacman -R NAME...   remove (-Rn: also edited settings)
#   pacman -S NAME...   install from /var/cache/pacman/pkg (with dependencies)
#   pacman -Sy          rebuild the repository index   -Su  upgrade installed packages
#   pacman -Sl          list that repository   -Ss WORD  search   -Si NAME  info
#   pacman -Qu          list packages the repository has newer versions of
#   pacman -Q [NAME]    list installed    -Qi NAME info    -Ql [NAME] files
#   pacman -Qk [NAME]   verify files      -Qo PATH owner   -Qp FILE  inspect a file
#   makepkg [-d DEP]... DIR NAME VERSION [DESCRIPTION...]
import gc
import sys
from A84FS import VFSError
from A84CD import COMMANDS
from A84KN import together
together("A84B7", 38000, "A84PM", "A84PD")
from A84PM import HOMEDIR, LOCK, REPO, SYNCDB, PkgError, ok_name, split_dep
from A84PD import db_read, db_reason, mkdirs

USAGE = ("usage: pacman -U FILE | -R[s] NAME | -S[yu] [NAME] | -Sc[c] | -Sl|-Ss|-Si | -Q[ilkopuedt] [ARG] | -F COMMAND\n"
         "       makepkg [-d DEP]... DIR NAME VERSION [DESC]\n")


def show(sh, meta, old):
    for n in meta["notes"]:
        sh.err("warning: " + n)
    if old is None:
        sh.out("installed " + meta["name"] + " " + meta["version"] + " ("
               + str(len(meta["files"])) + " files)\n")
    elif old == meta["version"]:
        sh.out("reinstalled " + meta["name"] + " " + old + "\n")
    else:
        sh.out("upgraded " + meta["name"] + " " + old + " -> " + meta["version"] + "\n")


def mod(name):
    # a lazily loaded helper module; collecting first gives the compiler a clean heap
    gc.collect()
    try:
        return __import__(name)
    except BaseException:
        # MicroPython keeps a module whose import failed (out of memory) half-built, and
        # the helpers it had pulled in with it: later uses would hit "no attribute"
        from A84CD import HELPERS
        for m in HELPERS:
            sys.modules.pop(m, None)
        sys.modules.pop(name, None)
        raise


def installer():
    if getattr(gc, "mem_free", int)() > 40000:
        sys.modules.pop("A84PS", None)      # (the planner's copy: the merged program has it too)
    together("A84B6", 42000, "A84PS", "A84PI")


def keep_in_lists(vfs, meta):
    # the package's files go into calculator lists (A84BL, its database entry already did): the heap
    # keeps only a reference to each, and the text is read back when something reads the file
    for p, size, s in meta["files"]:
        vfs.externalize(p)


def drop_net():
    # the network code is only needed while downloading: free it before the installer loads
    # (desktop Python keeps it: reloading would only slow the tests)
    if getattr(sys.implementation, "name", "") != "cpython":
        sys.modules.pop("A84PN", None)
        if "A84NC" not in sys.modules:
            sys.modules.pop("A84NT", None)
    gc.collect()


def take_lock(vfs):
    if vfs.exists(LOCK):
        raise PkgError("unable to lock database (" + LOCK + " exists)\n"
                       "if no pacman is running, remove it: rm " + LOCK)
    mkdirs(vfs, LOCK[:LOCK.rfind("/")], [])
    vfs.write(LOCK, "pacman\n")


def search(sh, mods, rest):
    pb = mod("A84PB")
    newest = pb.newest
    rows = pb.repo(sh.vfs)
    rows.sort()
    if "l" in mods:
        for n, v, p, d, ds in rows:
            sh.out(n + " " + v + "\n")
        return 0
    if not rest:
        sh.err("error: no targets specified")
        return 1
    st = 0
    if "i" in mods:
        for t in rest:
            b = newest(sh.vfs, t)
            if b is None:
                sh.err("error: package '" + t + "' was not found")
                st = 1
            else:
                sh.out("Name        : " + t + "\nVersion     : " + b[0] + "\nDescription : " + b[3]
                       + "\nDepends On  : " + (" ".join(b[2]) or "None") + "\nRepository  : "
                       + (b[1].split(":")[1] if b[1][:4] == "mod:" else ("net" if b[1][:4] == "net:" else "local")) + "\n")
        return st
    w = rest[0].lower()
    for n, v, p, d, ds in rows:
        if w in n or w in ds.lower():
            sh.out(n + " " + v + "\n    " + ds + "\n")
    return 0


def clean(sh, everything):
    # the cache is the repository: -Sc drops every package file except the installed
    # versions, -Scc drops them all
    vfs = sh.vfs
    n = 0
    chars = 0
    if vfs.isdir(REPO):
        for f in list(vfs.listdir(REPO)):
            if not f.endswith(".ar84"):
                continue
            k = f.rfind("-")
            if not everything and k > 0 and ok_name(f[:k]):
                m = db_read(vfs, f[:k], False)
                if m is not None and m["version"] == f[k + 1:-5]:
                    continue
            p = REPO + "/" + f
            chars += sh.fsize(p)
            vfs.remove(p)
            n += 1
            sh.out("removed " + f + "\n")
    if vfs.isfile(SYNCDB):
        pb = mod("A84PB")
        flash = pb.flash_used(vfs)
        vfs.remove(SYNCDB)
        if flash:
            pb.sync(vfs, True)              # (the index is what remembers that there are flash repositories)
    sh.out("cache cleaned: " + str(n) + " packages, " + str(chars) + " chars\n")
    return 0


SURE = [False]


def agreed(sh, names, what):
    # lists the packages and asks, as pacman does; --noconfirm, input from a pipe and simple terminals: just go
    if SURE[0] or not hasattr(sh.term, "cancelled") or sh.stdin is not None:
        return True
    sh.out("Packages (" + str(len(names)) + "): " + " ".join(names) + "\n")
    a = sh.ask(":: " + what + "? [Y/n] ")
    return a is not None and a.strip().lower() in ("", "y", "yes")


def change(sh, op, mods, rest):
    vfs = sh.vfs
    if op == "R":
        installer()
        pi = mod("A84PI")
        metas = pi.removal_set(vfs, rest, "s" in mods)
        if not agreed(sh, [n + "-" + metas[n]["version"] for n in metas], "Remove"):
            return 1
        for n in pi.remove_order(metas):
            m = pi.remove(vfs, n, "n" not in mods)
            for w in m["notes"]:
                sh.err("warning: " + w)
            sh.out("removed " + n + " " + m["version"] + "\n")
        return 0
    if op == "S" and "c" in mods:
        return clean(sh, "cc" in mods)
    if op == "S" and "y" in mods:         # before the planner is loaded: downloading needs the room
        n, why = mod("A84PN").refresh(sh)
        drop_net()
        if n is None:
            if why is not None:
                sh.err("warning: package index not downloaded: " + why + " (using the local repository)")
        else:
            sh.out("downloaded the package index (" + str(n) + " packages)\n")
    pb = mod("A84PB")
    plan = pb.plan
    sync = pb.sync
    upgrades = pb.upgrades
    safe = pb.safe
    files = []
    named = []
    asdep = []
    if op == "U":
        for a in rest:
            files.append(sh.resolve(a))
    else:
        if "y" in mods:
            rows, bad = sync(vfs, "yy" in mods)
            sh.out("synchronized " + str(len(rows)) + " packages" + (" (" + str(bad) + " skipped)" if bad else "") + "\n")
        if "u" in mods:
            for n, o, v, p in upgrades(vfs):
                plan(vfs, n + "=" + v, files, [], 0, asdep)
        for n in rest:
            if n == "arch84":
                raise PkgError("arch84 is the system: pacman -Syu")
            group = pb.members(vfs, n) if pb.newest(vfs, split_dep(n)[0]) is None else ()
            for x in group or (n,):
                plan(vfs, x, files, [], 0, asdep)
            named += group or (n,)
    if files:
        safe(vfs, files)
    plan = sync = upgrades = safe = pb = None
    if files:
        size = down = 0
        for f in files:
            if f[:4] == "net:":
                down += 1
                for r in mod("A84PD").remote_rows(vfs):
                    if r[2] == f[4:]:
                        size += int(r[3])
        what = "Install"
        if down:
            # measured: about 15 s for each request and 30 characters a second
            t = 15 * down + size // 30
            what = "Download " + str(size) + " characters (about " + (str(t) + " s" if t < 100 else str((t + 30) // 60) + " min") + ") and install"
        if not agreed(sh, [f.split("/")[-1].split(":")[-1].replace(".ar84", "") for f in files], what):
            return 1
    if files:
        # planning is done: its code makes room for the installer's
        sys.modules.pop("A84PB", None)
        sh.k.release_spare()                # the reserved block is the one contiguous piece of heap left
        installer()
        install = mod("A84PI").install
    try:
        # download first, while the network code is loaded, then drop it: the installer needs the room
        paths = []
        for f in files:
            if f[:4] == "net:":
                gc.collect()
                paths.append(mod("A84PN").fetch(sh, f[4:]))
            else:
                paths.append(f)
        drop_net()
        for k in range(len(files)):
            gc.collect()
            meta, old = install(vfs, paths[k], "dep" if files[k] in asdep else None)
            keep_in_lists(vfs, meta)
            if files[k][:4] == "net:":
                vfs.remove(paths[k])            # the mirror has it again: no cached copy needed
            show(sh, meta, old)
    finally:
        if files:
            sh.k.hold_spare()
    if op == "S":
        for n in named:
            db_reason(vfs, split_dep(n)[0], "explicit")      # naming a package makes it explicit
    if not files and "y" not in mods:
        sh.out("nothing to do\n")
    return 0


def run_pacman(sh, args):
    HOMEDIR[0] = sh.k.env.get("HOME", "/home/evo")
    if not args or args[0][:1] != "-" or len(args[0]) < 2:
        sh.err(USAGE.rstrip())
        return 1
    SURE[0] = "--noconfirm" in args
    args = [a for a in args if a != "--noconfirm"]
    if not args:
        args = ["-"]
    op = args[0][1:2]
    mods = args[0][2:]
    rest = args[1:]
    vfs = sh.vfs
    try:
        if op == "Q":
            if "u" in mods:
                for n, o, v, p in mod("A84PB").upgrades(vfs):
                    sh.out(n + " " + o + " -> " + v + "\n")
                return 0
            return mod("A84PQ").query(sh, mods, rest)
        if op == "S" and ("l" in mods or "s" in mods or "i" in mods):
            return search(sh, mods, rest)
        if op == "F" and rest:
            # which package has this command?
            st = 1
            for r in mod("A84PD").remote_rows(vfs):
                if rest[0] in r[9].split(" "):
                    sh.out(r[0] + " " + r[1] + "\n    /usr/bin/" + rest[0] + "\n")
                    st = 0
            return st
        if op == "R" and "arch84" in rest:
            raise PkgError("arch84 is the system itself")
        if op == "U" or op == "S" or op == "R":
            if op == "S" and "y" not in mods and "u" not in mods and "c" not in mods and not rest:
                sh.err("error: no targets specified")
                return 1
            if op != "S" and not rest:
                sh.err("error: no targets specified")
                return 1
            take_lock(vfs)
            try:
                return change(sh, op, mods, rest)
            finally:
                pl = sys.modules.get("A84PL")
                if pl is not None and hasattr(pl, "free_modules"):    # (a module that failed to load is half-built)
                    pl.free_modules()
                if vfs.isfile(LOCK):
                    vfs.remove(LOCK)
    except PkgError as e:
        sh.err("error: " + str(e))
        return 1
    except VFSError as e:
        sh.err("error: " + str(e))
        return 1
    sh.err(USAGE.rstrip())
    return 1


def run_makepkg(sh, args):
    deps = []
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "-d" and i + 1 < len(args):
            deps.append(args[i + 1])
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if len(rest) < 3:
        sh.err("usage: makepkg [-d DEP]... DIR NAME VERSION [DESCRIPTION...]")
        return 1
    try:
        out, nf, nb = mod("A84PB").build(sh.vfs, sh.resolve(rest[0]), rest[1], rest[2], " ".join(rest[3:]), deps)
    except (PkgError, VFSError) as e:
        sh.err("makepkg: " + str(e))
        return 1
    sh.out("built " + out + " (" + str(nf) + " files, " + str(nb) + " chars)\n")
    return 0


PKG_MODULES = ("A84PX", "A84PB", "A84PD", "A84PI", "A84PS", "A84PQ", "A84PM", "A84PL", "A84PN", "A84BM")


def unload_pacman():
    # The package tools are about 30 KB of heap once loaded and are rarely used: on the calculator they
    # leave again when the command ends and the next pacman/makepkg loads them afresh (desktop Python
    # keeps them: the tests hold references to these modules).
    if getattr(sys.implementation, "name", "") == "cpython":
        return
    COMMANDS.pop("pacman", None)
    COMMANDS.pop("makepkg", None)
    for m in PKG_MODULES:
        sys.modules.pop(m, None)
    if "A84NC" not in sys.modules:          # (the network commands hold on to their copy of A84NT)
        sys.modules.pop("A84NT", None)
    gc.collect()


def cmd_pacman(sh, args):
    try:
        return run_pacman(sh, args)
    finally:
        unload_pacman()


def cmd_makepkg(sh, args):
    try:
        return run_makepkg(sh, args)
    finally:
        unload_pacman()


COMMANDS["pacman"] = cmd_pacman
COMMANDS["makepkg"] = cmd_makepkg
