# A84C3: sort wc basename dirname (Arch84 module, split from A84C2 so each lazily loaded piece
# has a small compile-time memory peak). Registers itself into COMMANDS.

from A84FS import VFSError
from A84CD import COMMANDS, pad


def numkey(s, human=False):
    # -> (whole part, the rest), and before them the size of the unit with -h: in this order they compare like numbers
    s = s.strip()
    i = 1 if s[:1] == "-" else 0
    j = i
    while j < len(s) and "0" <= s[j] <= "9":
        j += 1
    v = int(s[i:j] or "0")
    f = 0
    if s[j:j + 1] == ".":
        i = j = j + 1
        while j < len(s) and "0" <= s[j] <= "9":
            j += 1
        if j > i:
            f = float("0." + s[i:j])
    u = "KMGTPE".find(s[j:j + 1].upper() or " ") + 1 if human and (v or f) else 0
    return (-u, -v, -f) if s[:1] == "-" else (u, v, f)


def verkey(s):
    # text and numbers in turns: 1.9 before 1.10. Letters come before other characters, as in GNU sort
    out = [""]
    for c in s:
        d = "0" <= c <= "9"
        if not d and not c.isalpha():
            c = chr(ord(c) + 128) if c != "~" else "\1"
        if d == (len(out) % 2 == 1):
            out.append(0 if d else "")
        out[-1] = out[-1] * 10 + int(c) if d else out[-1] + c
    return tuple(out)


def span(line, t, n):
    # where the field starts and ends. Without -t the blanks before a field belong to it
    a = 0
    while True:
        b = a
        if t:
            b = line.find(t, a)
            if b < 0:
                b = len(line)
        else:
            while b < len(line) and line[b] in " \t":
                b += 1
            while b < len(line) and line[b] not in " \t":
                b += 1
        n -= 1
        if not n:
            return a, b
        if b >= len(line):
            return b, b
        a = b + 1 if t else b


def keyspec(s, glob):
    # "2,3nr", "1.4,1.6" -> (first field, character, last field, character, letters)
    out = []
    let = ""
    for part in s.split(","):
        while part and part[-1] in "bfhnrV":
            let += part[-1]
            part = part[:-1]
        x = part.split(".")
        out += [int(x[0]), int(x[1]) if len(x) > 1 else 0]
    if len(out) > 4 or out[0] < 1:
        raise ValueError
    return tuple((out + [0, 0])[:4]) + (let or glob,)


def key_of(line, t, spec, flip=False):
    # flip: the whole order is turned around afterwards
    f, c, l, m, let = spec
    a = span(line, t, f)[0]
    if "b" in let:
        while line[a:a + 1] in (" ", "\t"):
            a += 1
    e = len(line)
    if l:
        x = span(line, t, l)
        e = x[0] + m if m else x[1]
    line = line[a + max(c - 1, 0):e]
    if "h" in let or "n" in let:
        k = numkey(line, "h" in let)
        return k if ("r" in let) == flip else tuple([-x for x in k])
    if "f" in let:
        line = line.upper()
    return verkey(line) if "V" in let else line


def by_keys(lines, t, specs, let, stable):
    # -> [(key ..., line, place)] in order. (The sort of MicroPython is not stable and has no reverse for one key: such a key
    # becomes its place among all of them, counted down)
    cols = []
    for sp in specs:
        col = [key_of(l, t, sp) for l in lines]
        if "r" in sp[4] and "n" not in sp[4] and "h" not in sp[4]:
            rank = {}
            for k in sorted(set(col)):
                rank[k] = -len(rank)
            col = [rank[k] for k in col]
        cols.append(col)
    if not stable:
        col = lines
        if "r" in let:
            rank = {}
            for k in sorted(set(lines)):
                rank[k] = -len(rank)
            col = [rank[k] for k in lines]
        cols.append(col)
    out = [tuple([c[i] for c in cols]) + (i,) for i in range(len(lines))]
    out.sort()
    return out


