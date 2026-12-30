# A84C9: test [ expr (Arch84 module, lazily loaded). Registers itself into COMMANDS.
# Conditions for scripts:  test -e|-f|-d PATH   test -z|-n STR   test A = B | != | -eq -ne -lt -le -gt -ge;  A -nt B  A -ot B (newer, older)
# with ! in front; `[ ... ]` is the same with a closing ]. expr A + B (also - * / %).
from A84CD import COMMANDS


OPS = ("=", "==", "!=", "-eq", "-ne", "-lt", "-le", "-gt", "-ge", "-nt", "-ot")


def num(s):
    try:
        return int(s)
    except ValueError:
        raise ValueError("integer expression expected: " + s)


def evaluate(sh, a):
    n = len(a)
    if n == 0:
        return False
    if n == 1:
        return a[0] != ""
    if n > 3 or n == 3 and a[1] in ("-a", "-o"):
        for op in ("-o", "-a"):         # -a binds tighter
            for i in range(1, n - 1):
                # (not the A or B of a comparison)
                if a[i] == op and a[i - 1] not in OPS and a[i + 1] not in OPS:
                    x = evaluate(sh, a[:i])
                    y = evaluate(sh, a[i + 1:])
                    return (x or y) if op == "-o" else (x and y)
    if n > 1 and a[0] == "!":
        return not evaluate(sh, a[1:])
    if n == 2:
        op = a[0]
        if op == "-z":
            return a[1] == ""
        if op == "-n":
            return a[1] != ""
        if a[1] == "" and op in ("-e", "-f", "-d", "-L", "-h", "-s", "-r", "-w", "-x"):
            return False                # (not the current folder: [ -d "$X" ] with an empty X)
        p = sh.resolve(a[1])
        if op == "-e":
            return sh.vfs.exists(p)
        if op == "-f":
            return sh.vfs.isfile(p)
        if op == "-d":
            return sh.vfs.isdir(p)
        if op == "-L" or op == "-h":
            return sh.vfs.islink(p)
        if op == "-s":
            return sh.vfs.isdir(p) or sh.vfs.isfile(p) and sh.vfs.size(p) > 0
        if op == "-r" or op == "-w" or op == "-x" and sh.vfs.uid:
            node = sh.vfs.get(p)
            if node is None or not sh.vfs.uid:
                return node is not None
            from A84FS import whole
            return whole("A84UA", "look").allow(sh.vfs, p, node, 4 if op == "-r" else 2 if op == "-w" else 1) != 0
        if op == "-x":
            from A84FS import usual
            node = sh.vfs.get(p)
            return node is not None and (usual(p, node.is_dir) if node.m is None else node.m) & 0o111 != 0
        raise ValueError("unknown operator: " + op)
    if n == 3:
        x, op, y = a
        if op == "=" or op == "==":
            return x == y
        if op == "!=":
            return x != y
        if op == "-nt" or op == "-ot":
            if op == "-ot":
                x, y = y, x
            x = sh.vfs.get(sh.resolve(x)) if x else None
            y = sh.vfs.get(sh.resolve(y)) if y else None
            return x is not None and (y is None or x.t > y.t)
        x = num(x)
        y = num(y)
        if op == "-eq":
            return x == y
        if op == "-ne":
            return x != y
        if op == "-lt":
            return x < y
        if op == "-le":
            return x <= y
        if op == "-gt":
            return x > y
        if op == "-ge":
            return x >= y
    raise ValueError("unknown condition")


def cmd_test(sh, args):
    try:
        return 0 if evaluate(sh, args) else 1
    except ValueError as e:
        sh.err("test: " + str(e))
        return 2


def cmd_bracket(sh, args):
    if not args or args[-1] != "]":
        sh.err("[: missing ]")
        return 2
    return cmd_test(sh, args[:-1])


RE = [None]
RANK = ("|",), ("&",), ("<", "<=", "=", "==", "!=", ">=", ">"), ("+", "-"), ("*", "/", "%"), (":",)


def whole(s):
    try:
        return int(s)
    except ValueError:
        return None


def term(a):
    if not a:
        raise ValueError("syntax error: missing argument")
    w = a.pop(0)
    if w == "(":
        v = level(a, 0)
        if not a or a.pop(0) != ")":
            raise ValueError("syntax error: expecting ')'")
        return v
    if w in ("length", "index", "substr", "match") and a:
        s = term(a)
        if w == "match":
            return match(s, term(a))
        if w == "length":
            return str(len(s))
        x = term(a)
        if w == "index":
            return str(min([s.find(c) + 1 for c in x if c in s] or [0]))
        x = whole(x)
        n = whole(term(a))
        return s[x - 1:x - 1 + n] if x and n and x > 0 and n > 0 else ""
    return w


def match(s, p):
    # from the start of s: what is in \\( \\), or else how many characters
    from A84RE import PatternError
    try:
        p = RE[0]("A84RE").Pattern(p)
    except PatternError as e:
        raise ValueError(str(e))
    m = p.at(s, 0)
    if p.n > 1:
        return s[m[2]:m[3]] if m and m[2] is not None and m[2] >= 0 else ""
    return str(m[1] if m else 0)


def level(a, n):
    # one group of operators, all to the left
    if n == len(RANK):
        return term(a)
    v = level(a, n + 1)
    while a and a[0] in RANK[n]:
        op = a.pop(0)
        w = level(a, n + 1)
        x = whole(v)
        y = whole(w)
        if n < 2:
            z = v in ("", "0") or x == 0
            if n:
                v = "0" if z or w in ("", "0") or y == 0 else v
            elif z:
                v = w or "0"
        elif n == 5:
            v = match(v, w)
        elif n == 2:
            if x is None or y is None:
                x = v
                y = w
            c = (x > y) - (x < y)
            v = str(int({"<": c < 0, "<=": c <= 0, "=": c == 0, "==": c == 0, "!=": c != 0, ">=": c >= 0, ">": c > 0}[op]))
        else:
            if x is None or y is None:
                raise ValueError("non-integer argument")
            if n == 4 and op != "*":
                if not y:
                    raise ValueError("division by zero")
                q = abs(x) // abs(y)
                if (x < 0) != (y < 0):
                    q = -q
                x = q if op == "/" else x - q * y
            else:
                x = x + y if op == "+" else x - y if op == "-" else x * y
            v = str(x)
    return v


def cmd_expr(sh, args):
    a = list(args)
    RE[0] = sh.helper
    try:
        if not a:
            raise ValueError("missing operand")
        v = level(a, 0)
        if a:
            raise ValueError("syntax error: unexpected argument '" + a[0] + "'")
    except ValueError as e:
        sh.err("expr: " + str(e))
        return 2
    sh.out(v + "\n")
    return 1 if v == "" or whole(v) == 0 else 0


COMMANDS.update({"test": cmd_test, "[": cmd_bracket, "expr": cmd_expr})
