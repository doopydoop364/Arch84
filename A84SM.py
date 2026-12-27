# A84SM: whole-number maths of the shell (Arch84 module, lazily loaded): $((...)), ((...)), let
from A84PE import ParseError, isname

LEVELS = {"||": 1, "&&": 2, "|": 3, "^": 4, "&": 5, "==": 6, "!=": 6, "<=": 7, ">=": 7, "<": 7, ">": 7, "<<": 8,
          ">>": 8, "+": 9, "-": 9, "*": 10, "/": 10, "%": 10}
OPS = ("<<=", ">>=", "**", "++", "--", "<<", ">>", "<=", ">=", "==", "!=", "&&", "||", "+=", "-=", "*=", "/=", "%=",
       "&=", "|=", "^=")


class Maths:
    def __init__(self, sh, s, depth=0):
        self.sh = sh
        self.t = []
        self.i = 0
        self.off = 0            # > 0: in the part of && || ?: that does not count
        self.depth = depth
        n = 0
        while n < len(s):
            c = s[n]
            k = n + 1
            if c in " \t\n":
                n = k
                continue
            if isname(c):
                while k < len(s) and isname(s[k]):
                    k += 1
                if s[k:k + 1] == "[":               # NAME[KEY]
                    from A84PW import bracket
                    k = (bracket(s, k) or k - 1) + 1
            elif s[n:n + 3] in OPS:
                k = n + 3
            elif s[n:n + 2] in OPS:
                k = n + 2
            self.t.append(s[n:k])
            n = k
        self.t.append("")

    def bad(self):
        raise ParseError("syntax error in expression near '" + self.t[self.i] + "'")

    def take(self, *what):
        c = self.t[self.i]
        if c in what:
            self.i += 1
            return c
        return ""

    def all(self):
        if self.t[0] == "":
            return 0
        v = self.pick()
        while self.take(","):
            v = self.pick()
        if self.t[self.i] != "":
            self.bad()
        return v

    def pick(self):
        name = self.t[self.i]
        op = self.t[self.i + 1] if name else ""
        if op[-1:] == "=" and op not in ("==", "!=", "<=", ">=") and isname(name[0]) and not name[0].isdigit():
            self.i += 2
            v = self.pick()
            if op != "=":
                v = self.calc(op[:-1], self.get(name), v)
            return self.put(name, v)
        v = self.level(0)
        if self.take("?"):
            self.off += not v
            a = self.pick()
            self.off -= not v
            if not self.take(":"):
                self.bad()
            self.off += bool(v)
            b = self.pick()
            self.off -= bool(v)
            v = a if v else b
        return v

    def level(self, low):
        # one call per nesting, not one per level: the calculator's stack is small
        a = self.power()
        while True:
            op = self.t[self.i]
            p = LEVELS.get(op, 0)
            if p < low or p == 0:
                return a
            self.i += 1
            dead = (op == "&&" and not a) or (op == "||" and a)
            self.off += bool(dead)
            b = self.level(p + 1)
            self.off -= bool(dead)
            a = self.calc(op, a, b)

    def power(self):
        a = self.unary()
        if self.take("**"):
            b = self.power()
            if b < 0 or b > 512:
                raise ParseError("bad exponent")
            a = a ** b
        return a

    def unary(self):
        op = self.take("-", "+", "!", "~", "++", "--")
        if op == "++" or op == "--":
            n = self.t[self.i]
            self.i += 1
            return self.put(n, self.get(n) + (1 if op == "++" else -1))
        if op:
            v = self.unary()
            return -v if op == "-" else v if op == "+" else int(not v) if op == "!" else ~v
        if self.take("("):
            v = self.pick()
            if not self.take(")"):
                self.bad()
            return v
        n = self.t[self.i]
        if n == "" or not isname(n[0]):
            self.bad()
        self.i += 1
        if n[0].isdigit():
            return self.number(n)
        v = self.get(n)
        op = self.take("++", "--")
        if op:
            self.put(n, v + (1 if op == "++" else -1))
        return v

    def number(self, n):
        try:
            return int(n, 16) if n[:2] in ("0x", "0X") else int(n, 8) if n[0] == "0" else int(n)
        except ValueError:
            raise ParseError(n + ": bad number")

    def get(self, name):
        v = self.sh.vars().get(name)
        if "[" in name or (v or "")[:1] == "\x1c":
            v = self.sh.subst("${" + name + "}")
        if v is None and name in ("RANDOM", "SECONDS"):
            v = self.sh.subst("${" + name + "}")
        v = (v or "").strip()
        if v == "":
            return 0
        if v.isdigit() or (v[0] == "-" and v[1:].isdigit()):
            return int(v)
        if self.depth > 4:
            raise ParseError(name + ": expression too deep")
        return Maths(self.sh, v, self.depth + 1).all()

    def put(self, name, v):
        if name == "" or not isname(name[0]) or name[0].isdigit():
            self.bad()
        if not self.off:
            self.sh.setvar(name, str(v))
        return v

    def calc(self, op, a, b):
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "*":
            return a * b
        if op == "/" or op == "%":
            if b == 0:
                if self.off:
                    return 0
                raise ParseError("division by 0")
            q = abs(a) // abs(b)        # like C: toward zero
            if (a < 0) != (b < 0):
                q = -q
            return q if op == "/" else a - q * b
        if op == "<<":
            return a << (b & 63)
        if op == ">>":
            return a >> (b & 63)
        if op == "&":
            return a & b
        if op == "|":
            return a | b
        if op == "^":
            return a ^ b
        return int(bool(a and b) if op == "&&" else bool(a or b) if op == "||" else a == b if op == "==" else
                   a != b if op == "!=" else a <= b if op == "<=" else a >= b if op == ">=" else a < b if op == "<" else a > b)


def arith(sh, s):
    if "$" in s or "`" in s or '"' in s:
        s = sh.helper("A84SX").word(sh, s)
    return Maths(sh, s).all()