def cmd_sort(sh, args):
    let = t = to = ""
    specs = []
    files = []
    args = list(args)
    while args:
        a = args.pop(0)
        if a == "--":
            files += args
            break
        if a[:1] != "-" or len(a) < 2:
            files.append(a)
            continue
        a = a[1:]
        while a:
            c = a[0]
            a = a[1:]
            if c in "kto":
                a = a or (args.pop(0) if args else "")
                if not a:
                    sh.err("sort: option requires an argument -- '" + c + "'")
                    return 2
                if c == "k":
                    specs.append(a)
                elif c == "o":
                    to = a
                else:
                    t = "\t" if a == "\\t" else a
                    if len(t) > 1:
                        sh.err("sort: multi-character tab '" + a + "'")
                        return 2
                break
            if c not in "bcfhnrsuV":
                sh.err("sort: invalid option -- '" + c + "'")
                return 2
            let += c
    if not files and sh.stdin is not None:
        files = ["-"]
    if not files:
        sh.err("usage: sort [-bcfhnrsuV] [-t C] [-k N[,M]] [-o FILE] [FILE...]")
        return 2
    lines = []
    st = 0
    for f in files:
        try:
            for line in sh.lines(f):
                lines.append(line)
        except VFSError as e:
            sh.err("sort: " + f + ": " + str(e))
            st = 2
    out = []
    if specs or "f" in let or "h" in let or "V" in let or "b" in let or "c" in let or "s" in let or "n" in let and "u" in let:
        glob = "".join([c for c in let if c in "bfhnrV"])
        a = ""
        try:
            for a in specs:
                specs[specs.index(a)] = keyspec(a, glob)
        except ValueError:
            sh.err("sort: invalid key '" + a + "'")
            return 2
        specs = specs or [(1, 0, 0, 0, glob)]
        rev = "r" in let
        for sp in specs:
            if ("r" in sp[4]) != rev and "n" not in sp[4] and "h" not in sp[4]:
                rev = None
                break
        if rev is not None and not [c for c in let if c in "suc"]:
            # all in one direction: in place, without a table (300 lines did not fit)
            lines.sort(key=lambda l: [key_of(l, t, sp, rev) for sp in specs] + [l])
            if rev:
                lines.reverse()
            out = lines
            specs = None
    if specs:
        ks = by_keys(lines, t, specs, let, "s" in let or "u" in let)
        if "c" in let:
            for i in range(len(ks)):
                if ks[i][-1] != i or i and "u" in let and ks[i][:-1] == ks[i - 1][:-1]:
                    for i in range(1, len(lines)):      # the first one that is before the line above it
                        x = by_keys(lines[i - 1:i + 1], t, specs, let, "s" in let or "u" in let)
                        if x[0][-1] or "u" in let and x[0][:-1] == x[1][:-1]:
                            break
                    sh.err("sort: " + files[0] + ":" + str(i + 1) + ": disorder: " + lines[i])
                    return 1
            return st
        last = None
        for k in ks:
            if "u" not in let or k[:-1] != last:
                out.append(lines[k[-1]])
            last = k[:-1]
    elif specs is not None:
        if "n" in let:
            # ties fall back to the whole line (like sort(1)); MicroPython's list
            # sort is not stable, so equal keys alone gave an arbitrary order
            lines.sort(key=lambda l: (numkey(l), l))
        else:
            lines.sort()
        if "r" in let:
            lines.reverse()
        for l in lines:
            if not ("u" in let and out and out[-1] == l):
                out.append(l)
    lines = None
    text = "\n".join(out) + "\n" if out else ""
    if to:
        try:
            sh.vfs.write(sh.resolve(to), text)
        except VFSError as e:
            sh.err("sort: " + to + ": " + str(e))
            return 2
    elif text:
        sh.out(text)
    return st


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
                    return 2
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

    def show(v, name):
        sh.out((str(v[0]) if len(v) == 1 else "".join([pad(n, 7) for n in v])) + name + "\n")
    for f in files:
        try:
            it = sh.lines(f)
            nchars = sh.fsize(f)
        except VFSError as e:
            sh.err("wc: " + f + ": " + str(e))
            st = 1
            continue
        nl = nw = long = 0
        for line in it:
            nl += 1
            nw += len(line.split())
            long = max(long, len(line))
        v = [{"l": nl, "w": nw, "L": long}.get(c, nchars) for c in flags]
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
    "sort": cmd_sort, "wc": cmd_wc, "basename": cmd_basename, "dirname":
    cmd_dirname,
})
