# A84BC: bc (Arch84 module, lazily loaded). A number is (all its digits as one whole number, how many are after the
# point). A program runs straight from its words: what does not count (the body of a false `if`) is read with off > 0.
from A84FS import VFSError
from A84CD import COMMANDS

USAGE = "usage: bc [-l] [FILE...]"
LEVEL = {"||": 1, "&&": 2, "<": 4, ">": 4, "<=": 4, ">=": 4, "==": 4, "!=": 4, "+": 6, "-": 6, "*": 7, "/": 7, "%": 7, "^": 8}
ONE = (1, 0)
NIL = (0, 0)


class BcError(Exception):
    pass


class More(Exception):
    pass


def words(s):
    # the words of a line; a text starts with a quotation mark, a number with a digit, A-F or a point
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        k = i + 1
        if c in " \t\r":
            i = k
            continue
        if c == "\\" and s[k:k + 1] == "\n":
            i = k + 1
            if i == n:
                raise More()
            continue
        if c == "#":
            i = s.find("\n", i)
            if i < 0:
                break
            continue
        if s[i:i + 2] == "/*":
            k = s.find("*/", i + 2)
            if k < 0:
                raise More()
            i = k + 2
            continue
        if c == '"':
            k = s.find('"', k)
            if k < 0:
                raise More()
            out.append(s[i:k])
            i = k + 1
            continue
        if c in "0123456789.ABCDEF":
            while k < n and (s[k] in "0123456789ABCDEF" or s[k] == "." and "." not in s[i:k]):
                k += 1
        elif c.isalpha():
            while k < n and (s[k].isalpha() or s[k].isdigit() or s[k] == "_"):
                k += 1
        else:
            for w in ("<=", ">=", "==", "!=", "&&", "||", "++", "--", "+=", "-=", "*=", "/=", "%=", "^="):
                if s[i:i + 2] == w:
                    k += 1
        out.append(s[i:k])
        i = k
    out.append("\n")
    return out


