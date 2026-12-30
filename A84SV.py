# A84SV: ${NAME:-x} and friends, $RANDOM, $SECONDS (Arch84 module, lazily loaded)
from A84PE import ParseError, glue, isname, lookup, skip
from A84SX import match, word


def arith(sh, s):
    return sh.helper("A84SM").arith(sh, s)


def braces(sh, t, how=0):
    # the inside of ${...}; how: what A84SX.word does with the quotes in it
    env = sh.vars()
    env['"'] = how
    if "@" in t or "*" in t:
        w = sh.helper("A84SD").values(sh, t[1:] if t[0] == "#" and len(t) > 1 else t, how)
        if w is not None:
            return str(len(w)) if t[0] == "#" and len(t) > 1 else glue(env, "*" if t[0] == "*" or (t[0] != "@" and t[t.find("[") + 1:][:1] == "*") else "@").join(w)
    if t[:1] == "!" and len(t) > 1:             # ${!NAME}: the variable whose name is in NAME; ${!NA*}: names
        if t[-1] in "*@":
            return " ".join(sorted([n for n in sh.k.env if n[:len(t) - 2] == t[1:-1] and n > " "]))
        k = 1
        while k < len(t) and isname(t[k]):
            k += 1
        n = env.get(t[1:k], "")
        if n == "":
            raise ParseError("${" + t + "}: bad substitution")
        t = n + t[k:]
    size = t[0:1] == "#" and len(t) > 1
    if size:
        t = t[1:]
    i = 0
    while i < len(t) and isname(t[i]):
        i += 1
    if i == 0 and t[:1] in ("@", "*", "?", "#"):
        i = 1
    name = t[:i]
    op = t[i:]
    if name == "@" or name == "*":
        if size:
            return str(len(sh.args) - 1)
        val = glue(env, name).join(sh.args[1:])
    else:
        val = lookup(name, env) if name == "IFS" else env.get(name)
        if val is None and op == "" and not size:
            if name == "RANDOM":
                return str(rand())
            if name == "SECONDS":
                from A84FS import ms_since
                return str((ms_since(sh.k.t0) or 0) // 1000)
    if op[:1] == "[" or name in ("BASH_REMATCH", "PIPESTATUS") or (val or "")[:1] == "\x1c":
        from A84PW import bracket           # NAME[KEY]
        SD = sh.helper("A84SD")
        k = bracket(op, 0) if op[:1] == "[" else 0
        sub = word(sh, op[1:k]) if k else "0"
        val = SD.pick(sh, name, sub)
        if k:
            name += "[" + sub + "]"
            op = op[k + 1:]
        if val is None and op == "" and not size and "-u" in env:
            raise ParseError(name + ": unbound variable")
    if name == "" or (size and op):
        raise ParseError("${" + t + "}: bad substitution")
    if size:
        return str(len(val or ""))
    if op == "":
        return val or ""
    empty = val is None or (op[0] == ":" and val == "")
    o = op[1:] if op[0] == ":" else op
    c = o[:1]
    if c == "-":
        return word(sh, o[1:], how) if empty else val
    if c == "+":
        return "" if empty else word(sh, o[1:], how)
    how = 4 if how == 4 else 0
    if c == "=":
        if empty:
            val = word(sh, o[1:], how)
            sh.setvar(name, val)
        return val
    if c == "?":
        if empty:
            raise ParseError(name + ": " + (word(sh, o[1:], how) or "parameter not set"))
        return val
    return change(sh, val or "", op, t)


def slash(s, i):
    # where the pattern of ${x/pattern/text} ends: at a / that is not quoted and not in $( )
    q = ""
    while i < len(s) and (q or s[i] != "/"):
        c = s[i]
        if c == "\\" and q != "'":
            i += 1
        elif (c == "$" and (q == "" or s[i + 1:i + 2] != "'") or c == "`") and q != "'":
            i = skip(s, i) - 1
        elif c in "'\"" and q in ("", c):
            q = "" if q else c
        i += 1
    return min(i, len(s))


def fill(new, s):
    # the new text of ${x/pattern/new}: & stands for s, what was found; \& and a quoted one (marked) are plain
    if "&" in new or "\\" in new:
        out = ""
        i = 0
        while i < len(new):
            c = new[i]
            if c == "\\" and new[i + 1:i + 2] in ("&", "\\"):
                i += 1
                c = new[i]
            elif c == "&":
                c = s
            out += c
            i += 1
        new = out
    return new.replace("\x15", "&").replace("\x16", "\\")


def change(sh, val, op, t):
    # the forms that cut or change the value
    o = op[1:] if op[0] == ":" else op
    c = o[:1]
    if op[0] == ":":                    # ${X:from:count}
        p = o.split(":")
        a = arith(sh, p[0])
        if a < 0:
            a += len(val)
            if a < 0:                   # from before the start: nothing, as in bash
                return ""
        if len(p) < 2:
            return val[a:]
        n = arith(sh, p[1])
        return val[a:a + n] if n >= 0 else val[a:len(val) + n]
    if c == "^" or c == ",":
        f = str.upper if c == "^" else str.lower
        every = op[1:2] == c
        n = len(val) if every else 1
        pat = word(sh, op[2 if every else 1:], True)        # ${x^^[ab]}: only these
        if pat == "":
            return f(val[:n]) + val[n:]
        return "".join([f(x) if match(pat, x) else x for x in val[:n]]) + val[n:]
    if c == "#" or c == "%":
        far = op[1:2] == c
        pat = word(sh, op[2 if far else 1:], True)
        r = range(len(val) + 1)
        if c == "%":
            for i in (r if far else reversed(r)):
                if match(pat, val[i:]):
                    return val[:i]
        else:
            for i in (reversed(r) if far else r):
                if match(pat, val[:i]):
                    return val[i:]
        return val
    if c == "/":
        every = op[1:2] == "/"
        at = op[1:2] if op[1:2] in ("#", "%") else ""      # ${x/#a/b}: only at the start, ${x/%a/b}: only at the end
        b = 2 if every or at else 1
        k = slash(op, b + 1 if every and op[b:b + 1] == "/" else b)     # (${x////_}: every /)
        pat = word(sh, op[b:k], True)
        new = word(sh, op[k + 1:], 3)
        if at == "#":
            for j in range(len(val), -1, -1):
                if match(pat, val[:j]):
                    return fill(new, val[:j]) + val[j:]
            return val
        if at:
            for i in range(len(val) + 1):
                if match(pat, val[i:]):
                    return val[:i] + fill(new, val[i:])
            return val
        out = ""
        i = 0
        while i < len(val):
            for j in range(len(val), i, -1):
                if match(pat, val[i:j]):
                    out += fill(new, val[i:j])
                    i = j
                    break
            else:
                out += val[i]
                i += 1
                continue
            if not every:
                break
        return out + val[i:]
    raise ParseError("${" + t + "}: bad substitution")


def rand():
    from random import getrandbits
    return getrandbits(15)
