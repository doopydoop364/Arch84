# A84SL: the shell language, part 1 (Arch84 module, loaded the first time it is used): if, for, while,
# until, case, functions, { }, ( ), (( )), [[ ]], ! and here-documents. The text is read into a small
# tree, run by A84SR; plain commands stay text.
from A84PE import More, ParseError, isname, skip

SEP = " \t\n;|&()<>'\"$\\`"
OPENERS = ("if", "for", "while", "until", "case", "{", "function", "[[")


class Reader:
    def __init__(self, s, more):
        self.s = s
        self.i = 0
        self.more = more

    def fill(self):
        t = self.more() if self.more is not None else None
        if t is None:
            raise ParseError("syntax error: unexpected end of file")
        self.s += "\n" + t

    def blank(self, lines=False):
        # skip spaces and comments (and, with lines, new lines; then something must follow)
        while True:
            c = self.s[self.i:self.i + 1]
            if c == "" and lines:
                self.fill()
            elif c == " " or c == "\t" or (c == "\n" and lines):
                self.i += 1
            elif c == "\\" and self.s[self.i + 1:self.i + 2] == "\n":
                self.i += 2
            elif c == "#":
                self.i = self.s.find("\n", self.i)
                if self.i < 0:
                    self.i = len(self.s)
            else:
                return c

    def word(self):
        # the plain word that starts here ("" when it is quoted or an operator); does not move
        k = self.i
        while k < len(self.s) and self.s[k] not in SEP:
            k += 1
        return self.s[self.i:k]

    def bad(self):
        w = self.word() or self.s[self.i:self.i + 1].replace("\n", "newline")
        raise ParseError("syntax error near " + (w or "end of file"))

    def expect(self, w):
        self.blank(True)
        if not self.s.startswith(w, self.i) or (isname(w[0]) and self.word() != w):
            self.bad()
        self.i += len(w)

    def commands(self, ends):
        # [(command, connector), ...] up to one of the words in ends (which is not read)
        out = []
        conn = None
        while True:
            c = self.blank(bool(ends) or conn in ("&&", "||"))
            if c == "\n":
                self.i += 1
                continue
            if c == "":
                return out
            if ends and conn not in ("&&", "||"):
                if self.word() in ends or (c in ends) or (";;" in ends and self.s[self.i:self.i + 2] in (";;", ";&")):
                    if not out and ends != ("esac", ";;"):
                        self.bad()
                    return out
            if conn != "&&" and conn != "||":
                k = len(out)            # (the list that a `&` puts in the background)
                at = self.i
            out.append((self.pipeline(), conn))
            c = self.blank()
            two = self.s[self.i:self.i + 2]
            conn = ";"
            if two == "&&" or two == "||":
                conn = two
                self.i += 2
            elif two == ";;" or two == ";&":
                if ";;" not in ends:
                    self.bad()
            elif c == ";" or c == "\n":
                self.i += 1
            elif c == "&":
                out[k:] = [(("&", out[k:], " ".join(self.s[at:self.i].split())), out[k][1])]
                self.i += 1
            elif c != "" and c not in ends:
                self.bad()

    def pipeline(self):
        neg = False
        while self.word() == "!":
            neg = not neg
            self.i += 1
            self.blank(True)
        stages = []
        while True:
            stages.append(self.command())
            if self.blank() != "|" or self.s[self.i + 1:self.i + 2] == "|":
                break
            self.i += 1
            if self.s[self.i:self.i + 1] == "&":       # |& : errors too
                self.i += 1
                x = stages[-1]                          # (behind its own redirections, as in > c |& cat)
                stages[-1] = x + " 2>&1" if isinstance(x, str) else ("redir", x[1], x[2] + " 2>&1") if x[0] == "redir" else ("redir", x, "2>&1")
            self.blank(True)
        if not neg:
            if len(stages) == 1:
                return stages[0]
            for x in stages:
                if not isinstance(x, str):
                    break
            else:
                return " | ".join(stages)
        return ("|", neg, stages)

    def command(self):
        c = self.blank()
        w = self.word()
        if c == "(" or w in OPENERS:
            node = self.compound(c, w)
            if node[0] == "def":
                return node
            t = self.raw(";|&()\n").strip()
            return ("redir", node, t) if t else node
        if w and isname(w[0]) and "=" not in w:
            k = self.i
            self.i += len(w)
            if self.blank() == "(":
                self.i += 1
                self.expect(")")
                self.blank(True)
                return ("def", w, self.command())
            self.i = k
        t = self.raw(";|&()\n").strip()
        if t == "":
            self.bad()
        return t

    def compound(self, c, w):
        s = self.s
        if s.startswith("((", self.i):
            return ("((", self.double())
        self.i += len(w) or 1
        if c == "(":
            b = self.commands((")",))
            self.expect(")")
            return ("(", b)
        if w == "{":
            b = self.commands(("}",))
            self.expect("}")
            return ("{", b)
        if w == "[[":
            t = []
            while True:
                c = self.blank(True)
                if self.word() == "]]":
                    self.i += 2
                    return ("[[", t)
                two = self.s[self.i:self.i + 2]
                if two == "&&" or two == "||" or c in "()<>":
                    t.append(two if two in ("&&", "||") else c)
                    self.i += len(t[-1])
                else:
                    t.append(self.raw(" \t\n()|&<>"))
                    if t[-1] == "=~":
                        # a pattern: ( ) | belong to it, and spaces inside ( )
                        self.blank()
                        t.append("")
                        d = 0
                        while self.i < len(self.s):
                            t[-1] += self.raw(" \t\n()")
                            c = self.s[self.i:self.i + 1]
                            d += 1 if c == "(" else -1 if c == ")" else 0
                            if d < 0 or c == "" or c == "\n" or (d == 0 and c in " \t"):
                                break
                            t[-1] += c
                            self.i += 1
        if w == "function":
            self.blank()
            w = self.word()
            self.i += len(w)
            if self.blank(True) == "(":
                self.i += 1
                self.expect(")")
                self.blank(True)
            return ("def", w, self.command())
        if w == "if":
            arms = []
            other = None
            while True:
                cond = self.commands(("then",))
                self.expect("then")
                arms.append((cond, self.commands(("elif", "else", "fi"))))
                w = self.word()
                self.i += len(w)
                if w == "else":
                    other = self.commands(("fi",))
                    self.expect("fi")
                if w != "elif":
                    return ("if", arms, other)
        if w == "while" or w == "until":
            cond = self.commands(("do",))
            return (w, cond, self.body())
        self.blank()
        if w == "for":
            if self.s.startswith("((", self.i):
                p = self.double().split(";")
                if len(p) != 3:
                    self.bad()
                if self.blank(True) == ";":
                    self.i += 1
                return ("for((", p, self.body())
            name = self.word()
            if name == "" or not isname(name[0]) or name[0].isdigit():
                self.bad()
            self.i += len(name)
            words = '"$@"'
            self.blank(True)
            if self.word() == "in":
                self.i += 2
                words = self.raw(";\n&|()")
            if self.blank(True) == ";":
                self.i += 1
            return ("for", name, words, self.body())
        subject = self.raw(" \t\n;")
        self.expect("in")
        arms = []
        while True:
            c = self.blank(True)
            if self.word() == "esac":
                self.i += 4
                return ("case", subject, arms)
            if c == "(":
                self.i += 1
            pats = []
            while True:
                self.blank()
                pats.append(self.raw(" \t|)\n"))
                c = self.blank()
                self.i += 1
                if c == ")":
                    break
                if c != "|":
                    self.i -= 1
                    self.bad()
            b = self.commands(("esac", ";;"))
            for e in (";;&", ";;", ";&", ""):       # "": esac, the last arm needs none
                if self.s.startswith(e, self.i):
                    break
            self.i += len(e)
            arms.append((pats, b, e))

    def body(self):
        self.expect("do")
        b = self.commands(("done",))
        self.expect("done")
        return b

    def double(self):
        # ((...)): the text inside
        while True:
            try:
                k = skip("$" + self.s[self.i:], 0) - 1 + self.i
                break
            except More:
                self.fill()
        t = self.s[self.i + 2:k - 2]
        self.i = k
        return t

    def raw(self, stops):
        # text up to an unquoted character of stops, as it stands; here-documents become <<< TEXT
        out = []
        while self.i < len(self.s):
            s = self.s
            i = self.i
            c = s[i]
            k = i + 1
            if c == "'" or c == '"' or c == "$" or c == "`":
                try:
                    k = skip(s, i) if c == "$" or c == "`" else quoted(s, i)
                except More:
                    self.fill()
                    continue
            elif c == "\\":
                if k >= len(s):
                    self.fill()
                    continue
                k += 1
            elif c == "(" and ";" in stops and s[i - 1:i] == "=":       # NAME=(...)
                try:
                    k = skip("$" + s[i:], 0) - 1 + i
                except More:
                    self.fill()
                    continue
            elif c == "&" and (s[k:k + 1] == ">" or s[i - 1:i] == ">"):
                pass
            elif c == "#" and (i == 0 or s[i - 1] in " \t\n"):
                self.blank()
                continue
            elif c in stops:
                break
            elif c == "<" and s[k:k + 1] == "<":
                if s[k + 1:k + 2] != "<":
                    out.append(self.here())
                    continue
                k += 2
            out.append(s[i:k])
            self.i = k
        return "".join(out)

    def here(self):
        # <<WORD or <<-WORD: its lines leave the text and come back as a marked <<<
        self.i += 2
        tabs = self.s[self.i:self.i + 1] == "-"
        if tabs:
            self.i += 1
        self.blank()
        w = self.raw(" \t\n;|&<>()")
        end = w.replace("'", "").replace('"', "").replace("\\", "")
        if end == "":
            self.bad()
        a = self.s.find("\n", self.i)
        while a < 0:
            a = len(self.s)
            self.fill()
        k = a + 1
        body = []
        while True:
            e = self.s.find("\n", k)
            ln = self.s[k:] if e < 0 else self.s[k:e]
            if tabs:
                while ln[:1] == "\t":
                    ln = ln[1:]
            if ln == end:
                break
            body.append(ln + "\n")
            if e < 0:
                k = len(self.s) + 1
                self.fill()
            else:
                k = e + 1
        self.s = self.s[:a] + (self.s[e:] if e >= 0 else "")
        t = "".join(body)
        if w != end:            # a quoted word: nothing in it is expanded
            return "<<<\x1f'" + t.replace("'", "'\\''") + "'"
        out = []
        i = 0
        while i < len(t):
            c = t[i]
            k = i + 1
            if c == "$" or c == "`":
                k = skip(t, i)
                c = t[i:k]
            elif c == "\\" and t[k:k + 1] in ("$", "`", "\\", "\n"):
                k += 1
                c = t[i:k]
            elif c == "\\" or c == '"':
                c = "\\" + c
            out.append(c)
            i = k
        return '<<<\x1f"' + "".join(out) + '"'


def quoted(s, i):
    # the index after the '...' or "..." that starts at i
    q = s[i]
    k = i + 1
    while k < len(s):
        c = s[k]
        if c == q:
            return k + 1
        if q == '"' and (c == "`" or (c == "$" and s[k + 1:k + 2] != "'")):
            k = skip(s, k)
            continue
        if q == '"' and c == "\\":
            k += 1
        k += 1
    raise More("unterminated quote")
