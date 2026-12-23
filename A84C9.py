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
            x = sh.vfs.get(sh.resolve(x))
            y = sh.vfs.get(sh.resolve(y))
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


def cmd_expr(sh, args):
    try:
        if len(args) == 1:
            v = args[0]
        elif len(args) == 3:
            x = num(args[0])
            y = num(args[2])
            op = args[1]
            if op == "+":
                v = x + y
            elif op == "-":
                v = x - y
            elif op == "*":
                v = x * y
            elif op == "/" or op == "%":
                if y == 0:
                    sh.err("expr: division by zero")
                    return 2
                v = x // y if op == "/" else x % y
            else:
                raise ValueError("unknown operator: " + op)
        else:
            sh.err("usage: expr A + B   (+ - * / %, integers)")
            return 2
    except ValueError as e:
        sh.err("expr: " + str(e))
        return 2
    sh.out(str(v) + "\n")
    return 1 if str(v) in ("0", "") else 0


COMMANDS.update({"test": cmd_test, "[": cmd_bracket, "expr": cmd_expr})
