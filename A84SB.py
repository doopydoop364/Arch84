# A84SB: commands of the shell language (Arch84 module, lazily loaded). Registers into COMMANDS.
from A84FS import dlen, dpieces
from A84PE import isname
from A84CD import COMMANDS, LAZY, load_command, unknown


def named(s):
    if s == "" or s[0].isdigit():
        return False
    for c in s:
        if not isname(c):
            return False
    return True


def cmd_colon(sh, args):
    return 0


def number(sh, cmd, args, default):
    if not args:
        return default
    if len(args) > 1 or not args[0].isdigit():
        sh.err(cmd + ": bad number: " + " ".join(args))
        return None
    return int(args[0])


def leave(sh, kind, args):
    n = number(sh, kind, args, 1)
    if n is None or n < 1:
        return 1
    if not sh._loop:
        sh.err(kind + ": only useful in a loop")
        return 1
    sh._levels = n
    sh._jump = kind
    return 0


def cmd_return(sh, args):
    n = number(sh, "return", args, sh.status)
    if n is None:
        return 2
    if sh.locals is None and not sh._depth:
        sh.err("return: only useful in a function or script")
        return 1
    sh._jump = "return"
    return n & 255


def cmd_shift(sh, args):
    n = number(sh, "shift", args, 1)
    if n is None or n >= len(sh.args):
        return 1
    sh.args = sh.args[:1] + sh.args[1 + n:]


def cmd_local(sh, args):
    if sh.locals is None:
        sh.err("local: can only be used in a function")
        return 1
    if args and args[0][:1] == "-":
        return sh.helper("A84SD").cmd_declare(sh, args, "local")
    for a in args:
        i = a.find("=")
        n = a if i < 0 else a[:i]
        if not named(n):
            sh.err("local: '" + a + "': not a valid identifier")
            return 1
        if n not in sh.locals:
            sh.locals[n] = sh.k.env.get(n)
        sh.setvar(n, "" if i < 0 else a[i + 1:])


def cmd_read(sh, args):
    prompt = array = ""
    i = 0
    while i < len(args) and args[i][:1] == "-":
        if args[i][-1:] == "a" and i + 1 < len(args):       # -a NAME: the words into an array
            i += 1
            array = args[i]
        elif args[i][-1:] == "p" and i + 1 < len(args):
            i += 1
            prompt = args[i]
        elif args[i] != "-r":
            sh.err("usage: read [-r] [-p PROMPT] [NAME...]")
            return 2
        i += 1
    names = args[i:] or ["REPLY"]
    if array:
        names = ["REPLY"]
    for n in names:
        if not named(n) and not (n[-1:] == "]" and named(n[:n.find("[")])):
            sh.err("read: '" + n + "': not a valid identifier")
            return 1
    line = rest = None
    if sh.stdin is None:
        line = sh.ask(prompt)
    else:
        d = sh.stdin[0]
        if dlen(d):
            line = ""
            rest = []
            for p in dpieces(d):
                k = -1 if rest else p.find("\n")
                if rest:
                    rest.append(p)
                elif k < 0:
                    line += p
                else:
                    line += p[:k]
                    rest.append(p[k + 1:])
            sh.stdin[0] = rest if len(rest) > 1 else "".join(rest)
    st = 1 if line is None or rest == [] else 0     # also for a last line without a newline: it fills the names
    ifs = sh.k.env.get("IFS", " \t\n")
    line = line or ""
    if array:
        for c in ifs:
            line = line.replace(c, "\x1f")
        out = line.split("\x1f")
        if ifs.strip(" \t\n") == "":
            out = [w for w in out if w]
        sh.setvar(array, sh.helper("A84SD").pack([["", w] for w in out]))
        return st
    white = "".join([c for c in ifs if c in " \t\n"])
    for k in range(len(names)):
        if white:
            line = line.strip(white)
        cut = len(line)
        if k < len(names) - 1:
            for j in range(len(line)):
                if line[j] in ifs:
                    cut = j
                    break
        sh.setvar(names[k], line[:cut])
        line = line[cut:]
        if white:
            line = line.lstrip(white)
        if line[:1] and line[0] in ifs:
            line = line[1:]
    return st


def cmd_source(sh, args):
    if not args:
        sh.err("source: missing operand")
        return 2
    old = sh.args
    if len(args) > 1:
        sh.args = old[:1] + args[1:]
    try:
        sh.status = 0
        sh.feed(sh.lines(args[0]))
        if sh._jump == "return":
            sh._jump = ""
        return sh.status
    except Exception as e:
        if type(e).__name__ != "VFSError":
            raise
        sh.err("source: " + args[0] + ": " + str(e))
        return 1
    finally:
        sh.args = old


