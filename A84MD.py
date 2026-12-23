# A84MD: dates, modes and owners (Arch84 module, lazily loaded): ls with options, stat, chmod, chown.
# They are kept and shown, nothing is forbidden by them yet. See Node and usual() in A84FS.
from A84FS import VFSError, usual
from A84C5 import MONTHS, civil_from_days
from A84CD import COMMANDS, fail, pad

DAY0 = 18262            # 2020-01-01, in days since 1970


def attrs(path, node):
    # (mode, user number)
    m = usual(path, node.is_dir) if node.m is None else node.m
    return m % 4096, m // 4096


def set_attrs(vfs, path, node, mode, user):
    parent, name = vfs._parent(path)
    vfs._record(parent, name)
    m = mode + 4096 * user
    if m != usual(path, node.is_dir):
        node.m = m
    elif node.m is not None:
        del node.m
    vfs.dirty = True


def user_name(sh, n):
    return "root" if n == 0 else sh.k.env.get("USER", "evo") if n == 1000 else str(n)


def user_number(sh, s):
    if s == "root":
        return 0
    if s == sh.k.env.get("USER", "evo") or s == "evo":
        return 1000
    return int(s) if s.isdigit() and int(s) < 60000 else None


def letters(mode, is_dir):
    out = "d" if is_dir else "-"
    for i in range(9):
        out += "rwx"[i % 3] if mode & (256 >> i) else "-"
    if mode & 512:
        out = out[:9] + ("t" if mode & 1 else "T")
    return out


def two(n):
    return ("0" + str(n))[-2:]


def when(t):
    # (year, "Dec", 23, "03:54") of a node's time
    y, m, d = civil_from_days(DAY0 + t // 1440)
    return y, MONTHS[m - 1], d, two(t // 60 % 24) + ":" + two(t % 60)


def long_line(sh, path, node, name, wide, year, human):
    mode, user = attrs(path, node)
    n = len(node.children) if node.is_dir else sh.vfs.size(path)
    if human and n >= 1000:
        n = str(n // 1024) + "K" if n >= 10240 else str(n // 1024) + "." + str(n % 1024 * 10 // 1024) + "K"
    date = ""
    if node.t:
        y, m, d, h = when(node.t)
        date = m + pad(d, 3 if wide else 2)
        if wide:
            date += " " + (h if y == year else " " + str(y))
        elif y != year:
            date = " " + str(y)
    u = user_name(sh, user)
    if wide:
        # as everywhere else, for programs that read it
        return letters(mode, node.is_dir) + " 1 " + u + " " + u + " " + pad(n, 5) + " " + (date or "Jan  1  1970") + " " + name
    # the screen has 32 columns: 23 for this, 9 for a name
    return letters(mode, node.is_dir) + pad(n, 6) + " " + (date + "     ")[:5] + " " + name


def listing(sh, on, base, names):
    # names: [(what to show, path)]
    vfs = sh.vfs
    rows = []
    for n, p in names:
        rows.append((n, p, vfs.get(p)))
    if "S" in on:
        rows.sort(key=lambda r: 0 if r[2].is_dir else -vfs.size(r[1]))
    elif "t" in on:
        rows.sort(key=lambda r: -r[2].t)
    if "r" in on:
        rows.reverse()
    plain = sh._sink is not None        # into a pipe or a file
    if "l" in on:
        year = civil_from_days(DAY0 + (vfs.clk or 0) // 86400)[0]
        if vfs.clk is None:
            year = max([when(r[2].t)[0] for r in rows if r[2].t] or [0])
        for n, p, x in rows:
            sh.out(long_line(sh, p, x, n + ("/" if x.is_dir and not plain else ""), plain, year, "h" in on) + "\n")
    elif rows:
        out = [n + ("/" if x.is_dir and (not plain or "F" in on or "p" in on) else "") for n, p, x in rows]
        sh.out(("\n" if plain or "1" in on else "  ").join(out) + "\n")


def ls(sh, args):
    # every option except a plain -a (that is in A84CD)
    on = ""
    paths = []
    for a in args:
        if a[:1] == "-" and len(a) > 1 and a != "--":
            for c in a[1:]:
                if c not in "aAlhtSr1dRFp":
                    sh.err("ls: invalid option -- '" + c + "'")
                    return 2
                on += c
        elif a != "--":
            paths.append(a)
    st = 0
    files = []
    dirs = []
    for p in paths or ["."]:
        q = sh.resolve(p)
        node = sh.vfs.get(q)
        if node is None:
            sh.err("ls: cannot access '" + p + "': No such file or directory")
            st = 2
        elif node.is_dir and "d" not in on:
            dirs.append((p, q))
        else:
            files.append((p, q))
    if files:
        listing(sh, on, "", files)
    many = len(dirs) > 1 or files or "R" in on
    while dirs:
        p, q = dirs.pop(0)
        if many:
            sh.out(p + ":\n")
        base = q.rstrip("/") + "/"
        names = [(n, base + n) for n in sh.vfs.listdir(q) if n[:1] != "." or "a" in on or "A" in on]
        listing(sh, on, base, names)
        if "R" in on:
            dirs = [(p.rstrip("/") + "/" + n, x) for n, x in names if sh.vfs.isdir(x)] + dirs
    return st


def cmd_stat(sh, args):
    st = 0
    for a in args:
        path = sh.resolve(a)
        node = sh.vfs.get(path)
        if node is None:
            sh.err("stat: cannot stat '" + a + "': No such file or directory")
            st = 1
            continue
        mode, user = attrs(path, node)
        kind = "directory" if node.is_dir else "regular file"
        size = 0 if node.is_dir else sh.vfs.size(path)
        if not node.is_dir and not size:
            kind = "regular empty file"
        sh.out("  File: " + a + "\n  Size: " + str(size) + "  " + kind + "\nAccess: (" + oct(mode + 4096)[3:]
               + "/" + letters(mode, node.is_dir) + ")\n   Uid: " + str(user) + " (" + user_name(sh, user) + ")\n")
        ids = getattr(node.data, "ids", None)
        if ids is not None:
            sh.out(" Lists: " + str(len(ids)) + " (from X" + ("000" + str(ids[0]))[-4:] + ")\n")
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
        if todo[0][1] is None:
            sh.err(cmd + ": cannot access '" + a + "': No such file or directory")
            st = 1
            continue
        while todo:
            p, n = todo.pop()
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


COMMANDS.update({"stat": cmd_stat, "chmod": cmd_chmod, "chown": cmd_chown})
