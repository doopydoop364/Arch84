# A84MD: ls with options, and how dates, modes and owners are shown (Arch84 module, lazily loaded). They count
# once there are users (A84US). See Node and usual() in A84FS, and A84MO for chmod, stat ...
from A84FS import LINK, dlen, usual
from A84CD import pad, show

MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")


def attrs(path, node):
    # (mode, user number)
    m = usual(path, node.is_dir) if node.m is None else node.m
    if m == LINK:
        return 0o777, usual(path, False) // 4096
    return m % 4096, m // 4096


def user_name(sh, n):
    if n == 0:
        return "root"
    if sh.vfs.isfile("/etc/passwd"):
        for ln in sh.vfs.lines("/etc/passwd"):
            f = ln.split(":")
            if f[2:3] == [str(n)]:
                return f[0]
    return "evo" if n == 1000 else str(n)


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
    # (year, "Dec", 23, "03:54") of a node's time: minutes since 2020
    d = t // 1440
    y = 2020
    while d >= 365 + (y % 4 == 0):
        d -= 365 + (y % 4 == 0)
        y += 1
    m = 0
    while True:
        n = 28 + (y % 4 == 0) if m == 1 else 30 if m in (3, 5, 8, 10) else 31
        if d < n:
            return y, MONTHS[m], d + 1, two(t // 60 % 24) + ":" + two(t % 60)
        d -= n
        m += 1


def long_line(sh, path, node, name, wide, year, human):
    mode, user = attrs(path, node)
    n = len(node.children) if node.is_dir else dlen(node.data)
    kind = letters(mode, node.is_dir)
    if node.m == LINK:
        kind = "l" + kind[1:]
        name += " -> " + node.data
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
        return kind + " 1 " + u + " " + u + " " + pad(n, 5) + " " + (date or "Jan  1  1970") + " " + name
    # the screen has 32 columns: 23 for this, 9 for a name
    return kind + pad(n, 6) + " " + (date + "     ")[:5] + " " + name


def listing(sh, on, base, names):
    # names: [(what to show, path)]
    vfs = sh.vfs
    rows = []
    for n, p in names:
        rows.append((n, p, vfs.get(p, False)))
    if "S" in on:
        rows.sort(key=lambda r: 0 if r[2].is_dir else -dlen(r[2].data))
    elif "t" in on:
        rows.sort(key=lambda r: -r[2].t)
    if "r" in on:
        rows.reverse()
    plain = sh._sink is not None        # into a pipe or a file
    if "l" in on:
        year = when((vfs.clk or 0) // 60)[0]
        if vfs.clk is None:
            year = max([when(r[2].t)[0] for r in rows if r[2].t] or [0])
        for n, p, x in rows:
            row = long_line(sh, p, x, n + ("/" if x.is_dir and not plain else ""), plain, year, "h" in on)
            if x.is_dir and "0" not in on and not plain and hasattr(sh.term, "palette") and len(row) <= sh.term.cols:
                row = row[:-1 - len(n)] + "\x03b" + n + "/"
            sh.out(row + "\n")
    elif rows:
        out = [n + ("/" if (x.is_dir or not plain and vfs.isdir(p)) and (not plain or "F" in on or "p" in on)
                    else "@" if x.m == LINK and "F" in on else "") for n, p, x in rows]
        show(sh, out, "\n" if plain or "1" in on else "  ", "0" not in on)


def ls(sh, args):
    # every option except a plain -a (that is in A84CD)
    on = ""
    paths = []
    for a in args:
        if a[:7] == "--color":
            if a[8:] in ("never", "no", "none"):
                on += "0"
        elif a[:1] == "-" and len(a) > 1 and a != "--":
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
        node = sh.vfs.get(q, False) if p else None
        if node is not None and node.m == LINK and "l" not in on:
            node = sh.vfs.get(q) or node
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
        listing(sh, on, base, [(".", q), ("..", q.rstrip("/").rpartition("/")[0] or "/")] + names if "a" in on else names)
        if "R" in on:
            dirs = [(p.rstrip("/") + "/" + n, x) for n, x in names if sh.vfs.get(x, False).is_dir] + dirs
    return st
