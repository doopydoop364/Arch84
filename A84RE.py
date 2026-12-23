# A84RE: search patterns . [a-z] * + ? {2,3} ^ $ ( ) | \1 \w \b for grep, sed, less and [[ =~ ]] (Arch84
# module, lazily loaded). A pattern becomes a small program; matching keeps its own stack, because the
# calculator's is small, and never looks twice at the same place in the same state.
SPECIAL = "\\.[]*+?{}()|^$"
KINDS = {"digit": "0-9", "alpha": "a-zA-Z", "alnum": "a-zA-Z0-9", "upper": "A-Z", "lower": "a-z", "space": " \t",
         "blank": " \t", "xdigit": "0-9a-fA-F", "punct": "!-/:-@[-`{-~", "print": " -~", "graph": "!-~"}


class PatternError(Exception):
    pass


def isword(c):
    return c == "_" or c.isalpha() or c.isdigit()


def ranges(s):
    # "a-z_" -> [("a", "z"), ("_", "_")]
    out = []
    i = 0
    while i < len(s):
        if s[i + 1:i + 2] == "-" and i + 2 < len(s):
            out.append((s[i], s[i + 2]))
            i += 3
        else:
            out.append((s[i], s[i]))
            i += 1
    return out


class Pattern:
    # ere: + ? { } ( ) | work without a backslash (grep -E); without it they need one, as in plain grep
    def __init__(self, text, ere=False, fold=False):
        self.fold = fold
        self.t = text
        self.ere = ere
        self.i = 0
        self.n = 1          # groups, the whole match included
        self.p = []
        self.refs = False
        self.alt(0)
        if self.i < len(self.t):
            raise PatternError("Unmatched ) or \\)")
        self.p.append(("end",))

    def op(self):
        # the next token -> (kind, text): kind "op" for a working special character, "c" for a plain one
        t = self.t
        i = self.i
        if i >= len(t):
            return None
        c = t[i]
        if c == "\\":
            if i + 1 >= len(t):
                raise PatternError("Trailing backslash")
            d = t[i + 1]
            self.w = 2
            if d in "+?{}()|":
                return ("c", d) if self.ere else ("op", d)
            if d in "wWbB<>" or "1" <= d <= "9":
                return ("esc", d)
            return ("c", d)
        self.w = 1
        if c in ".[*^$":
            return ("op", c)
        if self.ere and c in "+?{}()|":
            return ("op", c)
        return ("c", c)

    def alt(self, depth):
        p = self.p
        start = len(p)
        ends = []
        while True:
            self.seq(depth)
            k = self.op()
            if k != ("op", "|"):
                break
            self.i += self.w
            # split before what came so far; a jump to the end after it
            self.shift(start, 1)
            p.insert(start, ("split", start + 1, len(p) + 2))
            ends.append(len(p))
            p.append(None)
            start = len(p)
        for e in ends:
            p[e] = ("jmp", len(p))

    def shift(self, start, by):
        # the code from start on moves by `by` places
        p = self.p
        for k in range(start, len(p)):
            x = p[k]
            if x is not None and x[0] in ("split", "jmp", "loop"):
                p[k] = (x[0],) + tuple([a + by if a >= start else a for a in x[1:]])

    def seq(self, depth):
        p = self.p
        first = True
        while True:
            k = self.op()
            if k is None or k == ("op", "|") or (k == ("op", ")") and depth):
                return
            start = len(p)
            kind, c = k
            if kind == "op" and c in "*+?{" and first and not (c == "{" and self.ere):
                kind = "c"                          # nothing to repeat: the character itself
                if c != "*" and not self.ere:
                    raise PatternError("Invalid preceding regular expression")
                if self.ere:
                    self.i += self.w                # grep -E ignores it
                    continue
            if kind == "op" and c == "^" and not self.ere and not first:
                kind = "c"
            if kind == "op" and c == "$" and not self.ere:
                r = self.t[self.i + 1:self.i + 3]
                if r and r != "\\)" and r != "\\|":
                    kind = "c"
            if kind == "op" and c == "}":
                kind = "c"
            if kind == "op" and c == ")":
                if self.ere:
                    kind = "c"
                else:
                    raise PatternError("Unmatched ) or \\)")
            self.i += self.w
            if kind == "c":
                p.append(("c", c.lower() if self.fold else c))
            elif kind == "esc":
                if c.isdigit():
                    if int(c) >= self.n:
                        raise PatternError("Invalid back reference")
                    p.append(("ref", int(c)))
                    self.refs = True
                elif c in "wW":
                    p.append(("set", c == "W", [("a", "z"), ("A", "Z"), ("0", "9"), ("_", "_")]))
                else:
                    p.append((c,))
            elif c == "[":
                p.append(self.bracket())
            elif c == "(":
                g = self.n
                self.n += 1
                p.append(("save", 2 * g))
                self.alt(depth + 1)
                if self.op() != ("op", ")"):
                    raise PatternError("Unmatched ( or \\(")
                self.i += self.w
                p.append(("save", 2 * g + 1))
            else:
                p.append((c,))                      # . ^ $
                if c == "^":
                    continue
            first = False
            self.repeats(start)

    def repeats(self, start):
        p = self.p
        while True:
            k = self.op()
            if k is None or k[0] != "op" or k[1] not in "*+?{":
                return
            self.i += self.w
            lo, hi = 0, None
            if k[1] == "+":
                lo = 1
            elif k[1] == "?":
                hi = 1
            elif k[1] == "{":
                e = self.t.find("}" if self.ere else "\\}", self.i)
                a, comma, b = self.t[self.i:e].partition(",") if e >= 0 else ("x", "", "")
                if not (a.isdigit() or (a == "" and comma)) or not (b == "" or b.isdigit()):
                    raise PatternError("Invalid content of \\{\\}")
                self.i = e + (1 if self.ere else 2)
                lo = int(a or "0")
                hi = lo if not comma else int(b) if b else None
                if lo > 99 or (hi is not None and (hi > 99 or hi < lo)):
                    raise PatternError("Invalid content of \\{\\}")
            body = p[start:]
            del p[start:]
            for n in range(lo):
                self.copy(body, start)
            if hi is None:
                s = len(p)
                p.append(None)
                self.copy(body, start)
                p.append(("loop", s))
                p[s] = ("split", s + 1, len(p))
            else:
                fix = []
                for n in range(hi - lo):
                    fix.append(len(p))
                    p.append(None)
                    self.copy(body, start)
                for s in fix:
                    p[s] = ("split", s + 1, len(p))

    def copy(self, body, start):
        by = len(self.p) - start
        for x in body:
            if x[0] in ("split", "jmp", "loop"):
                x = (x[0],) + tuple([a + by for a in x[1:]])
            self.p.append(x)

    def bracket(self):
        t = self.t
        i = self.i
        neg = t[i:i + 1] == "^"
        if neg:
            i += 1
        s = i
        out = []
        while True:
            if i >= len(t):
                raise PatternError("Unmatched [, [^, [:, [., or [=")
            if t[i] == "]" and i > s:
                break
            if t[i:i + 2] == "[:":
                e = t.find(":]", i)
                if e < 0 or t[i + 2:e] not in KINDS:
                    raise PatternError("Invalid character class name")
                out += ranges(KINDS[t[i + 2:e]])
                i = e + 2
            elif t[i + 1:i + 2] == "-" and t[i + 2:i + 3] not in ("", "]"):
                if t[i + 2] < t[i]:
                    raise PatternError("Invalid range end")
                out.append((t[i], t[i + 2]))
                i += 3
            else:
                out.append((t[i], t[i]))
                i += 1
        self.i = i + 1
        if self.fold:
            out += [(a.lower(), b.lower()) for a, b in out if a.isalpha() and b.isalpha()]
        return ("set", neg, out)

    def search(self, s, start=0):
        # -> [start, end, start of group 1, end of group 1 ...] of the first match, or None
        if self.fold:
            s = s.lower()
        p = self.p
        lit = p[0]
        while start <= len(s):
            if lit[0] == "c":                       # jump to where it can begin
                start = s.find(lit[1], start)
                if start < 0:
                    return None
            m = self.at(s, start)
            if m is not None:
                return m
            if lit[0] == "^":
                return None
            start += 1
        return None

    def at(self, s, start):
        p = self.p
        n = len(s)
        size = len(p)
        seen = None if self.refs else {}
        stack = [(0, start, [start, start] + [-1] * (2 * self.n - 2))]
        steps = 0
        best = None
        while stack:
            pc, i, g = stack.pop()
            while True:
                x = p[pc]
                k = x[0]
                if k == "split" or k == "loop":
                    steps += 1
                    if seen is not None:
                        key = pc + size * i
                        if key in seen:
                            break
                        seen[key] = 1
                    elif steps > 5000:
                        break
                    if k == "loop":
                        pc = x[1]
                        continue
                    stack.append((x[2], i, g))
                    pc = x[1]
                    continue
                if k == "end":
                    g = g[:]
                    g[1] = i
                    if best is None or i > best[1]:
                        best = g                    # the longest one, as grep does
                    if i == n or not stack:
                        return best
                    break
                if k == "jmp":
                    pc = x[1]
                    continue
                if k == "save":
                    g = g[:]
                    g[x[1]] = i
                elif k == "^":
                    if i != 0:
                        break
                elif k == "$":
                    if i != n:
                        break
                elif k == "ref":
                    a = g[2 * x[1]]
                    b = g[2 * x[1] + 1]
                    if a < 0 or b < 0 or s[i:i + b - a] != s[a:b]:
                        break
                    i += b - a
                elif k in "bB<>" and len(k) == 1:
                    l = i > 0 and isword(s[i - 1])
                    r = i < n and isword(s[i])
                    if not (l != r if k == "b" else l == r if k == "B" else r and not l if k == "<" else l and not r):
                        break
                else:
                    if i >= n:
                        break
                    c = s[i]
                    if k == "c":
                        if c != x[1]:
                            break
                    elif k == "set":
                        hit = False
                        for a, b in x[2]:
                            if a <= c <= b:
                                hit = True
                                break
                        if hit == x[1]:
                            break
                    i += 1
                pc += 1
        return best


def plain(text, ere=False):
    # is it only text, so that a simple search does?
    for c in text:
        if c in "\\.[*^$" or (ere and c in "+?{}()|"):
            return False
    return True
