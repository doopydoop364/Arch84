# A84CA: sed rev (Arch84 module, lazily loaded). Registers itself into COMMANDS.
# sed [-n] [-E] [-i[SUFFIX]] [-s] [-e SCRIPT] [-f FILE] SCRIPT [FILE...]
#   address: N  $  /pattern/  N,M  N,$  N,+K  N~STEP  /a/,/b/  0,/b/   with ! for "all others"
#   commands: s/old/new/[N][g][p][i]  d  p  =  q  y/abc/xyz/  a\\TEXT  i\\TEXT  c\\TEXT  n  h H g G x
from A84FS import VFSError, dappend, dchunks
from A84CD import COMMANDS, ends
from A84CS import Script, SedError


def one(a, n, line, last):
    k = a[0]
    if k == "n":
        return a[1] == n
    if k == "$":
        return last
    if k == "~":
        return n >= a[1] and (n - a[1]) % a[2] == 0
    return a[1].search(line) is not None


def matches(cmd, n, line, last):
    # cmd[5]: 0 no open range, -1 open until b matches, else its last line; None: over, a line number starts it only once
    a, b, neg, c, arg, end = cmd
    if a is None:
        return True
    if b is None:
        return one(a, n, line, last)
    if end:
        if end < 0:
            if one(b, n, line, last):
                cmd[5] = None
            return True
        if n >= end:
            cmd[5] = None
        return n <= end or b[0] != "n"
    if a[0] == "n":             # (from the first line seen: an n or d can have passed over line a)
        if end is None or n < a[1]:
            return False
    elif not one(a, n, line, last):
        return False
    if b[0] in "/~$":           # (a pattern is looked for from the next line on)
        cmd[5] = None if b[0] != "/" and one(b, n, line, last) else -1
        return True
    end = n + b[1] if b[0] == "+" else b[1]
    cmd[5] = end if end > n else None
    return end >= n or a[0] != "n" or n == a[1]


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
        self.quit = False
        self.start()

    gap = ""
    hnl = "\n"

    def start(self):
        # line 1 comes next (-s, -i: of every file), nothing is held, and no range is open but 0,/x/
        self.n = 0
        self.hold = ""
        for c in self.cmds:
            c[5] = -1 if c[0] == ("n", 0) else 0

    def say(self, t, nl="\n"):
        # as GNU sed: a line that came without its newline goes out without it, unless more follows
        # (t None: only the missing newline, so $a\ ends a file properly)
        self.put(self.gap + (t + nl if t is not None else ""))
        self.gap = "" if nl else "\n"

    def feed(self, line, nl, last):
        # one line through the script; False when it asked for the next one in the middle (n)
        # nl: its newline, "" for a last line without one (h H g G x take it along, q writes one)
        self.n += 1
        n = self.n
        put = self.say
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
                    put(line, nl)
            elif c == "d" or c == "D":
                dead = True
                break
            elif c == "p":
                put(line, nl)
            elif c == "=":
                put(str(n))
            elif c == "q":
                self.quit = True
                nl = "\n"
                break
            elif c == "y":
                line = "".join([arg[1][arg[0].index(x)] if x in arg[0] else x for x in line])
            elif c == "a":
                after.append(arg)
            elif c == "i":
                put(arg)
            elif c == "c":
                if cmd[1] is None or cmd[2] or not cmd[5]:      # (a range: once, at its end)
                    put(arg)
                dead = True
                break
            elif c == "n":
                if last:
                    break
                self.skip = cmd
                break
            elif c == "h":
                self.hold = line
                self.hnl = nl
            elif c == "H":
                self.hold += "\n" + line
                self.hnl = nl
            elif c == "g":
                line = self.hold
                nl = self.hnl
            elif c == "G":
                line += "\n" + self.hold
                nl = self.hnl
            elif c == "x":
                line, self.hold = self.hold, line
                nl, self.hnl = self.hnl, nl
        if not self.quiet and not dead:
            put(line, nl)
        for t in after:
            put(t)

    skip = None


def cmd_sed(sh, args):
    quiet = ere = inplace = apart = False
    script = None
    bak = ""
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
                for k in range(1, len(a)):
                    c = a[k]
                    if c == "n":
                        quiet = True
                    elif c == "E" or c == "r":
                        ere = True
                    elif c == "i":
                        inplace = apart = True
                        bak = a[k + 1:]             # -i.bak: the old file stays as FILE.bak. (-in is that too, not -i -n)
                        break
                    elif c == "s":
                        apart = True
                    elif (c == "e" or c == "f") and i < len(args):
                        t = args[i] if c == "e" else "\n".join(sh.lines(args[i]))
                        script = t if script is None else script + "\n" + t
                        i += 1
                    else:
                        raise SedError("invalid option -- '" + c + "'")
        if script is None:
            if not rest:
                sh.err("usage: sed [-nEis] [-e SCRIPT] [-f FILE] 's/old/new/g' | '2,5d' | '/text/p' [FILE...]")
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
    sed = Sed(cmds, quiet, sh.out)
    held = None
    files = rest or ["-"]
    for f in files:
        try:
            if inplace:
                data = [[""]]

                def put(t):
                    data[0] = dappend(data[0], t)
                sed.put = put
                sed.gap = ""
            if apart:
                sed.start()
            n = 0                               # the characters before the line in held
            for line in ends(sh, f):
                if held is not None:
                    sed.feed(held[0], held[1], False)
                held = line
                if sed.quit:
                    if f == "-":
                        sh.unread(n)
                    break
                n += len(line[0]) + 1
            if apart:
                if held is not None and not sed.quit:
                    sed.feed(held[0], held[1], True)
                held = None
            if inplace:
                f = sh.resolve(f)
                if bak:
                    k = f.rfind("/") + 1
                    sh.vfs.copyfile(f, f[:k] + (bak.replace("*", f[k:]) if "*" in bak else f[k:] + bak))
                sh.vfs.put(f, dchunks(data[0]))
        except VFSError as e:
            sh.err("sed: can't read " + f + ": " + str(e))
            st = 2
        if sed.quit:                            # as GNU sed: q ends the run, so with -i the later files stay as they are
            return st
    if held is not None:
        sed.feed(held[0], held[1], True)
    return st


def cmd_rev(sh, args):
    st = 0
    for f in args or ["-"]:
        try:
            for line, nl in ends(sh, f):
                sh.out("".join([line[k] for k in range(len(line) - 1, -1, -1)]) + nl)
        except VFSError as e:
            sh.err("rev: " + f + ": " + str(e))
            st = 1
    return st


COMMANDS.update({"sed": cmd_sed, "rev": cmd_rev})
