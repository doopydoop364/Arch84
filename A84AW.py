# A84AW: awk, reading statements (Arch84 module, loaded by A84AK, gone before the program runs). Expressions are in A84AV.
from A84AV import AwkError, Expressions


class Reader(Expressions):
    def __init__(self, words):
        self.t = words
        self.i = 0
        self.locals = ()        # of the function that is being read
        self.fn = ""
        self.arrays = []        # "function number" of parameters that are arrays
        self.loops = []         # what `continue` has to do first in each loop around this place
        self.nogt = False       # `print a > "file"`: not a comparison
        self.passes = []        # (parameter of this function, parameter of the called one)
        self.out = []           # finished Python functions: [name, text]
        self.n = 0

    def k(self):
        return self.t[self.i][0]

    def isk(self, w):
        return self.t[self.i] == ("key", w)

    def take(self, k):
        if self.t[self.i][0] == k:
            self.i += 1
            return True
        return False

    def need(self, k):
        if not self.take(k):
            self.bad()

    def bad(self):
        raise AwkError("syntax error near '" + (self.t[self.i][1] or "end of line") + "'")

    def lines(self):
        while self.k() == "nl" or self.k() == ";":
            self.i += 1

    def nls(self):
        while self.k() == "nl":
            self.i += 1

    # ---- the program
    def program(self):
        self.lines()
        while self.k() != "":
            t = self.t[self.i]
            if t == ("key", "function") or t == ("key", "func"):
                self.i += 1
                self.function()
            else:
                self.rule()
            self.lines()
        return self.out

    def add(self, kind, body):
        self.n += 1
        self.out.append((kind, "def r%d():\n" % self.n + "\n".join(body) + "\n", self.n))

    def rule(self):
        if self.isk("BEGIN") or self.isk("END"):
            w = self.t[self.i][1]
            self.i += 1
            self.add(w, self.block(" "))
            return
        c = d = None
        if self.k() != "{":
            c = self.truth(self.expr())
            if self.take(","):
                self.nls()
                d = self.truth(self.expr())
        body = self.block("  ") if self.k() == "{" else ["  P_((R.get(0),))"]
        if d is not None:
            # from a line where c is true to one where d is
            k = "%d" % self.n
            body = [" if not Q_.get(%s):" % k, "  if not %s:return" % c, "  Q_[%s]=1" % k, " if %s:Q_[%s]=0" % (d, k), " if 1:"] + body
        else:
            body = [" if %s:" % (c or "1")] + body
        self.add("", body)

    def function(self):
        name = self.t[self.i][1]
        if self.k() not in ("name", "call"):
            self.bad()
        self.i += 1
        self.need("(")
        p = []
        while self.k() == "name":
            p.append(self.t[self.i][1])
            self.i += 1
            if self.take(","):
                self.nls()
        self.need(")")
        self.nls()
        self.locals = p
        self.fn = name
        b = self.block(" ")
        self.locals = ()
        self.fn = ""
        self.out.append(("f", "def f_%s(*a):\n L=dict(zip(%r,a))\n" % (name, tuple(p)) + "\n".join(b) + "\n", 0))

    # ---- statements: lists of Python lines, `d` is the space in front
    def block(self, d):
        self.need("{")
        out = []
        self.lines()
        while self.k() != "}":
            if self.k() == "":
                self.bad()
            out += self.statement(d)
            self.lines()
        self.i += 1
        return out or [d + "pass"]

    def end(self):
        if self.k() == ";" or self.k() == "nl":
            self.i += 1
        elif self.k() != "}":
            self.bad()

    def body(self, d, cont=None):
        self.nls()
        if cont is not None:
            self.loops.append(cont)
        if self.k() == ";":
            self.i += 1
            b = [d + "pass"]
        else:
            b = self.statement(d)
        if cont is not None:
            self.loops.pop()
        return b

    def cond(self):
        self.need("(")
        c = self.truth(self.expr())
        self.need(")")
        return c

    def statement(self, d):
        k, w = self.t[self.i]
        if k == "{":
            return self.block(d)
        if k != "key" or w in ("getline",):
            b = [d + self.expr()[0]]
            self.end()
            return b
        self.i += 1
        if w == "if":
            b = [d + "if " + self.cond() + ":"] + self.body(d + " ")
            i = self.i
            self.lines()
            if self.isk("else"):
                self.i += 1
                return b + [d + "else:"] + self.body(d + " ")
            self.i = i
            return b
        if w == "while":
            return [d + "while " + self.cond() + ":", d + " W_()"] + self.body(d + " ", [])
        if w == "do":
            # (the condition is needed for `continue`, before it is read)
            stop = []
            b = self.body(d + " ", stop)
            self.lines()
            if not self.isk("while"):
                self.bad()
            self.i += 1
            c = "if not %s:break" % self.cond()
            self.end()
            b = [l[:l.rfind("continue#")] + c + "\n" + l[:len(l) - len(l.lstrip())] + "continue" if l.endswith("continue#%d" % id(stop)) else l for l in b]
            b = [l.replace("#%d" % id(stop), "") for l in b]
            return [d + "while 1:", d + " W_()"] + b + [d + " " + c]
        if w == "for":
            return self.loop(d)
        if w == "break":
            self.end()
            return [d + "break"]
        if w == "continue":
            self.end()
            if not self.loops:
                raise AwkError("`continue' is not in a loop")
            c = self.loops[-1]
            if c == []:
                return [d + "continue#%d" % id(c)]      # (the mark is for `do`; to Python it is a comment)
            return [d + c[0], d + "continue"]
        if w == "next":
            self.end()
            return [d + ("raise Next_()" if self.fn else "return 1")]
        if w == "exit" or w == "return":
            v = "None"
            if self.k() not in (";", "nl", "}"):
                v = self.expr()[0]
            self.end()
            return [d + "return " + v if w == "return" else d + "raise Exit_(" + v + ")"]
        if w == "delete":
            a = self.array(self.t[self.i][1])
            self.i += 1
            b = d + a + ".clear()"
            if self.take("["):
                b = d + a + ".pop(" + self.key("]") + ",0)"
            self.end()
            return [b]
        if w == "print" or w == "printf":
            return self.show(d, w)
        self.i -= 1
        self.bad()

    def loop(self, d):
        self.need("(")
        t = self.t
        i = self.i
        if t[i][0] == "name" and t[i + 1] == ("key", "in") and t[i + 2][0] == "name" and t[i + 3][0] == ")":
            self.i += 4
            v = self.place(t[i][1])
            return [d + "for k_ in list(%s):" % self.array(t[i + 2][1]), d + " %s[%s]=k_;W_()" % v] + self.body(d + " ", [])
        a = "" if self.k() == ";" else self.simple()
        self.need(";")
        self.nls()
        c = "1" if self.k() == ";" else self.truth(self.expr())
        self.need(";")
        self.nls()
        s = "" if self.k() == ")" else self.simple()
        self.need(")")
        b = self.body(d + " ", [s] if s else [])
        return ([d + a] if a else []) + [d + "while " + c + ":", d + " W_()"] + b + ([d + " " + s] if s else [])

    def simple(self):
        return self.expr()[0]

    def show(self, d, w):
        a = []
        self.nogt = True
        while self.k() not in (";", "nl", "}", ">", ">>", "|"):
            e = self.expr()
            if e[1] == "g":
                a += e[2]
            else:
                a.append(e)
            if not self.take(","):
                break
            self.nls()
        self.nogt = False
        to = ""
        if self.k() in (">", ">>", "|"):
            o = self.k()
            self.i += 1
            to = ",%r,%s" % (o, self.text(self.concat()))
        self.end()
        if w == "printf":
            if not a:
                raise AwkError("printf: no format")
            return [d + "O_(X_(%s)%s)" % (",".join([self.text(a[0])] + [x[0] for x in a[1:]]), to)]
        if not a:
            return [d + "P_((R.get(0),)%s)" % to]
        return [d + "P_((%s,)%s)" % (",".join([x[0] for x in a]), to)]


def translate(words):
    # -> ([(when, Python text, number)], the parameters that are arrays)
    r = Reader(words)
    out = r.program()
    more = True
    while more:                 # a parameter that is handed on to a function that wants an array is one too
        more = False
        for a, b in r.passes:
            if b in r.arrays and a not in r.arrays:
                r.arrays.append(a)
                more = True
    return out, r.arrays


OWN = (Reader, globals())     # for A84CD.empty
