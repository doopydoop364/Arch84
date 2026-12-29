# A84CS: reads a sed script (Arch84 module, lazily loaded by A84CA)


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
            k = self.number()
            return ("~", n, k) if k else ("n", n)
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
        if a == ("n", 0) and (b is None or b[0] != "/"):
            raise SedError("invalid usage of line address 0")
        while s[self.i:self.i + 1] == " ":
            self.i += 1
        neg = False
        while s[self.i:self.i + 1] in ("!", " ") and self.i < len(s):
            neg = True
            self.i += 1
        c = s[self.i:self.i + 1]
        if c == "":
            raise SedError("missing command")
        if c == "q" and b is not None:
            raise SedError("command only uses one address")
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
            j = self.i
            if s[j:j + 1] == "\\":          # a\TEXT, or TEXT on the next line: its spaces stay
                j += 1
            if j == len(s) == self.i:
                raise SedError("expected \\ after `a', `c' or `i'")
            arg = "" if j < len(s) else None    # (a\ and nothing: no line at all)
            if j > self.i and s[j:j + 1] == "\n":
                j += 1
            self.i = j
            while self.i < len(s) and s[self.i] != "\n":
                t = s[self.i]
                self.i += 1
                if t == "\\":             # \t, \n, else the next character as it is: a newline too, and the text goes on
                    t = s[self.i:self.i + 1]
                    self.i += 1
                    t = "\t" if t == "t" else "\n" if t == "n" else t
                arg += t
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
