# A84CA: sed rev (Arch84 module, lazily loaded). Registers itself into COMMANDS.
# sed [-n] [-E] [-i] [-e SCRIPT] [-f FILE] SCRIPT [FILE...]
#   address: N  $  /pattern/  N,M  N,$  N,+K  N~STEP  /a/,/b/   with ! for "all others"
#   commands: s/old/new/[N][g][p][i]  d  p  =  q  y/abc/xyz/  a\\TEXT  i\\TEXT  c\\TEXT  n  h H g G x
from A84FS import VFSError, dappend
from A84CD import COMMANDS


class SedError(Exception):
    pass


class Script:
    def __init__(self, sh, text, ere):
        self.RE = sh.helper("A84RE")
        self.ere = ere
        self.s = text
        self.i = 0
        self.cmds = []
        s = text
        while True:
            while self.i < len(s) and s[self.i] in " \t;\n":
                self.i += 1
            if self.i >= len(s):
                break
            self.cmds.append(self.command())

    def pattern(self, t, fold=False):
        try:
            return self.RE.Pattern(t, self.ere, fold)
        except self.RE.PatternError as e:
            raise SedError(str(e))

    def number(self):
        s = self.s
        j = self.i
        while j < len(s) and s[j].isdigit():
            j += 1
        t = s[self.i:j]
        self.i = j
        return int(t) if t else None

    def until(self, delim, pat=True):
        # text up to the next delimiter without a backslash (in a pattern: nor inside [ ])
        s = self.s
        out = ""
        i = self.i
        inset = -1
        while i < len(s):
            c = s[i]
            if c == "\\" and i + 1 < len(s):
                d = s[i + 1]
                out += delim if d == delim else "\n" if d == "n" else "\t" if d == "t" else c + d
                i += 2
                continue
            if pat and c == "[" and inset < 0:
                inset = i + (2 if s[i + 1:i + 2] == "^" else 1)
            elif c == "]" and i > inset:
                inset = -1
            if c == delim and inset < 0:
                self.i = i + 1
                return out
            out += c
            i += 1
        raise SedError("unterminated address regex" if delim == "/" and not self.cmdc else "unterminated `s' command")

    def address(self):
        s = self.s
        c = s[self.i:self.i + 1]
        if c == "$":
            self.i += 1
            return ("$",)
        if c == "/":
            self.i += 1
            self.cmdc = ""
            t = self.until("/")
            fold = s[self.i:self.i + 1] == "I"
            if fold:
                self.i += 1
            return ("/", self.pattern(t, fold))
        n = self.number()
        if n is None:
            return None
        if s[self.i:self.i + 1] == "~":
            self.i += 1
            return ("~", n, self.number() or 0)
        return ("n", n)

    def command(self):
        s = self.s
        a = self.address()
        b = None
        if a is not None and s[self.i:self.i + 1] == ",":
            self.i += 1
            if s[self.i:self.i + 1] == "+":
                self.i += 1
                b = ("+", self.number() or 0)
            else:
                b = self.address()
            if b is None:
                raise SedError("unexpected `,'")
        while s[self.i:self.i + 1] == " ":
            self.i += 1
        neg = False
        while s[self.i:self.i + 1] in ("!", " ") and self.i < len(s):
            neg = True
            self.i += 1
        c = s[self.i:self.i + 1]
        if c == "":
            raise SedError("missing command")
        self.cmdc = c
        self.i += 1
        arg = None
        if c == "s" or c == "y":
            d = s[self.i:self.i + 1]
            self.i += 1
            if d == "" or d == "\n":
                raise SedError("unterminated `" + c + "' command")
            old = self.until(d, c == "s")
            new = self.until(d, False)
            if c == "y":
                old = old.replace("\\\\", "\\")
                new = new.replace("\\\\", "\\")
                if len(old) != len(new):
                    raise SedError("strings for `y' command are different lengths")
                arg = (old, new)
            else:
                fl = ""
                nth = 1
                while self.i < len(s) and s[self.i] not in " ;\n}":
                    f = s[self.i]
                    if f.isdigit():
                        nth = self.number()
                        if nth == 0:
                            raise SedError("number option to `s' command may not be zero")
                        continue
                    if f not in "gpiI":
                        raise SedError("unknown option to `s'")
                    fl += f
                    self.i += 1
                if old == "":
                    raise SedError("no previous regular expression")
                arg = (self.pattern(old, "i" in fl or "I" in fl), new, fl, nth)
                self.check(new, arg[0].n)
        elif c in "aic":
            while s[self.i:self.i + 1] in (" ", "\t") and self.i < len(s):
                self.i += 1
            if s[self.i:self.i + 1] == "\\":
                self.i += 1
                while s[self.i:self.i + 1] in ("\n", " ", "\t") and self.i < len(s):
                    self.i += 1
            e = s.find("\n", self.i)
            if e < 0:
                e = len(s)
            arg = s[self.i:e]
            self.i = e
            if arg == "":
                raise SedError("expected \\ after `a', `c' or `i'")
        elif c not in "dpqn=hHgGxD":
            raise SedError("unknown command: `" + c + "'")
        r = s[self.i:].lstrip(" ")[:1]
        if r and r not in ";\n":
            raise SedError("extra characters after command")
        return [a, b, neg, c, arg, 0]      # the last: line where an open range ends (0: closed, -1: until b matches)

    def check(self, new, groups):
        i = 0
        while i < len(new):
            if new[i] == "\\" and new[i + 1:i + 2].isdigit():
                if int(new[i + 1]) >= groups:
                    raise SedError("invalid reference \\" + new[i + 1] + " on `s' command's RHS")
                i += 1
            i += 1


