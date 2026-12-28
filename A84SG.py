# A84SG: file patterns * ? [a-z] and {a,b} {1..5} of the shell (Arch84 module, lazily loaded)
from A84FS import VFSError
from A84PE import ParseError, unmark
from A84SX import match


def alternatives(w):
    # {a,b} and {1..5}
    i = w.find("{")
    while i >= 0:
        d = 0
        cuts = [i]
        k = i
        while k < len(w):
            c = w[k]
            if c == "{":
                d += 1
            elif c == "}":
                d -= 1
                if d == 0:
                    break
            elif c == "," and d == 1:
                cuts.append(k)
            k += 1
        if d == 0:
            mid = None
            if len(cuts) > 1:
                cuts.append(k)
                mid = [w[cuts[x] + 1:cuts[x + 1]] for x in range(len(cuts) - 1)]
            else:
                mid = series(w[i + 1:k].split(".."))
            if mid is not None:
                out = []
                for m in mid:
                    out.extend(alternatives(w[:i] + m + w[k + 1:]))
                return out
        i = w.find("{", i + 1)
    return [w]


def series(p):
    if len(p) not in (2, 3) or "" in p:
        return None
    try:
        step = abs(int(p[2])) if len(p) == 3 else 1
        # two letters; anything mixed ({a..5}) is no number below and stays as typed
        chars = all([len(q) == 1 and ("a" <= q <= "z" or "A" <= q <= "Z") for q in p[:2]])
        a = ord(p[0]) if chars else int(p[0])
        b = ord(p[1]) if chars else int(p[1])
    except ValueError:
        return None
    step = step or 1
    form = "%d "
    for q in p[:2]:                             # {08..11}: a 0 in front of either end makes all as wide as the longer end
        q = q.lstrip("-")
        if q[:1] == "0" and q != "0":
            form = "%%0%dd" % max(len(p[0]), len(p[1]))
    r = range(a, b + 1, step) if a <= b else range(a, b - 1, -step)
    if len(r) > 256:
        raise ParseError("too many arguments")
    return [chr(x) if chars else form % x for x in r]


def globs(sh, w):
    # an unquoted word with * ? [ { in it -> the words it stands for (itself when no file matches)
    out = []
    for a in alternatives(w):
        if a == "" and w != "":
            continue
        got = files(sh, a) if "*" in a or "?" in a or "[" in a else None
        if got:
            out.extend(got)
        else:
            out.append(unmark(a))
    return out


def files(sh, w):
    bases = [""]
    parts = w.split("/")
    for n in range(len(parts)):
        p = parts[n]
        last = n == len(parts) - 1
        out = []
        for b in bases:
            if p == "**":                       # this folder and every one below it
                todo = [b]
                if last and b:
                    out.append(b)
                while todo:
                    q = todo.pop(0)
                    d = sh.resolve(q or ".")
                    try:
                        names = [x for x in sorted(sh.vfs.listdir(d)) if x[0] != "."]
                    except VFSError:
                        continue
                    if not last:
                        out.append(q)
                    for x in names:
                        if last:
                            out.append(q + x)
                        x = q + x + "/"
                        if sh.vfs.isdir(sh.resolve(x)) and not sh.vfs.islink(sh.resolve(x[:-1])):
                            todo.append(x)
                continue
            if p == "" or not ("*" in p or "?" in p or "[" in p):
                q = b + unmark(p)
                if (last and p != "" and not sh.vfs.exists(sh.resolve(q))):
                    continue
                out.append(q if last else q + "/")
                continue
            try:
                d = sh.resolve(b or ".")
                names = [x for x in sh.vfs.listdir(d) if match(p, x) and (x[0] != "." or p[0] == ".")]
            except VFSError:
                continue
            names.sort()
            for x in names:
                if last:
                    out.append(b + x)
                elif sh.vfs.isdir(d.rstrip("/") + "/" + x):
                    out.append(b + x + "/")
        bases = out
    return sorted(bases) if "**" in parts else bases
