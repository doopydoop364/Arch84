# A84QA: smart notes - the answers beside the lines of a text (Arch84 module, lazily loaded by `edit` and `cas -n`).
# A line NAME = SUM gives the name a value, a line that ends with = asks for one; everything else is text.
# The answers are never part of the file.
LONG = 300          # characters of one sum with everything put in


def words(s):
    # "2 rate*x" -> ["2", " ", "rate", "*", "x"]
    r = []
    i = 0
    while i < len(s):
        j = i + 1
        c = s[i]
        if c.isalpha() or c == "_":
            while j < len(s) and (s[j].isalpha() or s[j].isdigit() or s[j] == "_"):
                j += 1
        elif c.isdigit() or c == ".":
            while j < len(s) and (s[j].isdigit() or s[j] == "."):
                j += 1
        r.append(s[i:j])
        i = j
    return r


def ask(line):
    # (name or "", the sum), or None for text
    a = line.strip()
    i = a.find("=")
    if i < 1:
        return None
    if i == len(a) - 1:
        return "", a[:i]
    w = words(a[:i].strip())
    if len(w) == 1 and (w[0][0].isalpha() or w[0][0] == "_") and "=" not in a[i + 1:]:
        return w[0], a[i + 1:]
    return None


class Note:
    def __init__(self, C):
        self.C = C
        self.seen = {}          # a sum with everything put in: (what is shown, its value as text)

    def fill(self, s, known):
        # the values in the place of the names; None: a word that is no name, so this is text
        out = ""
        w = words(s)
        for i in range(len(w)):
            t = w[i]
            if t in known:
                t = known[t]
                if t is None:
                    return None
                t = "(" + t + ")"
            elif t == "%":
                t = "/100"
            elif t[0].isalpha() or t[0] == "_":
                if len(t) > 1 and t not in self.C.NAMES or t == "ans" or t == "d" and w[i + 1:i + 2] == ["("]:
                    return None
            if t[:1].isalpha() and out[-1:].isalpha():
                out += " "
            out += t
        return out if out.strip() else None

    def work(self, s):
        C = self.C
        if len(s) > LONG:
            return "? too long", None
        C.ANS[0] = ({}, C.ONE)
        C.forget()                      # (functions of the line before)
        try:
            a = C.read(s)
            v = C.show(a)
            t = "= " + v + C.dec(a)
            if C.isnum(a[0]) and C.isnum(a[1]) and a[1] != C.ONE:
                k = a[1][()]
                for p in (2, 5):
                    while k % p == 0:
                        k //= p
                if k == 1:              # 3/10 is 0.3
                    t = "= %.10g" % C.value(a, {})
            return t, v
        except C.Bad as e:
            return "? " + str(e), None
        except (ZeroDivisionError, ValueError, OverflowError):
            return "? not possible", None
        except (MemoryError, RuntimeError):
            return "? too long", None

    def answers(self, lines):
        # for each line what stands beside it: "" for text
        known = {}
        new = {}
        out = []
        for ln in lines:
            q = ask(ln)
            t = ""
            if q:
                s = self.fill(q[1], known)
                v = None
                if s is not None:
                    r = self.seen.get(s) or new.get(s) or self.work(s)
                    new[s] = r
                    t, v = r
                    if q[0] and t[:2] == "= " and t[2:].replace(" ", "") == q[1].replace(" ", ""):
                        t = ""          # x = 5 needs no answer
                if q[0]:
                    known[q[0]] = v
            out.append(t)
        self.seen = new
        return out