def scaled(a, n):
    # the digits of a with n of them after the point
    m, s = a
    if n >= s:
        return m * 10 ** (n - s)
    return -(-m // 10 ** (s - n)) if m < 0 else m // 10 ** (s - n)


def quot(a, b):
    # whole numbers, towards 0
    q = abs(a) // abs(b)
    return -q if (a < 0) != (b < 0) else q


def root(n):
    # the whole square root
    if n < 2:
        return n
    x = 1
    while x * x <= n:
        x *= 1024
    while True:
        y = (x + n // x) // 2
        if y >= x:
            return x
        x = y


class Bc:
    def __init__(self, sh, lib):
        self.sh = sh
        self.lib = lib
        self.v = {"scale": (20 if lib else 0, 0), "ibase": (10, 0), "obase": (10, 0), "last": NIL}
        self.f = {}
        self.t = ()
        self.i = 0
        self.off = 0
        self.jump = ""          # break, continue, return, quit: everything up to its end is skipped
        self.got = NIL
        self.deep = 0
        self.asg = False

    def bad(self):
        raise BcError("syntax error")

    def take(self, w):
        if self.t[self.i] == w:
            self.i += 1
            return True
        return False

    def need(self, w):
        if not self.take(w):
            self.bad()

    def dead(self):
        return self.off or self.jump

    def line(self, text):
        # a line (or more, if it is not complete: More). It is checked as a whole before anything of it runs
        self.t = words(text)
        self.deep = 0
        for self.off in (1, 0):
            self.i = 0
            while self.i < len(self.t):
                self.items(("\n",))
                self.i += 1

    def items(self, ends):
        # statements up to one of the words in ends
        while True:
            w = self.t[self.i]
            if w in ends:
                return
            if w == ";" or w == "\n":
                self.i += 1
                if self.i >= len(self.t):
                    raise More()
                continue
            self.item()
            if w == "define":
                continue
            w = self.t[self.i]
            if w not in ends and w != ";" and w != "\n":
                self.bad()

    def body(self):
        while self.t[self.i] == "\n":
            self.i += 1
            if self.i >= len(self.t):
                raise More()
        self.item()

    def item(self):
        w = self.t[self.i]
        f = getattr(self, "k_" + w, None) if w[0].isalpha() else None
        if f is not None:
            self.i += 1
            f()
        elif w == "{":
            self.i += 1
            self.items(("}",))
            self.i += 1
        elif w[0] == '"':
            self.i += 1
            if not self.dead():
                self.sh.out(w[1:])
        else:
            self.asg = False
            a = self.e(1)
            if not self.asg and not self.dead():
                self.v["last"] = a
                self.sh.out(self.show(a) + "\n")

    def value(self):
        self.need("(")
        a = self.e(1)
        self.need(")")
        return a[0] != 0

    def part(self, on):
        # the body of an if or a loop; it only counts when `on`
        self.off += not on
        self.body()
        self.off -= not on

    def k_if(self):
        on = self.value()
        self.part(on)
        k = self.i
        while self.t[k] == "\n" and k + 1 < len(self.t) and self.deep:
            k += 1
        if self.t[k] == "else":
            self.i = k + 1
            self.part(not on)

    def ended(self, on):
        # after the body of a loop: is that all?
        if self.jump == "continue":
            self.jump = ""
        if self.jump == "break":
            self.jump = ""
            return True
        self.sh.k.tick()
        return not on or self.jump or self.off

    def k_while(self):
        p = self.i
        while True:
            self.i = p
            on = self.value()
            self.part(on)
            if self.ended(on):
                return

    def k_for(self):
        self.need("(")
        if self.t[self.i] != ";":
            self.e(1)
        self.need(";")
        p = self.i
        while True:
            self.i = p
            on = self.t[p] == ";" or self.e(1)[0] != 0
            self.need(";")
            q = self.i
            self.off += 1
            if self.t[q] != ")":
                self.e(1)
            self.off -= 1
            self.need(")")
            self.part(on)
            end = self.i
            if self.ended(on):
                return
            self.i = q
            if self.t[q] != ")":
                self.e(1)
            self.i = end

    def leave(self, w):
        if not self.dead():
            self.jump = w

    def k_break(self):
        self.leave("break")

    def k_continue(self):
        self.leave("continue")

    def k_quit(self):
        # quit counts as soon as it is read, halt only when it is reached
        self.jump = "quit"

    def k_halt(self):
        self.leave("quit")

    def k_return(self):
        a = NIL
        if self.t[self.i] not in (";", "\n", "}"):
            a = self.e(1)
        if not self.dead():
            self.got = a
            self.jump = "return"

    def k_print(self):
        while True:
            w = self.t[self.i]
            if w[0] == '"':
                self.i += 1
                if not self.dead():
                    for a, b in (("\\n", "\n"), ("\\t", "\t"), ("\\q", '"'), ("\\\\", "\\")):
                        w = w.replace(a, b)
                    self.sh.out(w[1:])
            else:
                a = self.e(1)
                if not self.dead():
                    self.v["last"] = a
                    self.sh.out(self.show(a))
            if not self.take(","):
                return

    def names(self, end):
        out = []
        while True:
            w = self.t[self.i]
            if w in end:
                self.i += 1
                return out
            if not w[0].isalpha():
                self.bad()
            self.i += 1
            if self.take("["):
                self.need("]")
            else:
                out.append(w)
            self.take(",")

    def k_define(self):
        self.take("void")
        name = self.t[self.i]
        self.i += 1
        self.need("(")
        args = self.names((")",))
        while self.t[self.i] == "\n":
            self.i += 1
            if self.i >= len(self.t):
                raise More()
        p = self.i
        if self.t[p] != "{":
            self.bad()
        self.off += 1
        self.deep += 1
        self.item()
        self.off -= 1
        self.deep -= 1
        if not self.dead():
            self.f[name] = (args, self.t[p:self.i] + ["\n"])

    def k_auto(self):
        for w in self.names((";", "\n")):
            if not self.dead():
                self.v[w] = NIL
        self.i -= 1

    def call(self, name):
        # NAME( is read
        args = []
        while not self.take(")"):
            args.append(self.e(1))
            if self.t[self.i] != ")":
                self.need(",")
        if self.dead():
            return NIL
        if name not in self.f:
            if name in ("s", "c", "a", "l", "e") and self.lib and len(args) == 1:
                n = self.v["scale"][0]
                return self.sh.helper("A84BX").run(name, args[0], n), n
            raise BcError("Function " + name + " not defined.")
        names, t = self.f[name]
        if len(names) != len(args):
            raise BcError("Parameter number mismatch")
        if self.deep > 12:
            raise BcError("calls nested too deeply")
        if "auto" in t:
            k = t.index("auto") + 1
            names = list(names)
            while t[k] not in (";", "\n"):
                if t[k] != ",":
                    names.append(t[k])
                k += 1
        keep = self.t, self.i, [self.v.get(n) for n in names]
        for k in range(len(args)):
            self.v[names[k]] = args[k]
        self.t = t
        self.i = 0
        self.got = NIL
        self.deep += 1
        try:
            self.item()
        finally:
            self.deep -= 1
            self.t, self.i, old = keep
            for k in range(len(names)):
                if old[k] is None:
                    self.v.pop(names[k], None)
                else:
                    self.v[names[k]] = old[k]
        if self.jump == "return":
            self.jump = ""
        self.asg = False
        return self.got

    def place(self):
        # the variable at this word: its name, or None
        w = self.t[self.i]
        if w == "." or w == "last":
            self.i += 1
            return "last"
        if not w[0].isalpha() or w[0].isupper() or self.t[self.i + 1] == "(":
            return None
        self.i += 1
        if self.take("["):
            w += "[%d]" % scaled(self.e(1), 0)
            self.need("]")
        return w

    def put(self, w, a):
        if self.dead():
            return a
        if w in ("scale", "ibase", "obase"):
            a = (scaled(a, 0), 0)
            if w != "scale":
                a = (max(2, min(a[0], 16 if w == "ibase" else 999)), 0)
            elif a[0] < 0:
                a = NIL
        self.v[w] = a
        return a

    def e(self, low):
        w = self.t[self.i]
        p = self.i
        a = None
        if w == "!" and low <= 3:
            self.i += 1
            a = NIL if self.e(3)[0] else ONE
        elif low <= 5 and w[0].islower():
            self.off += 1                       # NAME = ..., NAME += ...?
            v = self.place()
            self.off -= 1
            o = self.t[self.i] if v else ""
            self.i = p
            if o == "=" or len(o) == 2 and o[1] == "=" and o[0] in "+-*/%^":
                v = self.place()
                self.i += 1
                a = self.e(5)
                if o != "=":
                    a = self.calc(o[0], self.v.get(v, NIL), a)
                a = self.put(v, a)
                self.asg = True
        if a is None:
            a = self.unary()
        while True:
            o = self.t[self.i]
            n = LEVEL.get(o, 0)
            if n < low or n == 0:
                return a
            self.i += 1
            skip = o == "&&" and not a[0] or o == "||" and a[0]
            self.off += bool(skip)
            b = self.e(n if o == "^" else n + 1)
            self.off -= bool(skip)
            a = self.calc(o, a, b)
            self.asg = False

    def unary(self):
        w = self.t[self.i]
        self.asg = False
        if w == "-":
            self.i += 1
            a = self.unary()
            return -a[0], a[1]
        if w == "++" or w == "--":
            self.i += 1
            v = self.place()
            if v is None:
                self.bad()
            return self.put(v, self.calc(w[0], self.v.get(v, NIL), ONE))
        if w == "(":
            self.i += 1
            a = self.e(1)
            self.need(")")
            self.asg = False
            return a
        if w[0].isdigit() or w[0].isupper() or w[0] == "." and len(w) > 1:
            self.i += 1
            return self.number(w)
        v = self.place()
        if v is None:
            if not w[0].isalpha():
                self.bad()
            self.i += 2
            return self.inner(w) if w in ("sqrt", "length", "scale") else self.call(w)
        a = self.v.get(v, NIL)
        w = self.t[self.i]
        if w == "++" or w == "--":
            self.i += 1
            self.put(v, self.calc(w[0], a, ONE))
        return a

    def inner(self, w):
        m, s = self.e(1)
        self.need(")")
        if w == "scale":
            return s, 0
        if w == "length":
            return max(len(str(abs(m))), s), 0
        if m < 0 and not self.dead():
            raise BcError("Square root of a negative number")
        n = max(self.v["scale"][0], s)
        return root(max(scaled((m, s), 2 * n), 0)), n

    def number(self, w):
        b = self.v["ibase"][0]
        k = w.find(".")
        s = len(w) - k - 1 if k >= 0 else 0
        w = w.replace(".", "")
        m = 0
        for c in w:
            d = "0123456789ABCDEF".find(c)
            if d < 0:
                self.bad()
            m = m * b + (d if d < b or len(w) == 1 else b - 1)
        return (m, s) if b == 10 or s == 0 else (m * 10 ** s // b ** s, s)

    def calc(self, o, a, b):
        if self.dead():
            return NIL
        m, s = a
        n, r = b
        top = self.v["scale"][0]
        k = max(s, r)
        if o == "+" or o == "-":
            n = scaled(b, k)
            return scaled(a, k) + (n if o == "+" else -n), k
        if o == "*":
            return scaled((m * n, s + r), min(s + r, max(top, k))), min(s + r, max(top, k))
        if o == "/" or o == "%":
            if n == 0:
                raise BcError("Divide by zero" if o == "/" else "Modulo by zero")
            q = quot(m * 10 ** (top + r), n * 10 ** s)
            if o == "/":
                return q, top
            k = max(top + r, s)
            return scaled(a, k) - q * n * 10 ** (k - top - r), k
        if o == "^":
            n = scaled(b, 0)
            if abs(n) > 9999:
                raise BcError("exponent too large")
            if n >= 0:
                k = min(s * n, max(top, s))
                return scaled((m ** n, s * n), k), k
            if m == 0:
                raise BcError("Divide by zero")
            return quot(10 ** (top - s * n), m ** -n), top
        if o == "&&":
            return (1 if m and n else 0), 0
        if o == "||":
            return (1 if m or n else 0), 0
        d = scaled(a, k) - scaled(b, k)
        return (1 if (d < 0 if o == "<" else d > 0 if o == ">" else d <= 0 if o == "<=" else d >= 0 if o == ">="
                      else d == 0 if o == "==" else d != 0) else 0), 0

    def show(self, a):
        m, s = a
        if m == 0:
            return "0"
        b = self.v["obase"][0]
        sign = "-" if m < 0 else ""
        m = abs(m)
        one = 10 ** s
        n = m // one
        m = m % one
        if b == 10:
            f = str(m)
            return sign + (str(n) if n else "") + ("." + "0" * (s - len(f)) + f if s else "")
        wide = len(str(b - 1))
        dig = lambda d: "0123456789ABCDEF"[d] if b <= 16 else " " + "0" * (wide - len(str(d))) + str(d)
        out = ""
        while n:
            out = dig(n % b) + out
            n //= b
        if s:
            f = ""
            t = 1
            while len(str(t)) <= s:
                m *= b
                f += dig(m // one)
                m %= one
                t *= b
            out += "." + (f[1:] if b > 16 else f)
        return sign + out


def cmd_bc(sh, args):
    lib = False
    files = []
    for a in args:
        if a in ("-l", "-q", "-lq", "-ql", "-s", "-w"):
            lib = lib or "l" in a
        elif a[:1] == "-" and len(a) > 1:
            sh.err(USAGE)
            return 1
        else:
            files.append(a)
    b = Bc(sh, lib)

    def feed(lines):
        text = ""
        for ln in lines:
            text += ln + "\n"
            try:
                b.line(text)
            except More:
                b.jump = ""
                continue
            except BcError as e:
                b.jump = ""
                b.deep = 0
                sh.err("bc: " + str(e))
            text = ""
            sh.flush_out()
            if b.jump == "quit":
                return True
            b.jump = ""
        if text.strip():
            sh.err("bc: syntax error")
        return False

    def asked():
        while True:
            ln = sh.ask("")
            if ln is None:
                return
            yield ln
    try:
        for f in files:
            if feed(sh.lines(f)):
                return 0
        feed(sh.lines("-") if sh.stdin is not None else asked())
    except VFSError:
        sh.err("bc: File " + f + " is unavailable.")
        return 1
    return 0


COMMANDS["bc"] = cmd_bc
OWN = (Bc,)         # for A84CD.empty
