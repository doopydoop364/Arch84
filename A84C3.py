# A84C3: wc basename dirname (Arch84 module, split from A84C2 so each lazily loaded piece
# has a small compile-time memory peak). Registers itself into COMMANDS.

from A84FS import VFSError
from A84CD import COMMANDS, pad


def cmd_wc(sh, args):
    flags = ""
    files = []
    for a in args:
        if a[:1] == "-" and len(a) > 1:
            for c in a[1:]:
                if c in "lwcmL":
                    flags += c
                else:
                    sh.err("wc: invalid option -- '" + c + "'")
                    return 1
        else:
            files.append(a)
    implicit = False
    if not files and sh.stdin is not None:
        files = ["-"]
        implicit = True
    if not files:
        sh.err("usage: wc [-lwcmL] [FILE...]")
        return 2
    flags = [c for c in "lwmcL" if c in (flags or "lwc")]
    tot = [0] * len(flags)
    st = 0
    w = 7 if "-" in files else 0            # as wide as the size of all files, like the real one
    if not w and len(files) + len(flags) > 2:
        for f in files:
            try:
                w += sh.fsize(f)
            except VFSError:
                pass
        w = len(str(w))

    def show(v, name):
        sh.out((str(v[0]) if implicit and len(v) == 1 else " ".join([pad(n, w) for n in v])) + name + "\n")
    for f in files:
        try:
            it = sh.lines(f)
            nchars = sh.fsize(f)
        except VFSError as e:
            sh.err("wc: " + f + ": " + str(e))
            st = 1
            continue
        nl = nw = long = seen = 0
        nbytes = nchars
        for line in it:
            nl += 1
            nw += len(line.split())
            long = max(long, len(line))
            seen += len(line) + 1
            if "c" in flags:
                nbytes += len(line.encode()) - len(line)
        if seen > nchars:               # -l counts the newlines, and the last line has none
            nl -= 1
        v = [{"l": nl, "w": nw, "L": long, "c": nbytes}.get(c, nchars) for c in flags]
        for k in range(len(v)):
            tot[k] = max(tot[k], v[k]) if flags[k] == "L" else tot[k] + v[k]
        show(v, "" if implicit else " " + f)        # (standard input has no name)
    if len(files) > 1:
        show(tot, " total")
    return st


def cmd_basename(sh, args):
    suf = ""
    every = False
    args = list(args)
    while args and args[0] in ("-a", "-s"):
        every = True
        if args.pop(0) == "-s" and args:
            suf = args.pop(0)
    if not args:
        sh.err("basename: missing operand")
        return 1
    if not every:
        if len(args) > 2:
            sh.err("basename: extra operand '" + args[2] + "'")
            return 1
        suf = args.pop() if len(args) > 1 else ""
    for p in args:
        q = p.rstrip("/")
        n = q[q.rfind("/") + 1:] or p[:1]
        if suf and n != suf and n.endswith(suf):
            n = n[:len(n) - len(suf)]
        sh.out(n + "\n")


def cmd_dirname(sh, args):
    if not args:
        sh.err("dirname: missing operand")
        return 1
    for p in args:
        q = p.rstrip("/")
        i = q.rfind("/")
        sh.out(((q[:i].rstrip("/") or "/") if i >= 0 else "/" if p and not q else ".") + "\n")


COMMANDS.update({
    "wc": cmd_wc, "basename": cmd_basename, "dirname":
    cmd_dirname,
})