def one(a, n, line, last):
    k = a[0]
    if k == "n":
        return a[1] == n
    if k == "$":
        return last
    if k == "~":
        return n == a[1] if a[2] == 0 else n >= a[1] and (n - a[1]) % a[2] == 0
    return a[1].search(line) is not None


def matches(cmd, n, line, last):
    a, b = cmd[0], cmd[1]
    if a is None:
        return True
    if b is None:
        return one(a, n, line, last)
    if cmd[5]:
        if b[0] == "/":
            if b[1].search(line) is not None:
                cmd[5] = 0
            return True
        if b[0] == "$":
            return True
        if n >= cmd[5]:
            cmd[5] = 0
        return n <= b[1] or b[0] == "+"
    if not one(a, n, line, last):
        return False
    if b[0] == "/" or b[0] == "$":
        cmd[5] = -1 if not last else 0
    else:
        end = n + b[1] if b[0] == "+" else b[1]
        cmd[5] = end if end > n else 0
    return True


def expand(new, line, m):
    out = ""
    i = 0
    case = once = ""
    while i < len(new):
        c = new[i]
        t = c
        i += 1
        if c == "&":
            t = line[m[0]:m[1]]
        elif c == "\\" and i < len(new):
            c = new[i]
            i += 1
            t = c
            if c.isdigit():
                k = 2 * int(c)
                t = line[m[k]:m[k + 1]] if m[k] >= 0 and m[k + 1] >= 0 else ""
            elif c in "ULE":
                case = c
                continue
            elif c in "ul":
                once = c
                continue
            elif c == "t":
                t = "\t"
        if t:
            if case == "U":
                t = t.upper()
            elif case == "L":
                t = t.lower()
            if once:
                t = (t[0].upper() if once == "u" else t[0].lower()) + t[1:]
                once = ""
        out += t
    return out


def substitute(line, arg):
    pat, new, flags, nth = arg
    out = ""
    i = 0
    n = 0
    hit = False
    end = -1                # end of the last match: an empty one right there does not count
    while i <= len(line):
        m = pat.search(line, i)
        if m is None:
            break
        if m[0] == m[1] and m[0] == end:
            out += line[i:i + 1]
            i += 1
            end = -1
            continue
        n += 1
        out += line[i:m[0]]
        if n >= nth:
            out += expand(new, line, m)
            hit = True
        else:
            out += line[m[0]:m[1]]
        end = i = m[1]
        if m[0] == m[1]:
            out += line[i:i + 1]
            i += 1
            end = -1
        if hit and "g" not in flags:
            break
    return out + line[i:], hit


