# A84SD: arrays and declare (Arch84 module, lazily loaded). An array is one marked string among the variables, so what copies
# or puts back the variables (subshells, scripts, local) does the same for arrays: "\x1c" + KEY \x1e VALUE \x1d KEY ...
# (KEY "" : the next number). ATTR holds what declare said: " NAME:r NAME:iA"
from A84PE import ParseError, isname, mark
from A84CD import COMMANDS

ARR = "\x1c"
ATTR = "\x01"


def table(v):
    # -> [[key, value], ...]
    return [p.split("\x1e", 1) for p in v[1:].split("\x1d")] if len(v) > 1 else []


def pack(t):
    return ARR + "\x1d".join([k + "\x1e" + v for k, v in t])


def literal(words):
    # the words of NAME=(...)
    t = []
    for w in words:
        k = w.find("]=")
        t.append([w[:k + 1], w[k + 2:]] if w[:1] == "[" and k > 0 else ["", w])
    return pack(t)


def attrs(sh, n):
    s = sh.k.env.get(ATTR, "")
    i = s.find(" " + n + ":")
    if i < 0:
        return ""
    i += len(n) + 2
    k = s.find(" ", i)
    return s[i:] if k < 0 else s[i:k]


def give(sh, n, a):
    s = " ".join([x for x in sh.k.env.get(ATTR, "").split(" ") if x[:len(n) + 1] != n + ":"])
    if a:
        s += " " + n + ":" + a
    if s:
        sh.k.env[ATTR] = s
        sh.hidden.add(ATTR)
    else:
        sh.k.env.pop(ATTR, None)


def number(sh, s):
    return sh.helper("A84SM").arith(sh, s)


def key(sh, n, sub, t):
    if "A" in attrs(sh, n):
        return sub
    k = number(sh, sub)
    if k < 0:
        k += int(t[-1][0]) + 1 if t else 0
        if k < 0:
            raise ParseError(n + "[" + sub + "]: bad array subscript")
    return str(k)


def store(t, k, v, names):
    # numbers stay in order
    i = len(t)
    if names:
        i = 0
        while i < len(t) and t[i][0] != k:
            i += 1
    else:
        while i and int(t[i - 1][0]) >= int(k):
            i -= 1
    if i < len(t) and t[i][0] == k:
        t[i][1] = v
    else:
        t.insert(i, [k, v])


def current(sh, n):
    v = sh.k.env.get(n)
    return [] if v is None else table(v) if v[:1] == ARR else [["0", v]]


def split(n):
    # "a[3]" -> a, 3 ("a" -> a, None)
    i = n.find("[")
    return (n, None) if i < 0 else (n[:i], n[i + 1:-1])


def setting(sh, name, v, more=False):
    # what setvar has to keep for NAME=v: (name, value). more: +=
    n, sub = split(name)
    a = attrs(sh, n)
    if "r" in a:
        raise ParseError(n + ": readonly variable")
    names = "A" in a

    def one(old, x):
        if "i" in a:
            x = str(number(sh, x or "0") + (number(sh, old or "0") if more else 0))
        elif more:
            x = old + x
        return x.lower() if "l" in a else x.upper() if "u" in a else x
    if v[:1] == ARR:
        if sub is not None:
            raise ParseError(name + ": cannot assign list to array member")
        t = current(sh, n) if more else []
        more = False
        last = int(t[-1][0]) if t and not names else -1
        for k, x in table(v):
            if k:
                k = key(sh, n, k[1:-1], t)
            elif names:
                raise ParseError(n + ": " + x + ": must use subscript when assigning associative array")
            else:
                k = str(last + 1)
            if not names:
                last = int(k)
            store(t, k, one("", x), names)
        return n, pack(t)
    old = sh.k.env.get(n, "")
    if sub is None and old[:1] != ARR and not names:
        return n, one(old, v)
    t = current(sh, n)
    k = key(sh, n, "0" if sub is None else sub, t)
    store(t, k, one(element(t, k) or "", v), names)
    return n, pack(t)


def element(t, k):
    for a, b in t:
        if a == k:
            return b
    return None


def drop(sh, name):
    # unset NAME or NAME[KEY]
    n, sub = split(name)
    if "r" in attrs(sh, n):
        raise ParseError(n + ": cannot unset: readonly variable")
    if sub is None or sub in ("@", "*"):
        sh.k.env.pop(n, None)
        give(sh, n, "")
    elif n in sh.k.env:
        t = current(sh, n)
        k = key(sh, n, sub, t)
        sh.k.env[n] = pack([x for x in t if x[0] != k])


def whole(sh, n):
    # the [key, value] of ${n[@]}
    if n == "PIPESTATUS":
        p = sh.pipes or [sh.status]
        return [[str(i), str(p[i])] for i in range(len(p))]
    if n == "BASH_REMATCH":
        m = getattr(sh, "rematch", ())
        return [[str(i), m[i]] for i in range(len(m))]
    if n == "@" or n == "*":
        return [[str(i), sh.args[i]] for i in range(1, len(sh.args))]
    return current(sh, n)


def pick(sh, n, sub):
    # ${n[sub]}
    t = whole(sh, n)
    return element(t, key(sh, n, sub, t))


