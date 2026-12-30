# A84GP: grep egrep fgrep (Arch84 module, lazily loaded). Registers itself into COMMANDS.
# Plain text is searched directly; patterns with special characters go through A84RE.
from A84FS import VFSError
from A84CD import COMMANDS

FLAGS = "ivncrRlLowxqhHsEFG"


def walk_files(sh, paths, inc=(), exc=()):
    # grep -r: every file under the given paths (directories expand, in name order); --include, --exclude: name patterns
    if inc or exc:
        match = sh.helper("A84SX").match
    out = []
    for p in paths:
        q = sh.resolve(p) if p != "-" else p
        if p != "-" and sh.vfs.isdir(q):
            stack = [(p, q)]
            while stack:
                shown, real = stack.pop()
                names = list(sh.vfs.listdir(real))
                names.sort()
                subs = []
                for n in names:
                    sub = shown.rstrip("/") + "/" + n if shown != "." else n
                    r = real.rstrip("/") + "/" + n
                    if sh.vfs.isdir(r):
                        subs.append((sub, r))
                    elif not ((inc and not [g for g in inc if match(g, n)]) or [g for g in exc if match(g, n)]):
                        out.append(sub)
                subs.reverse()
                stack += subs
        else:
            out.append(p)
    return out


def options(args):
    # -> (set of letters, values of -e -m -A -B -C, the other arguments); an error text instead of the set
    on = set()
    val = {"e": [], "f": [], "in": [], "ex": [], "m": None, "A": 0, "B": 0}
    rest = []
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a == "--":
            rest += args[i:]
            break
        if a[:7] == "--color":
            if a[7:] != "=never":
                on.add("color")
            continue
        if a[:10] in ("--include=", "--exclude="):
            val[a[2:4]].append(a[10:])
            continue
        if a[:1] != "-" or a == "-":
            rest.append(a)
            continue
        j = 1
        while j < len(a):
            c = a[j]
            j += 1
            if c in "efmABC":
                v = a[j:]
                j = len(a)
                if v == "":
                    if i >= len(args):
                        return "option requires an argument -- '" + c + "'", val, rest
                    v = args[i]
                    i += 1
                if c == "e":
                    val["e"] += v.split("\n")
                elif c == "f":
                    val["f"].append(v)
                elif not v.isdigit():
                    return v + ": invalid number", val, rest
                elif c == "C":
                    val["A"] = val["B"] = int(v)
                else:
                    val[c] = int(v)
            elif c in FLAGS:
                on.add(c)
            else:
                return "invalid option -- '" + c + "'", val, rest
    return on, val, rest


def plain(text, ere=False):
    # is it only text, so that a simple search does?
    for c in text:
        if c in "\\.[*^$" or (ere and c in "+?{}()|"):
            return False
    return True


def finder(pats, on, sh):
    # -> function (line, start) -> (start, end) of the first match or None
    fold = "i" in on
    ere = "E" in on
    word = "w" in on
    full = "x" in on
    simple = "F" in on
    if not simple:
        simple = True
        for p in pats:
            if not plain(p, ere):
                simple = False
    if simple and not word:
        if fold:
            pats = [p.lower() for p in pats]

        def find(s, start):
            if fold:
                s = s.lower()
            best = None
            for p in pats:
                if full:
                    if s == p and start == 0:
                        return (0, len(s))
                    continue
                k = s.find(p, start)
                if k >= 0 and (best is None or k < best[0] or (k == best[0] and k + len(p) > best[1])):
                    best = (k, k + len(p))
            return best
        return find
    RE = sh.helper("A84RE")
    if "F" in on:
        pats = ["".join(["\\" + c if c in "\\.[*^$" else c for c in p]) for p in pats]
        ere = False
    if full:
        pats = ["^(" + p + ")$" if ere else "^\\(" + p + "\\)$" for p in pats]
    ps = [RE.Pattern(p, ere, fold) for p in pats]
    isword = RE.isword

    def find(s, start):
        best = None
        for p in ps:
            at = start
            while at <= len(s):
                m = p.search(s, at)
                if m is None:
                    break
                a, b = m[0], m[1]
                if word and ((a > 0 and isword(s[a - 1])) or (b < len(s) and isword(s[b]))):
                    at = a + 1
                    continue
                if best is None or a < best[0] or (a == best[0] and b > best[1]):
                    best = (a, b)
                break
        return best
    return find


