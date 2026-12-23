# A84AU: awk's functions and printf (Arch84 module, loaded by A84AO when a program uses one). a_ is the running awk.
from A84FS import dpieces
from A84AO import number, tidy


def replace(a_, p, to, every, d, k):
    n = 0
    s = a_.text(d.get(k))
    x = a_.pattern(p)
    out = []
    i = at = 0
    last = False
    while at <= len(s):
        m = x.search(s, at)
        if m is None:
            break
        a, b = m[0], m[1]
        if a == b and a == i and last:      # nothing, right behind the one before
            at = a + 1
            last = False
            continue
        out.append(s[i:a])
        out.append(filled(a_, to, s[a:b], None, s))
        n += 1
        i = b
        last = b > a
        at = b if b > a else a + 1
        if not every:
            break
    if n:
        out.append(s[i:])
        d[k] = "".join(out)
    return n


def filled(a_, to, found, groups, s):
    # & in the replacement is what was found, \& a real &; groups: \1 \2 too (gensub)
    if "&" not in to and "\\" not in to:
        return to
    out = []
    i = 0
    while i < len(to):
        c = to[i]
        i += 1
        if c == "&":
            c = found
        elif c == "\\" and i < len(to):
            e = to[i]
            if e == "&" or e == "\\" and (groups or to[i + 1:i + 2] == "&"):
                c = e
                i += 1
            elif groups and "0" <= e <= "9":
                k = 2 * int(e)
                c = s[groups[k]:groups[k + 1]] if k < len(groups) and groups[k] >= 0 else ""
                i += 1
        out.append(c)
    return "".join(out)


def form(a_, f, *a):
    out = []
    i = n = 0
    while True:
        j = f.find("%", i)
        if j < 0:
            out.append(f[i:])
            return "".join(out)
        out.append(f[i:j])
        i = j + 1
        spec = "%"
        while i < len(f) and f[i] in "-+ #0123456789.*":
            if f[i] == "*":
                spec += str(int(a_.num(a[n] if n < len(a) else 0)))
                n += 1
            else:
                spec += f[i]
            i += 1
        c = f[i:i + 1]
        i += 1
        if c == "%":
            out.append("%")
            continue
        if c == "" or c not in "diouxXcsfFeEgG":
            out.append(spec + c)
            continue
        if n >= len(a):
            raise ValueError("not enough arguments for the format '" + f + "'")
        v = a[n]
        n += 1
        if c == "c":
            v = chr(int(v)) if isinstance(v, (int, float)) else a_.text(v)[:1]
            c = "s"
        elif c == "s":
            v = a_.text(v)
        else:
            v = a_.num(v)
            if c in "diouxX":
                v = int(v)
                c = "d" if c in "iu" else c
            else:
                v = float(v)
        out.append((spec + c) % (v,))


def call(a_, f, *a):
    if f == "length":
        v = a[0]
        return len(v) if isinstance(v, dict) else len(a_.text(v))
    if f == "substr":
        s = a_.text(a[0])
        i = max(int(a_.num(a[1])) - 1, 0)
        return s[i:] if len(a) < 3 else s[i:i + max(int(a_.num(a[2])), 0)]
    if f == "index":
        return a_.text(a[0]).find(a_.text(a[1])) + 1
    if f == "split":
        s = a_.text(a[0])
        p = a_.v["FS"] if len(a) < 3 else a[2]
        f = a_.split(s, p if isinstance(p, tuple) and len(a) > 2 else a_.text(p))
        a[1].clear()
        for i in range(len(f)):
            a[1][str(i + 1)] = (f[i],)
        return len(f)
    if f == "match":
        s = a_.text(a[0])
        m = a_.pattern(a_.text(a[1])).search(s)
        if len(a) > 2:
            a[2].clear()
            for i in range(0, len(m or ()), 2):
                if m[i] >= 0:
                    a[2][str(i // 2)] = (s[m[i]:m[i + 1]],)
        a_.v["RSTART"] = m[0] + 1 if m else 0
        a_.v["RLENGTH"] = m[1] - m[0] if m else -1
        return a_.v["RSTART"]
    return other(a_, f, *a)


def other(a_, f, *a):
    if f == "tolower":
        return a_.text(a[0]).lower()
    if f == "toupper":
        return a_.text(a[0]).upper()
    if f == "int":
        return int(a_.num(a[0]))
    if f == "rand":
        a_.rnd = (a_.rnd * 1103515245 + 12345) % 2147483648
        return (a_.rnd // 8) / 268435456
    if f == "srand":
        v = a_.seed
        from A84FS import now_ms
        a_.seed = a_.num(a[0]) if a else now_ms()
        a_.rnd = int(a_.seed) * 7919 % 2147483648
        return v
    if f == "system":
        return a_.sh.helper("A84AG").command(a_, a_.text(a[0]))
    if f == "close":
        return a_.sh.helper("A84AG").close(a_, a_.text(a[0]))
    if f == "fflush":
        for o in a_.outs.values():
            a_.sh.helper("A84AG").flush(a_, o)
        return 0
    if f == "gensub":
        return gensub(a_, a_.text(a[0]), a_.text(a[1]), a[2], a_.text(a[3] if len(a) > 3 else a_.r.get(0)))
    if f in ("systime", "strftime"):
        box = [""]
        w = a_.text(a[0]) if a and f == "strftime" else "%s" if f == "systime" else "%a %b %e %H:%M:%S %Z %Y"
        a_.sh.helper("A84AG").command(a_, "date '+" + w + "'", None, box)
        s = "".join(dpieces(box[0])).rstrip("\n")
        return s if f == "strftime" else number(s)
    import math
    x = a_.num(a[0])
    if f == "atan2":
        return tidy(math.atan2(x, a_.num(a[1])))
    if f == "sqrt" and x < 0 or f == "log" and x <= 0:
        return -float("inf") if x == 0 else float("nan")
    return tidy(getattr(math, f)(x))


def gensub(a_, p, to, how, s):
    w = a_.text(how)
    w = 0 if w[:1] in ("g", "G") else max(1, int(a_.num(how)))
    n = i = at = 0
    out = []
    last = False
    x = a_.pattern(p)
    while at <= len(s):
        m = x.search(s, at)
        if m is None:
            break
        if m[0] == m[1] and last and m[0] == i:
            at = m[0] + 1
            last = False
            continue
        n += 1
        out.append(s[i:m[0]])
        out.append(filled(a_, to, s[m[0]:m[1]], m, s) if w in (0, n) else s[m[0]:m[1]])
        i = m[1]
        last = m[1] > m[0]
        at = i if last else i + 1
        if n == w:
            break
    return "".join(out) + s[i:]


OWN = (globals(),)     # for A84CD.empty
