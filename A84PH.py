# A84PH: pkginst, the second half of `pacman -S` (Arch84 module, lazily loaded). The planner (A84PX, A84PB) has made the
# list and is gone: with it in memory there was no room for the installer. The prompt runs this line by itself
# (sh.then), as often as it takes: some packages at a time, each time with fresh memory.
#   pkginst FILE... [-Su]     -Su: then the system (-Su!: --noconfirm). FILE: NAME.ar84 came with this Arch84, net:NAME.ar84
#   is downloaded first, anything else is a path. Before it =: named by the user, +: only a dependency of another one
import gc
import sys
import A84FS
from A84FS import StorageError, VFSError, dlen
from A84CD import COMMANDS
from A84PM import PkgError, psize
from A84PD import OWN, PARTS
from A84KN import together
from A84PG import KEPT, drop, full, installer, keep_in_lists, shipped, show

LIMIT = 9000        # characters of packages at a time: they are in lists until they are installed
MODULES = ("A84PH", "A84PM", "A84PD", "A84PG", "A84PI", "A84PS", "A84PR", "A84BM", "A84PN", "A84PC", "A84PL", "A84NS", "A84NT")


def light():
    # what only the planner and the network need, out of the merged program
    if getattr(sys.implementation, "name", "") != "cpython":
        m = sys.modules.get(__name__)
        for n in "install remote_rows index_data shipped_index db_reason".split(" "):
            if hasattr(m, n):
                delattr(m, n)


def path_of(a):
    return a[1:] if a[0] in "=+" else a


def called(a):
    return path_of(a).split("/")[-1].split(":")[-1].replace(".ar84", "")


def download(sh, left):
    # the next packages, while the network is loaded; the line runs again and installs them, without it. What is here
    # stays when something fails (KEPT): the next pacman finds it
    vfs = sh.vfs
    together("A84BE", 30000, "A84NS", "A84NT")
    together("A84BF", 18000, "A84BM", "A84PN", "A84PC")
    fetch = __import__("A84PN").fetch
    n = 0
    net = __import__("A84NT")
    held = net.hold(sh)
    try:
        for k in range(len(left)):
            p = path_of(left[k])
            if p[:4] != "net:" or n and (n > LIMIT // 2 or sh.pactry):
                break
            gc.collect()
            path = fetch(sh, p[4:])
            vfs._file(path).m = KEPT
            n += dlen(vfs._file(path).data)
            left[k] = left[k][:len(left[k]) - len(p)] + path
    finally:
        if held:
            net.release()


def some(sh, args, left):
    # installs as many of `args` as fit at once; `left` loses each one that is done
    vfs = sh.vfs
    n = 0
    now = []
    for a in args:
        p = path_of(a)
        if p[:4] == "net:" or p[:3] == "-Su":
            break
        n += psize(p) or (dlen(vfs._file(p).data) if vfs.isfile(p) else LIMIT)
        if now and (n > LIMIT or sh.pactry):
            break
        now.append(a)
    PARTS[:] = [x for x in OWN.split() if " " + x + " " not in A84FS.LEFT]     # (as the planner found them)
    paths = []
    came = []
    try:
        for a in now:
            p = path_of(a)
            if psize(p):
                gc.collect()
                p = shipped(sh, p)
                if p is None:
                    raise PkgError("it is not in the Archive any more")
                came.append(p)
            paths.append(p)
        light()
        gc.collect()
        installer()
        put = __import__("A84PI").install
        for k in range(len(now)):
            gc.collect()
            a = now[k]
            p = paths[k]
            sh.k.spin(("(" + str(len(args) - len(left) + 1) + "/" + str(len(args)) + ") " if len(args) > 1 else "") + "Installing " + called(a))
            meta, old = put(vfs, p, "explicit" if a[0] == "=" else "dep" if a[0] == "+" else None, p in came)
            keep_in_lists(vfs, meta)
            if p in came or vfs.isfile(p) and vfs._file(p).m == KEPT:
                drop(vfs, p)
            left.pop(0)
            sh.k.stop_spin()
            show(sh, meta, old)
            sh.flush_out()
    finally:
        sh.k.stop_spin()
        for p in came:
            drop(vfs, p)


def cmd_pkginst(sh, args):
    if sh.vfs.uid or not args:
        sh.err("pkginst: pacman -S uses this")
        return 1
    if hasattr(gc, "mem_free") and gc.mem_free() < 60000:
        from A84CD import evict
        evict(MODULES)
        t = sh.term
        if hasattr(t, "lines") and hasattr(t, "rows"):
            t.lines = t.lines[-t.rows:]
    sh.k.release_spare()
    last = sh.pactry = getattr(sh, "pactry", None)      # (file, tries) after a shortage: from then on one at a time
    left = list(args)
    root = " sudo" if sh.k.env.get("SUDO_USER") else ""     # (as in A84PX.root)
    st = 0
    net = False
    try:
        try:
            if path_of(left[0])[:4] == "net:":
                net = True
                download(sh, left)
            else:
                some(sh, args, left)
        except (PkgError, VFSError, StorageError, MemoryError) as e:
            short = isinstance(e, MemoryError) or "memory" in str(e)
            name = called(left[0])
            n = last[1] + 1 if last and last[0] == name else 1
            if short:
                sh.tight = 1            # (the prompt makes room)
                sh.pactry = name, n
            if not short or n > 2:
                sh.err("error: " + name + ": " + (str(e) + full(e) if not short else "out of memory"))
                p = path_of(left[0])
                if full(e) and sh.vfs.isfile(p) and sh.vfs._file(p).m == KEPT:
                    drop(sh.vfs, p)
                left.pop(0)
                st = 1
                if net:                 # (no cable, or cancelled: the others would end the same way)
                    left = []
        more = root + " evoker --sync" if not net and not left[1:] and (sh.vfs.isdir("/usr/lib/evoker") or sh.vfs.isfile("/var/lib/evoker")) else ""
        if left and left[0][:3] == "-Su":       # the system after the packages (A84PX.transaction)
            sh.pactry = None
            sh.then = (more + "; " if more else "") + root + " pacman -Su" + (" --noconfirm" if left[0][-1] == "!" else "")
        elif left:
            sh.then = root + " pkginst " + " ".join(left)
            if len(left) < len(args):
                sh.out(str(len(left)) + " more to go\n")
        else:
            sh.pactry = None
            if more:
                sh.then = more
        return st
    finally:
        if getattr(sys.implementation, "name", "") != "cpython":
            COMMANDS.pop("pkginst", None)
            for m in MODULES:
                sys.modules.pop(m, None)
            gc.collect()
        sh.k.hold_spare()


COMMANDS["pkginst"] = cmd_pkginst