class Sed:
    def __init__(self, cmds, quiet, put):
        self.cmds = cmds
        self.quiet = quiet
        self.put = put
        self.n = 0
        self.hold = ""
        self.quit = False

    def feed(self, line, last):
        # one line through the script; False when it asked for the next one in the middle (n)
        self.n += 1
        n = self.n
        put = self.put
        after = []
        dead = False
        for cmd in self.cmds:
            if self.skip:                       # going on behind an n
                if cmd is self.skip:
                    self.skip = None
                continue
            if matches(cmd, n, line, last) == cmd[2]:
                continue
            c = cmd[3]
            arg = cmd[4]
            if c == "s":
                line, hit = substitute(line, arg)
                if hit and "p" in arg[2]:
                    put(line + "\n")
            elif c == "d" or c == "D":
                dead = True
                break
            elif c == "p":
                put(line + "\n")
            elif c == "=":
                put(str(n) + "\n")
            elif c == "q":
                self.quit = True
                break
            elif c == "y":
                line = "".join([arg[1][arg[0].index(x)] if x in arg[0] else x for x in line])
            elif c == "a":
                after.append(arg)
            elif c == "i":
                put(arg + "\n")
            elif c == "c":
                if cmd[1] is None or cmd[2] or not cmd[5] or last:
                    put(arg + "\n")
                dead = True
                break
            elif c == "n":
                if last:
                    break
                self.skip = cmd
                break
            elif c == "h":
                self.hold = line
            elif c == "H":
                self.hold += "\n" + line
            elif c == "g":
                line = self.hold
            elif c == "G":
                line += "\n" + self.hold
            elif c == "x":
                line, self.hold = self.hold, line
        if not self.quiet and not dead:
            put(line + "\n")
        for t in after:
            put(t + "\n")

    skip = None


def cmd_sed(sh, args):
    quiet = ere = inplace = False
    script = None
    rest = []
    i = 0
    try:
        while i < len(args):
            a = args[i]
            i += 1
            if a[:1] != "-" or a == "-":
                rest.append(a)
            elif a == "--":
                rest += args[i:]
                break
            else:
                for c in a[1:]:
                    if c == "n":
                        quiet = True
                    elif c == "E" or c == "r":
                        ere = True
                    elif c == "i":
                        inplace = True
                    elif c == "s":
                        pass
                    elif (c == "e" or c == "f") and i < len(args):
                        t = args[i] if c == "e" else "\n".join(sh.lines(args[i]))
                        script = t if script is None else script + "\n" + t
                        i += 1
                    else:
                        raise SedError("invalid option -- '" + c + "'")
        if script is None:
            if not rest:
                sh.err("usage: sed [-nEi] [-e SCRIPT] [-f FILE] 's/old/new/g' | '2,5d' | '/text/p' [FILE...]")
                return 1
            script = rest.pop(0)
        cmds = Script(sh, script, ere).cmds
    except SedError as e:
        sh.err("sed: -e expression #1: " + str(e))
        return 1
    except VFSError as e:
        sh.err("sed: " + str(e))
        return 1
    st = 0
    put = sh.out
    sed = Sed(cmds, quiet, put)
    held = None
    files = rest or ["-"]
    for f in files:
        try:
            if inplace:
                data = [[""]]

                def put(t):
                    data[0] = dappend(data[0], t)
                sed = Sed(Script(sh, script, ere).cmds, quiet, put)
            for line in sh.lines(f):
                if held is not None:
                    sed.feed(held, False)
                held = line
                if sed.quit:
                    break
            if inplace:
                if held is not None and not sed.quit:
                    sed.feed(held, True)
                held = None
                sh.vfs.put(sh.resolve(f), data[0])
        except VFSError as e:
            sh.err("sed: can't read " + f + ": " + str(e))
            st = 2
        if sed.quit and not inplace:
            return st
    if held is not None:
        sed.feed(held, True)
    return st


def cmd_rev(sh, args):
    st = 0
    for f in args or ["-"]:
        try:
            for line in sh.lines(f):
                sh.out("".join([line[k] for k in range(len(line) - 1, -1, -1)]) + "\n")
        except VFSError as e:
            sh.err("rev: " + f + ": " + str(e))
            st = 1
    return st


COMMANDS.update({"sed": cmd_sed, "rev": cmd_rev})
