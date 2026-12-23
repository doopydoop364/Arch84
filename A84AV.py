# A84AV: awk, reading expressions (Arch84 module, loaded with A84AW and gone before the program runs). Every part of
# an expression is (code, kind, place): kind "n" number, "s" string, "d" either (a field, a variable), "g" a list in
# brackets; place (dictionary, key) when it can be assigned to.


class AwkError(Exception):
    pass


class Expressions:
    # ---- expressions
    def num(self, e):
        return e[0] if e[1] == "n" else "N_(" + e[0] + ")"

    def text(self, e):
        return e[0] if e[1] == "s" else "S_(" + e[0] + ")"

    def truth(self, e):
        if e[1] == "g":
            self.bad()
        return "T_(" + e[0] + ")" if e[1] == "d" else "(" + e[0] + ("!='')" if e[1] == "s" else ")")

    def place(self, name):
        if name == "NF":
            return ("R", "'NF'")
        return ("L" if name in self.locals else "V", repr(name))

    def array(self, name):
        if name in self.locals:
            t = self.fn + " %d" % list(self.locals).index(name)
            if t not in self.arrays:
                self.arrays.append(t)
        return "D_(%s,%r)" % ("L" if name in self.locals else "V", name)

    def key(self, close):
        a = [self.text(self.expr())]
        while self.take(","):
            self.nls()
            a.append(self.text(self.expr()))
        self.need(close)
        return "+V['SUBSEP']+".join(a)

    def expr(self):
        a = self.choice()
        k = self.k()
        if a[2] and a[1] != "g" and k in ("=", "+=", "-=", "*=", "/=", "%=", "^="):
            self.i += 1
            self.nls()
            b = self.expr()
            if b[1] == "g":
                self.bad()
            if k == "=":
                return ("A_(%s,%s,%s)" % (a[2][0], a[2][1], b[0]), b[1], None)
            return ("U_(%s,%s,%r,%s)" % (a[2][0], a[2][1], k[0], self.num(b)), "n", None)
        return a

    def choice(self):
        a = self.oror()
        if self.k() == "?":
            self.i += 1
            self.nls()
            b = self.expr()
            self.nls()
            self.need(":")
            self.nls()
            c = self.expr()
            return ("(%s if %s else %s)" % (b[0], self.truth(a), c[0]), b[1] if b[1] == c[1] else "d", None)
        return a

    def oror(self):
        a = self.andand()
        while self.k() == "||":
            self.i += 1
            self.nls()
            a = ("(1 if %s or %s else 0)" % (self.truth(a), self.truth(self.andand())), "n", None)
        return a

    def andand(self):
        a = self.member()
        while self.k() == "&&":
            self.i += 1
            self.nls()
            a = ("(1 if %s and %s else 0)" % (self.truth(a), self.truth(self.member())), "n", None)
        return a

    def member(self):
        a = self.like()
        while self.isk("in"):
            self.i += 1
            k = "+V['SUBSEP']+".join([self.text(x) for x in a[2]]) if a[1] == "g" else self.text(a)
            a = ("(1 if %s in %s else 0)" % (k, self.array(self.t[self.i][1])), "n", None)
            self.i += 1
        return a

    def pattern(self):
        # the right side of ~, or an argument that is a pattern
        if self.k() == "re":
            self.i += 1
            return repr(self.t[self.i - 1][1])
        return self.text(self.compare())

    def like(self):
        a = self.compare()
        while self.k() in ("~", "!~"):
            o = self.k()
            self.i += 1
            a = ("(1 if %sM_(%s,%s) else 0)" % ("not " if o == "!~" else "", self.text(a), self.pattern()), "n", None)
        return a

    def compare(self):
        a = self.concat()
        while self.k() == "|" and self.t[self.i + 1] == ("key", "getline"):
            self.i += 2
            a = self.getline("%s,1" % self.text(a))
        o = self.k()
        if o in ("<", "<=", "==", "!=", ">=") or o == ">" and not self.nogt:
            self.i += 1
            b = self.concat()
            if a[1] == "g" or b[1] == "g":
                self.bad()
            if a[1] == "s" or b[1] == "s":
                c = self.text(a) + o + self.text(b)
            elif a[1] == "n" and b[1] == "n":
                c = a[0] + o + b[0]
            else:
                c = "C_(" + a[0] + "," + b[0] + ")" + o + "0"
            return ("(1 if " + c + " else 0)", "n", None)
        return a

    def concat(self):
        a = self.sum()
        b = [a]
        while self.k() in ("num", "str", "name", "call", "func", "func0", "$", "(", "++", "--", "re"):
            b.append(self.sum())
        if len(b) == 1:
            return a
        return ("(" + "+".join([self.text(x) for x in b]) + ")", "s", None)

    def sum(self):
        a = self.product()
        while self.k() in ("+", "-"):
            o = self.k()
            self.i += 1
            a = ("(" + self.num(a) + o + self.num(self.product()) + ")", "n", None)
        return a

    def product(self):
        a = self.unary()
        while self.k() in ("*", "/", "%"):
            o = self.k()
            self.i += 1
            b = self.num(self.unary())
            a = ("(" + self.num(a) + "*" + b + ")" if o == "*" else "B_(%s,%r,%s)" % (self.num(a), o, b), "n", None)
        return a

    def unary(self):
        o = self.k()
        if o == "!":
            self.i += 1
            return ("(0 if " + self.truth(self.unary()) + " else 1)", "n", None)
        if o == "-" or o == "+":
            self.i += 1
            return ("(" + o + self.num(self.unary()) + ")", "n", None)
        return self.power()

    def power(self):
        a = self.step()
        if self.k() == "^":
            self.i += 1
            b = self.unary() if self.k() in ("-", "+", "!") else self.power()
            a = ("B_(%s,'^',%s)" % (self.num(a), self.num(b)), "n", None)
        return a

    def step(self):
        o = self.k()
        if o in ("++", "--"):
            self.i += 1
            a = self.primary()
            if not a[2]:
                self.bad()
            return ("I_(%s,%s,%s1,0)" % (a[2][0], a[2][1], o[0]), "n", None)
        a = self.primary()
        o = self.k()
        if o in ("++", "--") and a[2] and a[1] != "g":
            self.i += 1
            return ("I_(%s,%s,%s1,1)" % (a[2][0], a[2][1], o[0]), "n", None)
        return a

    def getline(self, src):
        p = ("None", "0")
        if self.k() in ("name", "$"):
            p = self.primary()[2]
        if src == "" and self.take("<"):
            src = self.text(self.primary()) + ",0"
        return ("G_(%s,%s%s)" % (p[0], p[1], "," + src if src else ""), "n", None)

    def primary(self):
        k, w = self.t[self.i]
        self.i += 1
        if k == "num":
            return (w if w.isdigit() else repr(float(w)), "n", None)
        if k == "str":
            return (repr(w), "s", None)
        if k == "re":
            return ("(1 if M_(S_(R.get(0)),%r) else 0)" % w, "n", None)
        if k == "$":
            if self.k() in ("++", "--"):
                e = self.step()
            elif self.k() == "-":
                e = self.unary()
            else:
                e = self.primary()
            p = ("R", e[0] if e[0].isdigit() else "int(" + self.num(e) + ")")
            return ("R.get(" + p[1] + ")", "d", p)
        if k == "(":
            gt = self.nogt
            self.nogt = False
            self.nls()
            e = self.expr()
            if self.k() == ",":
                a = [e]
                while self.take(","):
                    self.nls()
                    a.append(self.expr())
                e = ("", "g", a)
            self.nls()
            self.need(")")
            self.nogt = gt
            return e if e[1] == "g" else ("(" + e[0] + ")", e[1], None)
        if k == "name":
            if self.take("["):
                a = self.array(w)
                p = (a, self.key("]"))
                return ("E_(%s,%s)" % p, "d", p)
            p = self.place(w)
            return (p[0] + ".get(" + p[1] + ")", "d", p)
        if k == "call":
            self.i += 1
            a = []
            while not self.take(")"):
                n, x = self.t[self.i]
                if n == "name" and self.t[self.i + 1][0] in (",", ")"):
                    self.i += 1
                    p = self.place(x)
                    if x in self.locals:
                        self.passes.append((self.fn + " %d" % list(self.locals).index(x), w + " %d" % len(a)))
                    a.append("Y_(%s,%s,'%s %d')" % (p[0], p[1], w, len(a)))
                else:
                    a.append(self.expr()[0])
                if self.take(","):
                    self.nls()
                elif self.k() != ")":
                    self.bad()
            return ("f_" + w + "(" + ",".join(a) + ")", "d", None)
        if k == "func0":
            if w != "length":
                self.i -= 1
                self.bad()
            return ("len(S_(R.get(0)))", "n", None)
        if k == "func":
            return self.builtin(w)
        if (k, w) == ("key", "getline"):
            return self.getline("")
        self.i -= 1
        self.bad()

    def builtin(self, w):
        gt = self.nogt
        self.nogt = False
        self.need("(")
        a = []
        while not self.take(")"):
            n, x = self.t[self.i]
            if n == "name" and self.t[self.i + 1][0] in (",", ")") and len(a) == (1 if w == "split" else 2 if w == "match" else 9):
                self.i += 1
                a.append((self.array(x), "a", None))
            elif w == "length" and n == "name" and self.t[self.i + 1][0] == ")":
                self.i += 1
                p = self.place(x)
                a.append(("%s.get(%s)" % p, "d", None))
            elif n == "re" and (w in ("sub", "gsub", "gensub") and not a or w == "match" and len(a) == 1 or w == "split" and len(a) == 2) \
                    and self.t[self.i + 1][0] in (",", ")"):
                self.i += 1
                a.append((repr(x) if w != "split" else "(%r,)" % x, "s", None))
            else:
                a.append(self.expr())
            self.nls()
            if self.take(","):
                self.nls()
            elif self.k() != ")":
                self.bad()
        self.nogt = gt
        if w == "sub" or w == "gsub":
            if len(a) < 2:
                raise AwkError(w + ": two arguments are needed")
            p = a[2][2] if len(a) > 2 else ("R", "0")
            if not p:
                p = ("{0:%s}" % a[2][0], "0")
            return ("Z_(%s,%s,%d,%s,%s)" % (self.text(a[0]), self.text(a[1]), w == "gsub", p[0], p[1]), "n", None)
        if w == "sprintf":
            return ("X_(%s)" % ",".join([self.text(a[0])] + [x[0] for x in a[1:]]), "s", None)
        if w == "length" and not a:
            return ("len(S_(R.get(0)))", "n", None)
        return ("H_(%r%s)" % (w, "".join(["," + x[0] for x in a])), "s" if w in ("substr", "tolower", "toupper", "gensub", "strftime") else "n", None)


OWN = (Expressions, globals())     # for A84CD.empty