def cmd_eval(sh, args):
    sh.status = 0
    sh.execute(" ".join(args))
    return sh.status


def cmd_let(sh, args):
    v = 0
    try:
        for a in args:
            v = sh.helper("A84SM").arith(sh, a)
    except ValueError:
        pass
    except Exception as e:
        if type(e).__name__ != "ParseError":
            raise
        sh.err("let: " + str(e))
        return 1
    return 0 if v else 1


def cmd_set(sh, args):
    if not args:
        env = sh.k.env
        for n in sorted(env):
            if env[n][:1] == "\x1c":
                sh.out(sh.helper("A84SD").shown(sh, n) + "\n")
            elif n > " ":
                sh.out(n + "=" + env[n] + "\n")
        return
    i = 0
    while i < len(args) and args[i][:1] in ("-", "+") and len(args[i]) > 1 and args[i] != "--":
        sign = args[i][0]
        for c in args[i][1:]:
            if c == "o":
                i += 1
                st = sh.helper("A84SE").option(sh, sign == "-", args[i] if i < len(args) else None)
                if st:
                    return st
                continue
            if c not in "eux":
                sh.err("set: -" + c + ": invalid option")
                return 2
            sh.opts = sh.opts.replace(c, "") + (c if sign == "-" else "")
        i += 1
    if i < len(args):
        sh.args = sh.args[:1] + args[i + (args[i] == "--"):]


def cmd_sh(sh, args):
    # sh FILE [ARG...], sh -c 'COMMANDS' [NAME ARG...], sh -n FILE (only check it)
    opts = ""
    while args and args[0][:1] == "-" and args[0] != "-":
        opts += args[0][1:]
        args = args[1:]
    for c in opts:
        if c not in "cneux":
            sh.err("usage: sh [-eux] FILE [ARG...] | sh -c COMMANDS | sh -n FILE")
            return 2
    if not args:
        sh.err("usage: sh [-eux] FILE [ARG...] | sh -c COMMANDS | sh -n FILE")
        return 2
    try:
        if "c" in opts:
            lines = args[0].split("\n")
            args = args[1:] or ["sh"]
        else:
            lines = sh.lines(args[0])
    except Exception as e:
        if type(e).__name__ != "VFSError":
            raise
        sh.err("sh: " + args[0] + ": " + str(e))
        return 127
    if "n" in opts:
        text = "\n".join(lines)
        try:
            sh.helper("A84SL").Reader(text, None).commands(())
        except Exception as e:
            if type(e).__name__ not in ("ParseError", "More"):
                raise
            sh.err("sh: " + args[0] + ": " + str(e))
            return 2
        return 0
    return sh.run_script(lines, args, "".join([c for c in opts if c in "eux"]))


def kind(sh, n):
    if n in sh.k.aliases:
        return "aliased to `" + sh.k.aliases[n] + "'"
    if n in sh.funcs:
        return "a function"
    if n in ("if", "for", "while", "until", "case", "function", "{", "!"):
        return "a shell keyword"
    if n in COMMANDS or n in LAZY:
        return "a shell builtin"
    p = sh.script_path(n)
    return p


def cmd_type(sh, args):
    st = 0
    for a in args:
        k = kind(sh, a)
        if k is None:
            sh.err("type: " + a + ": not found")
            st = 1
        else:
            sh.out(a + " is " + k + "\n")
    return st


def cmd_command(sh, args):
    if args and args[0] in ("-v", "-V"):
        st = 1
        for a in args[1:]:
            k = kind(sh, a)
            if k is not None:
                sh.out((k if k[0] == "/" else a) + "\n" if args[0] == "-v" else a + " is " + k + "\n")
                st = 0
        return st
    if not args:
        return 0
    fn = COMMANDS.get(args[0]) or (load_command(args[0]) if args[0] in LAZY else sh.script(args[0]))
    if fn is None:
        sh.err(unknown(args[0]))
        return 127
    return fn(sh, args[1:])


COMMANDS.update({
    ":": cmd_colon, "break": lambda sh, a: leave(sh, "break", a), "continue": lambda sh, a: leave(sh, "continue", a),
    "return": cmd_return, "shift": cmd_shift, "local": cmd_local, "read": cmd_read, "source": cmd_source, ".": cmd_source,
    "eval": cmd_eval, "let": cmd_let, "set": cmd_set, "sh": cmd_sh, "type": cmd_type, "command": cmd_command,
})
