# A84MO: stat, chmod, chown, touch with options (Arch84 module, lazily loaded).
from A84FS import LINK, VFSError, dlen, usual
from A84ST import BLOCK
from A84CD import COMMANDS, fail
from A84MD import MONTHS, attrs, letters, two, user_name, when

DAY0 = 18262            # 2020-01-01, in days since 1970


def set_attrs(vfs, path, node, mode, user):
    uid = vfs.uid
    if uid and (user != attrs(path, node)[1] or uid != user):
        raise VFSError("Operation not permitted")       # chown is for root, chmod for the owner
    vfs.uid = 0
    try:
        parent, name = vfs._parent(path, True)
    finally:
        vfs.uid = uid
    vfs._record(parent, name)
    m = mode + 4096 * user
    if m != usual(path, node.is_dir):
        node.m = m
    elif node.m is not None:
        del node.m
    vfs.dirty = True


def user_number(sh, s):
    if s == "root":
        return 0
    if s == "evo":
        return 1000
    if sh.vfs.isfile("/etc/passwd"):
        for ln in sh.vfs.lines("/etc/passwd"):
            if ln.startswith(s + ":"):
                return int(ln.split(":")[2])
    return int(s) if s.isdigit() and int(s) < 60000 else None


def touch(sh, args):
    # with options (without: A84CD)
    t = None
    make = True
    files = []
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "-c":
            make = False
        elif (a == "-d" or a == "-r" or a == "-t") and i < len(args):
            v = args[i]
            i += 1
            if a == "-r":
                n = sh.vfs.get(sh.resolve(v))
                if n is None:
                    sh.err("touch: cannot access '" + v + "': No such file or directory")
                    return 1
                t = n.t
            else:
                from A84C5 import parse_stamp
                if a == "-t":               # [[CC]YY]MMDDhhmm[.ss]
                    d, _, s = v.partition(".")
                    if len(d) == 8:
                        d = str(when((sh.vfs.clk or 0) // 60)[0]) + d
                    elif len(d) == 10:
                        d = "20" + d
                    st = parse_stamp([d[:4] + "-" + d[4:6] + "-" + d[6:8], d[8:10] + ":" + d[10:] + ":" + (s or "0")]) \
                        if len(d) == 12 and d.isdigit() else None
                else:
                    st = parse_stamp((v if " " in v else v + " 00:00").split(" "))
                if st is None or st[0] < DAY0:
                    sh.err("touch: invalid date format '" + v + "'" if a == "-t" else
                           "touch: invalid date '" + v + "', use 'YYYY-MM-DD HH:MM', from 2020 on")
                    return 1
                t = (st[0] - DAY0) * 1440 + st[1] // 60
        elif a[:1] == "-":
            sh.err("touch: invalid option " + a)
            return 1
        else:
            files.append(a)
    st = 0
    for a in files:
        p = sh.resolve(a)
        if make or sh.vfs.exists(p):
            try:
                sh.vfs.touch(p)
                if t is not None and p != "/dev/null":
                    sh.vfs.get(p).t = t
            except VFSError as e:
                st = fail(sh, "touch", "cannot touch '" + a + "'", e)
    return st


def cmd_stat(sh, args):
    st = 0
    for a in args:
        path = sh.resolve(a)
        node = sh.vfs.get(path, False)
        if node is None:
            sh.err("stat: cannot stat '" + a + "': No such file or directory")
            st = 1
            continue
        mode, user = attrs(path, node)
        kind = "directory" if node.is_dir else "regular file"
        size = 0 if node.is_dir else dlen(node.data)
        if not node.is_dir and not size:
            kind = "regular empty file"
        if node.m == LINK:
            kind = "symbolic link"
            a += " -> " + node.data
        sh.out("  File: " + a + "\n  Size: " + str(size) + "  " + kind + "\nAccess: (" + oct(mode + 4096)[3:]
               + "/" + letters(mode, node.is_dir) + ")\n   Uid: " + str(user) + " (" + user_name(sh, user) + ")\n")
        ids = getattr(node.data, "ids", None)
        if ids is not None:
            sh.out(" " + BLOCK[0].upper() + BLOCK[1:] + "s: " + str(len(ids)) + " (from X" + ("000" + str(ids[0]))[-4:] + ")\n")
        if node.t:
            y, m, d, h = when(node.t)
            sh.out("Modify: " + str(y) + "-" + two(MONTHS.index(m) + 1) + "-" + two(d) + " " + h + "\n")
        else:
            sh.out("Modify: - (no clock then)\n")
    if not args:
        sh.err("stat: missing operand")
        return 1
    return st


def new_mode(spec, mode, is_dir):
    # 644, u+x, go-w, a=r, +x, u+rw,o-r ... -> mode, or None
    if spec.isdigit():
        if len(spec) > 4 or "8" in spec or "9" in spec:
            return None
        return int(spec, 8)
    for part in spec.split(","):
        i = 0
        who = 0
        while i < len(part) and part[i] in "ugoa":
            who |= {"u": 0o700, "g": 0o070, "o": 0o007, "a": 0o777}[part[i]]
            i += 1
        who = who or 0o777
        if i >= len(part) or part[i] not in "+-=":
            return None
        op = part[i]
        bits = 0
        for c in part[i + 1:]:
            if c not in "rwxXt":
                return None
            if c == "t":
                bits |= 0o1000
                who |= 0o1000
            elif c != "X" or is_dir or mode & 0o111:
                bits |= {"r": 0o444, "w": 0o222, "x": 0o111, "X": 0o111}[c]
        bits &= who
        mode = mode | bits if op == "+" else mode & ~bits if op == "-" else mode & ~who | bits
    return mode


def each(sh, cmd, args, change):
    # change(mode, user, is_dir) -> (mode, user) for every file named, and with -R for all below
    rec = args[:1] == ["-R"]
    st = 0
    for a in args[2 if rec else 1:]:
        todo = [(sh.resolve(a), sh.vfs.get(sh.resolve(a)))]
        if a == "" or todo[0][1] is None:
            sh.err(cmd + ": cannot access '" + a + "': No such file or directory")
            st = 1
            continue
        while todo:
            p, n = todo.pop()
            if n.m == LINK and p != sh.resolve(a):
                continue
            if p == "/":
                sh.err(cmd + ": changing '/': Operation not permitted")
                st = 1
            else:
                try:
                    set_attrs(sh.vfs, p, n, *change(*(attrs(p, n) + (n.is_dir,))))
                except VFSError as e:
                    st = fail(sh, cmd, "changing '" + a + "'", e)
                    continue
            if rec and n.is_dir:
                todo.extend([(p.rstrip("/") + "/" + c, n.children[c]) for c in n.children])
    return st


def operand(sh, cmd, args, what):
    # the argument after -R, or None and a message
    a = args[1:] if args[:1] == ["-R"] else args
    if len(a) < 2:
        sh.err("usage: " + cmd + " [-R] " + what + " FILE...")
        return None
    return a[0]


def cmd_chmod(sh, args):
    spec = operand(sh, "chmod", args, "MODE")
    if spec is None:
        return 1
    if new_mode(spec, 0, False) is None:
        sh.err("chmod: invalid mode: '" + spec + "'")
        return 1
    return each(sh, "chmod", args, lambda m, u, d: (new_mode(spec, m, d), u))


def cmd_chown(sh, args):
    who = operand(sh, "chown", args, "USER")
    if who is None:
        return 1
    n = user_number(sh, who.split(":")[0])
    if n is None:
        sh.err("chown: invalid user: '" + who + "'")
        return 1
    return each(sh, "chown", args, lambda m, u, d: (m, n))


def kind(vfs, p, n):
    # what is in a file, by its first piece
    if n.is_dir:
        return "directory"
    if n.m == LINK:
        return "symbolic link to " + n.data
    if not dlen(n.data):
        return "empty"
    head = ""
    for head in vfs.lines(p):
        break
    if head[:2] == "#!":
        return "C program for crun, executable" if "crun" in head else ("Python" if "python" in head else "shell") + " script, text executable"
    if head[:7] == "ARCH84-":
        return "Arch84 package or index"
    for c in head:
        if ord(c) > 126:
            return "Unicode text, UTF-8 text"
        if c < " " and c not in "\t\r\x1b":
            return "data"
    return "ASCII text"


def cmd_file(sh, args):
    if not args:
        sh.err("usage: file FILE...")
        return 1
    for f in args:
        p = sh.resolve(f)
        n = sh.vfs.get(p, False)
        sh.out(f + ": " + ("cannot open '" + f + "' (No such file or directory)" if n is None else kind(sh.vfs, p, n)) + "\n")


COMMANDS.update({"stat": cmd_stat, "file": cmd_file, "chmod": cmd_chmod, "chown": cmd_chown})