def scan(sh, f, name, find, on, val):
    # one file -> number of selected lines
    n = i = 0
    inv = "v" in on
    quiet = "q" in on or "l" in on or "L" in on or "c" in on
    num = "n" in on
    only = "o" in on
    before = [] if val["B"] and not only else None
    after = shown = 0
    pos = end = 0                       # characters read, and those up to the last selected line

    def show(k, line, sep):
        sh.out((name + sep if name else "") + (str(k) + sep if num else "") + line + "\n")
    for line in sh.lines(f):
        i += 1
        if val["m"] is not None and n >= val["m"] and not after:
            break
        pos += len(line) + 1
        hit = find(line, 0)
        if (hit is None) == inv and (val["m"] is None or n < val["m"]):
            n += 1
            end = pos
            if quiet:
                if "c" not in on:
                    return n
                continue
            if only:
                while hit is not None and not inv:
                    if hit[1] > hit[0]:
                        show(i, line[hit[0]:hit[1]], ":")
                    hit = find(line, max(hit[1], hit[0] + 1))
                continue
            first = i - (len(before) if before is not None else 0)
            if shown and first > shown + 1 and (val["A"] or val["B"]):
                sh.out("--\n")
            if before:
                for k in range(len(before)):
                    show(first + k, before[k], "-")
                del before[:]
            if hit is not None and "color" in on:
                t = ""                      # the matches red
                k = 0
                while hit is not None:
                    if hit[1] > hit[0]:
                        t += line[k:hit[0]] + "\x03r" + line[hit[0]:hit[1]] + "\x03w"
                        k = hit[1]
                    hit = find(line, max(hit[1], hit[0] + 1))
                line = t + line[k:]
            show(i, line, ":")
            shown = i
            after = val["A"]
        elif after and not only:
            after -= 1
            show(i, line, "-")
            shown = i
        elif before is not None and not quiet:
            before.append(line)
            if len(before) > val["B"]:
                before.pop(0)
    if f == "-" and val["m"] is not None and n >= val["m"]:
        sh.unread(end)
    return n


def grep(sh, args, extra=""):
    on, val, rest = options(args)
    if isinstance(on, str):
        sh.err("grep: " + on)
        return 2
    if extra:
        on.add(extra)
    if sh._sink is not None or not hasattr(sh.term, "palette"):
        on.discard("color")             # (only on the colour screen)
    rec = "r" in on or "R" in on
    pats = val["e"]
    for f in val["f"]:
        try:
            pats += list(sh.lines(f))
        except VFSError as e:
            sh.err("grep: " + f + ": " + str(e))
            return 2
    if not pats and not val["f"] and rest:
        pats = rest.pop(0).split("\n")
    if val["f"] and not pats and "v" not in on and "L" not in on:
        return 1                        # (an empty file: no patterns, nothing matches)
    if not pats and not val["f"] or (not rest and not rec and sh.stdin is None and not hasattr(sh.term, "cancelled")):
        sh.err("usage: grep [-EFivwxncloqrhHs] [-m N] [-A N] [-B N] [-C N] [-e] PATTERN [-f FILE] [--include=GLOB] [FILE...]")
        return 2
    try:
        find = finder(pats, on, sh)
    except MemoryError:
        raise
    except Exception as e:
        if type(e).__name__ != "PatternError":
            raise
        sh.err("grep: " + str(e))
        return 2
    files = rest or (["."] if rec else ["-"])
    many = (rec or len(files) > 1 or "H" in on) and "h" not in on
    if rec:
        files = walk_files(sh, files, val["in"], val["ex"])
    st = 1
    bad = False
    for f in files:
        name = f if f != "-" else "(standard input)"
        try:
            n = scan(sh, f, name if many else "", find, on, val)
        except VFSError as e:
            if "s" not in on:
                sh.err("grep: " + f + ": " + str(e))
            bad = True
            continue
        if n:
            st = 0
            if "q" in on:
                return 0
        if "q" not in on:
            if "l" in on or "L" in on:
                if (n > 0) == ("l" in on):
                    sh.out(name + "\n")
            elif "c" in on:
                sh.out((name + ":" if many else "") + str(n) + "\n")
    return 2 if bad else st


COMMANDS["grep"] = grep
COMMANDS["egrep"] = lambda sh, args: grep(sh, args, "E")
COMMANDS["fgrep"] = lambda sh, args: grep(sh, args, "F")