def values(sh, s):
    # the inside of ${...} with [@] or @ -> its words, or None: it is one word
    if s[:1] == "#":
        return None
    keys = s[:1] == "!"
    if keys:
        s = s[1:]
    i = 1 if s[:1] in ("@", "*") else 0
    while i < len(s) and s[0] not in "@*" and isname(s[i]):
        i += 1
    n = s[:i]
    if s[i:i + 3] in ("[@]", "[*]"):
        i += 3
    elif n not in ("@", "*"):
        return None
    op = s[i:]
    t = whole(sh, n)
    if keys:
        return [x[0] for x in t]
    if op == "":
        return [x[1] for x in t]
    if op[0] == ":" and op[1:2] not in ("-", "+", "=", "?"):
        p = op[1:].split(":")
        a = number(sh, p[0])
        if n in ("@", "*"):
            if a <= 0:                  # counting from the end reaches $0 too, as in bash
                t = [["0", sh.args[0]]] + t
            elif a > 0:
                a -= 1
        if a < 0:
            a += len(t)
            if a < 0:
                return []
        return [x[1] for x in t[a:a + number(sh, p[1]) if len(p) > 1 else len(t)]]
    if op[0] in ":-+=?":
        if (len(t) > 0) == ("+" in op[:2]):
            return [sh.helper("A84SX").word(sh, op[2 if op[0] == ":" else 1:])]
        return [x[1] for x in t] if "+" not in op[:2] else []
    f = sh.helper("A84SV").change
    return [f(sh, x[1], op, s) for x in t]


def plain(s):
    # as one shell word that reads back
    if s != "":
        for c in s:
            if not (isname(c) or c in "/.,:+-@%="):
                break
        else:
            return s
    return "'" + s.replace("'", "'\\''") + "'"


def dq(s):
    return '"' + "".join(["\\" + c if c in '"\\$`' else c for c in s]) + '"'


def shown(sh, n):
    v = sh.k.env[n]
    if v[:1] != ARR:
        return n + "=" + dq(v)
    return n + "=(" + " ".join(["[" + plain(k) + "]=" + dq(x) for k, x in table(v)]) + ")"


def cmd_declare(sh, args, cmd="declare"):
    on = off = ""
    i = 0
    while i < len(args) and args[i][:1] in ("-", "+") and len(args[i]) > 1:
        for c in args[i][1:]:
            if c not in "aAirxlugpfF":
                sh.err(cmd + ": -" + c + ": invalid option")
                return 2
            if args[i][0] == "-":
                on += c
            else:
                off += c
        i += 1
    args = args[i:]
    env = sh.k.env
    st = 0
    if "f" in on or "F" in on:
        for n in args or sorted(sh.funcs):
            if n in sh.funcs:
                sh.out(("" if args else "declare -f ") + n + "\n")
            else:
                st = 1
        return st
    if "p" in on or not args:
        for n in args or sorted(env):
            if n not in env or n == ATTR:
                if n != ATTR:
                    sh.err(cmd + ": " + n + ": not found")
                    st = 1
                continue
            a = attrs(sh, n)
            if env[n][:1] == ARR and "A" not in a:
                a = "a" + a
            if n not in sh.hidden:
                a += "x"
            for c in on:
                if c not in "pg" and c not in a:
                    break
            else:
                sh.out("declare -" + (a or "-") + " " + shown(sh, n) + "\n")
        return st
    for x in args:
        i = x.find("=")
        n = x if i < 0 else x[:i]
        more = n[-1:] == "+"
        if more:
            n = n[:-1]
        if n == "" or n[0].isdigit() or [c for c in n if not isname(c)]:
            sh.err(cmd + ": '" + x + "': not a valid identifier")
            st = 1
            continue
        if sh.locals is not None and "g" not in on and cmd not in ("readonly", "export"):
            for k in (n, ATTR):
                if k not in sh.locals:
                    sh.locals[k] = env.get(k)
                    if k == n and "r" not in attrs(sh, n):
                        env.pop(n, None)
                        give(sh, n, "")
        a = attrs(sh, n)
        if "r" in a and (i >= 0 or off):
            raise ParseError(n + ": readonly variable")
        for c in on:
            if c in "Ailu" and c not in a:
                a = a.replace({"l": "u", "u": "l"}.get(c, c), "") + c
        for c in off:
            a = a.replace(c, "")
        give(sh, n, a)
        if i >= 0:
            sh.assign(x, sh.setvar)
        elif ("a" in on or "A" in on) and env.get(n, "")[:1] != ARR:
            sh.setvar(n, pack(current(sh, n)))
        if "r" in on and "r" not in a:
            give(sh, n, a + "r")
        if "x" in on:
            if n in env:
                sh.hidden.discard(n)
        elif "x" in off:
            sh.hidden.add(n)
    return st


def cmd_readonly(sh, args):
    if not args or args == ["-p"]:
        return cmd_declare(sh, ["-pr"], "readonly")
    return cmd_declare(sh, ["-r"] + args, "readonly")


def cmd_mapfile(sh, args):
    # mapfile [-t] [-n COUNT] [-s SKIP] [NAME]: the lines of the input
    cut = False
    num = {"-n": 0, "-s": 0}
    while args and args[0][:1] == "-":
        if args[0] == "-t":
            cut = True
        elif args[0] in num and len(args) > 1 and args[1].isdigit():
            num[args[0]] = int(args[1])
            args = args[1:]
        else:
            sh.err("usage: mapfile [-t] [-n COUNT] [-s SKIP] [NAME]")
            return 2
        args = args[1:]
    t = []
    rest = []
    end = num["-s"] + num["-n"]
    for ln in sh.lines("-"):
        if num["-n"] and len(t) == end:
            rest.append(ln + "\n")              # (stays for the next command)
        else:
            t.append(["", ln if cut else ln + "\n"])
    if sh.stdin is not None:
        sh.stdin[0] = "".join(rest)
    t = t[num["-s"]:]
    sh.setvar(args[0] if args else "MAPFILE", pack(t))


COMMANDS.update({"declare": cmd_declare, "typeset": cmd_declare, "readonly": cmd_readonly, "mapfile": cmd_mapfile, "readarray": cmd_mapfile})
