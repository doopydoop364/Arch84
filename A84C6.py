# A84C6: uniq tee head tail (Arch84 module, lazily loaded; small so it compiles within the heap).
# Registers itself into COMMANDS.

from A84FS import VFSError
from A84CD import COMMANDS, ends, fail, need, pad


def cmd_uniq(sh, args):
    let = ""
    num = {}
    files = []
    args = list(args)
    while args:
        a = args.pop(0)
        if a[:1] != "-" or len(a) < 2:
            files.append(a)
            continue
        for i in range(1, len(a)):
            c = a[i]
            if c in "fsw":
                v = a[i + 1:] or (args.pop(0) if args else "")
                if not v.isdigit():
                    sh.err("uniq: -" + c + ": invalid number '" + v + "'")
                    return 2
                num[c] = int(v)
                break
            if c not in "cdui":
                sh.err("uniq: invalid option -- '" + c + "'")
                return 2
            let += c
    if not files:
        files = ["-"]
    if len(files) > 1:
        sh.err("uniq: extra operand '" + files[1] + "'")
        return 2

    def key(s):
        # what is compared
        i = 0
        for _ in range(num.get("f", 0)):
            while s[i:i + 1] in (" ", "\t"):
                i += 1
            while s[i:i + 1] not in ("", " ", "\t"):
                i += 1
        i += num.get("s", 0)
        s = s[i:i + num["w"]] if "w" in num else s[i:]
        return s.lower() if "i" in let else s

    def show():
        if n and not (n < 2 and "d" in let or n > 1 and "u" in let):
            sh.out((pad(n, 7) + " " if "c" in let else "") + prev + "\n")
    try:
        prev = last = None
        n = 0
        for line in sh.lines(files[0]):
            k = key(line)
            if n and k == last:
                n += 1
                continue
            show()
            prev = line
            last = k
            n = 1
        show()
    except VFSError as e:
        sh.err("uniq: " + files[0] + ": " + str(e))
        return 1


def cmd_tee(sh, args):
    # copies standard input to standard output and to each FILE
    app = False
    files = []
    for a in args:
        if a == "-a":
            app = True
        else:
            files.append(a)
    st = 0
    paths = []
    for f in files:
        p = sh.resolve(f)
        try:
            if app:
                sh.vfs.append(p, "")
            else:
                sh.vfs.write(p, "")
            paths.append((f, p))
        except VFSError as e:
            sh.err("tee: " + f + ": " + str(e))
            st = 1
    for line, nl in ends(sh, "-"):
        text = line + nl
        sh.out(text)
        for f, p in paths:
            try:
                sh.vfs.append(p, text)
            except VFSError as e:
                sh.err("tee: " + f + ": " + str(e))
                st = 1
    return st


def head_tail(sh, name, args):
    # -n N, -nN, -N; "-c N" characters; head -n -N: all but the last N; tail -n +N: from line N on
    w = "10"
    unit = "n"
    files = []
    args = list(args)
    many = None
    while args:
        a = args.pop(0)
        if a in ("-q", "-v"):
            many = a == "-v"                # (without the file names, or always with them)
        elif a[:2] in ("-n", "-c") and (len(a) > 2 or args):
            unit = a[1]
            w = a[2:] or args.pop(0)
        elif len(a) > 1 and a[0] == "-" and a[1:].strip("0123456789") == "":
            w = a[1:]                       # head -5
        else:
            files.append(a)
    try:
        n = int(w)
    except ValueError:
        sh.err(name + ": invalid number of " + ("lines" if unit == "n" else "bytes") + ": '" + w + "'")
        return 1
    if not files and sh.stdin is not None:
        files = ["-"]
    if not need(sh, name, files):
        return 1
    head = name == "head"
    if head and w[0] == "-" and n == 0:
        n = 1 << 29                         # -n -0, -c -0: all but the last none, so everything
    # skip: tail +N; keep: how many of the last ones are held back (printed by tail, left out by head)
    skip = max(0, n - 1) if not head and w[0] == "+" else -1
    keep = abs(n) if not head or n < 0 else 0
    st = 0
    more = ""
    for a in files:
        try:
            size = left = sh.fsize(a)
            it = sh.lines(a)                # left: below 0 after a last line without its newline (as in ends())
            if unit == "c":
                t = "".join([ln + "\n" for ln in it])[:left]
        except VFSError as e:
            st = fail(sh, name, a, e)
            continue
        if many or many is None and len(files) > 1:
            sh.out(more + "==> " + ("standard input" if a == "-" else a) + " <==\n")
            more = "\n"
        if unit == "c":
            if a == "-" and (head or n == 0 and w[0] != "+"):
                sh.unread(len(t[:n]), n >= 0)
            sh.out(t[:n] if head else t[skip if skip > 0 else 0:] if skip >= -1 and w[0] == "+" else t[-keep:] if keep else "")
            continue
        held = []
        i = 0
        if keep or skip >= 0 or n:
            for line in it:
                i += 1
                left -= len(line) + 1
                nl = "\n" if left >= 0 else ""
                if head:
                    held.append(line + nl)
                    if i > keep:
                        sh.out(held.pop(0))
                    if i == n:
                        break
                elif skip >= 0:
                    if i > skip:
                        sh.out(line + nl)
                else:
                    held.append(line)
                    if len(held) > 2 * keep + 32:
                        held = held[-keep:]      # a rolling window: tail never holds the file
        if a == "-" and (head or not i):
            sh.unread(size - max(0, left) - sum([len(x) for x in held]))
        if not head and keep and skip < 0:
            held = held[-keep:]
            while held:
                line = held.pop(0)
                sh.out(line + ("\n" if held or left >= 0 else ""))
    return st


def cmd_head(sh, args):
    return head_tail(sh, "head", args)


def cmd_tail(sh, args):
    return head_tail(sh, "tail", args)

COMMANDS.update({"uniq": cmd_uniq, "tee": cmd_tee, "head": cmd_head, "tail": cmd_tail})
