# A84C4: du df free mount umount uptime (Arch84 module, split from A84C2 so each lazily loaded piece
# has a small compile-time memory peak). Registers itself into COMMANDS.

from A84FS import TI, dlen, ms_since, now_ms, whole
from A84ST import BLOCK, DATA_ELEMS, ELEM_BYTES
from A84CD import COMMANDS, join, pad


def show_path(arg, root, p):
    if root == "/":
        return p
    return arg.rstrip("/") + p[len(root):]


def cmd_du(sh, args):
    let = ""
    deep = 999
    total = 0
    paths = []
    args = list(args)
    while args:
        a = args.pop(0)
        if a[:2] == "-d" and (a[2:] or args):
            try:
                deep = int(a[2:] or args.pop(0))
            except ValueError:
                sh.err("du: invalid maximum depth")
                return 1
        elif a[:1] == "-" and len(a) > 1:
            for c in a[1:]:
                if c not in "ashcb":
                    sh.err("du: invalid option -- '" + c + "'")
                    return 1
            let += a[1:]
        else:
            paths.append(a)

    def show(n, name):
        if "h" in let and n >= 1024:       # (as ls -h)
            n = str(n // 1024) + ("K" if n >= 10240 else "." + str(n % 1024 * 10 // 1024) + "K")
        sh.out(pad(n, 6) + " " + name + "\n")
    if not paths:
        paths = ["."]
    st = 0
    for arg in paths:
        root = sh.resolve(arg)
        node = sh.vfs.get(root)
        if node is None or arg == "":
            sh.err("du: cannot access '" + arg + "': No such file or directory")
            st = 1
            continue
        order = []
        stack = [root]
        while stack:
            p = stack.pop()
            order.append(p)
            if p == root and node.is_dir or sh.vfs.get(p, False).is_dir:
                for n in sh.vfs.listdir(p):
                    stack.append(join(p, n))
        sizes = {}
        for k in range(len(order) - 1, -1, -1):
            p = order[k]
            nd = sh.vfs.get(p, p == root)
            own = 0
            if not nd.is_dir:
                own = dlen(nd.data)
            sizes[p] = sizes.get(p, 0) + own
            if p != root:
                par = p[:p.rfind("/")]
                if par == "":
                    par = "/"
                sizes[par] = sizes.get(par, 0) + sizes[p]
        total += sizes[root]
        if "s" in let or not node.is_dir:
            show(sizes[root], arg)
        else:
            for k in range(len(order) - 1, -1, -1):
                p = order[k]
                if p != root and len(p[len(root.rstrip("/")):].split("/")) - 1 > deep:
                    continue
                if "a" in let or sh.vfs.get(p, p == root).is_dir:
                    show(sizes[p], show_path(arg, root, p))
    if "c" in let:
        show(total, "total")
    return st


def units(sh, cmd, args, more=""):
    # -h K with a letter, -k and -m whole ones -> [the text of a size, what else was asked]
    u = 1
    rest = []
    for a in args:
        if a[:1] != "-":
            rest.append(a)
            continue
        for c in a[1:]:
            if c in more:
                rest.append("-" + c)
            elif c in "bkmh":
                u = {"b": 1, "k": 1024, "m": 1048576, "h": 0}[c]
            else:
                sh.err(cmd + ": invalid option -- '" + c + "'")
                return None, None
    return (lambda n: str(n // u) if u else str(n) if n < 1024 else human(n)), rest


def human(n):
    n = (n * 10 + 1023) // 1024                 # (rounded up, as df does)
    return (str(n // 10) + "." + str(n % 10) if n < 100 else str((n + 9) // 10)) + "K"


def cmd_df(sh, args):
    size, files = units(sh, "df", args)
    if size is None:
        return 1
    for f in files:
        if not sh.vfs.exists(sh.resolve(f)):
            sh.err("df: " + f + ": No such file or directory")
            return 1
    sh.k.release_spare()        # same buffers as a save: use the reserved block
    try:
        raw, stored = whole("A84CY", "save").fs_measure(sh.vfs)
    finally:
        sh.k.hold_spare()
    per = DATA_ELEMS * ELEM_BYTES
    sh.out("Filesystem  " + pad("Raw", 6) + " " + pad("Stored", 6) + " "
           + pad("Blk", 3) + "\n")
    sh.out("rootfs      " + pad(size(raw), 6) + " " + pad(size(stored), 6) + " "
           + pad((stored + per - 1) // per, 3) + "\n")
    if hasattr(TI, "archive_free"):         # Arch84 in flash: what the calculator itself counts
        try:
            sh.out("Archive: " + size(TI.archive_free()) + " free\n")
        except RuntimeError:
            pass


def cmd_free(sh, args):
    size, rest = units(sh, "free", args, "l")
    if size is None:
        return 1
    try:
        import gc
        gc.collect()
        f = gc.mem_free()
        a = gc.mem_alloc()
    except (ImportError, AttributeError):
        sh.err("free: no memory information available")
        return 1
    sh.out("    " + pad("total", 8) + pad("used", 8) + pad("free", 8) + "\n")
    sh.out("Mem:" + pad(size(f + a), 8) + pad(size(a), 8) + pad(size(f), 8) + "\n")
    if "-l" in rest:
        sh.out("largest block: " + str(largest_block(f)) + "\n")


def largest_block(top):
    # biggest bytearray the heap can give right now (fragmentation shows as a small number
    # next to a large free count); found by bisection, nothing is kept
    import gc
    lo = 0
    hi = top
    while hi - lo > 64:
        mid = (lo + hi) // 2
        try:
            b = bytearray(mid)
            b = None
            lo = mid
        except MemoryError:
            hi = mid
        gc.collect()
    return lo


def cmd_mount(sh, args):
    if args:
        sh.err("mount: only listing is supported")
        return 1
    sh.out("rootfs on / type vfs (rw)\n")
    if sh.k.storage.kind == "ti-lists":
        sh.out("storage: " + BLOCK + "s (A84, S0/S1)\n")
    else:
        sh.out("storage: memory (not saved)\n")


def cmd_umount(sh, args):
    if not args:
        sh.err("umount: missing operand")
        return 1
    if args[0] == "/":
        sh.err("umount: /: target is busy")
    else:
        sh.err("umount: " + args[0] + ": not mounted")
    return 1


def hms(ms):
    s = ms // 1000
    return str(s // 3600) + ":" + ("0" + str(s // 60 % 60))[-2:] + ":" + ("0" + str(s % 60))[-2:]


def cmd_uptime(sh, args):
    up = ms_since(sh.k.t0)
    now = now_ms()
    if up is None or now is None:
        sh.err("uptime: no clock available")
        return 1
    if args and args[0] in ("-p", "--pretty"):
        m = up // 60000
        sh.out("up " + (", ".join([str(n) + " " + w + ("" if n == 1 else "s") for n, w in ((m // 1440, "day"), (m // 60 % 24, "hour"),
                                                                                       (m % 60, "minute")) if n]) or "0 minutes") + "\n")
        return 0
    if args:
        sh.err("uptime: invalid option '" + args[0] + "'")
        return 1
    sh.out("up " + hms(up) + "\n")
    sh.out("calculator ticks " + hms(now) + "\n")

COMMANDS.update({
    "du": cmd_du, "df": cmd_df, "free": cmd_free, "mount": cmd_mount,
    "umount": cmd_umount, "uptime": cmd_uptime,
})
