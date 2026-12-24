# CAS84, the algebra (no screen, no keys: ui.py). On the TI-84 Evo it runs in the Python App without anything else.
#
# A value is a fraction (N, D) of two polynomials with whole numbers. A polynomial is {monomial: number}, a
# monomial is a sorted tuple of (block, power). A block is a letter, or a function of a value such as sin(2x).
import math

ONE = {(): 1}
FUN = {}                # "sin(2x)": ("sin", the value inside)
NAMES = ("sqrt", "asin", "acos", "atan", "sin", "cos", "tan", "log", "ln", "exp", "abs", "ans", "pi")
ANS = [({}, ONE)]


OUT = []


def tell(t):
    # the answer, line by line: the screen or the text version shows them
    OUT.extend(t.split("\n"))


STEPS = [False]
NOTE = "\x02"           # in front of a line: words of a step
WORK = "\x03"           # a formula of a step


def step(words, *formulas):
    if STEPS[0]:
        if words:
            OUT.append(NOTE + words)
        for f in formulas:
            if WORK + f not in OUT[-1:]:
                OUT.append(WORK + f)


class Bad(Exception):
    pass


def gcd(a, b):
    while b:
        a, b = b, a % b
    return abs(a)


# ---- polynomials
def padd(p, q, k=1):
    r = dict(p)
    for m in q:
        c = r.get(m, 0) + k * q[m]
        if c:
            r[m] = c
        else:
            r.pop(m, None)
    return r


def mono(a, b):
    r = dict(a)
    for x, n in b:
        r[x] = r.get(x, 0) + n
    return tuple(sorted([(x, r[x]) for x in r if r[x]]))


def pmul(p, q):
    if len(p) * len(q) > 3000:
        raise Bad("too long")
    r = {}
    for a in p:
        for b in q:
            m = mono(a, b)
            c = r.get(m, 0) + p[a] * q[b]
            if c:
                r[m] = c
            else:
                r.pop(m, None)
    return r


def ppow(p, n):
    r = ONE
    for i in range(n):
        r = pmul(r, p)
    return r


def blocks(p):
    return set([x for m in p for x, n in m])


def content(p):
    g = 0
    for m in p:
        g = gcd(g, p[m])
    return g or 1


def pdiv(p, k):
    return dict([(m, p[m] // k) for m in p])


def isnum(p):
    return not p or list(p) == [()]


def up(p, x):
    # the numbers in front of 1, x, x^2 ... as polynomials
    r = []
    for m in p:
        n = dict(m).get(x, 0)
        while len(r) <= n:
            r.append({})
        r[n][tuple([t for t in m if t[0] != x])] = p[m]
    return r or [{}]


def coefs(p, x):
    # the same as whole numbers; None when there is something else in p
    if blocks(p) - {x}:
        return None
    return [c.get((), 0) for c in up(p, x)]


def poly(c, x):
    return dict([(((x, i),) if i else (), c[i]) for i in range(len(c)) if c[i]])


def trim(c):
    while len(c) > 1 and not c[-1]:
        c.pop()
    g = 0
    for k in c:
        g = gcd(g, k)
    return [k // (g or 1) for k in c]


def ldiv(a, b):
    # whole number lists: a / b when it comes out even, else None
    a = list(a)
    q = [0] * max(1, len(a) - len(b) + 1)
    for i in range(len(a) - len(b), -1, -1):
        k = a[i + len(b) - 1]
        if k % b[-1]:
            return None
        k //= b[-1]
        q[i] = k
        for j in range(len(b)):
            a[i + j] -= k * b[j]
    return None if any(a) else q


def lgcd(a, b):
    a = trim(list(a))
    b = trim(list(b))
    if len(a) < len(b):
        a, b = b, a
    while len(b) > 1 or b[0]:
        while len(a) >= len(b) and any(a):
            g = gcd(a[-1], b[-1])
            s = b[-1] // g
            k = a[-1] // g
            d = len(a) - len(b)
            a = [s * v for v in a]
            for j in range(len(b)):
                a[d + j] -= k * b[j]
            a.pop()
            a = trim(a or [0])
        a, b = b, a
        if len(b) == 1 and b[0] and len(a) > 1:
            return [1]
    return a


# ---- values
def frac(n, d):
    # shortest form
    if not d:
        raise Bad("divide by zero")
    if not n:
        return {}, ONE
    n, d = square(n, d)
    if not d:
        raise Bad("divide by zero")
    if not n:
        return {}, ONE
    if len(d) == 1:                         # no root below: 1/sqrt(2)
        for x, k in list(d)[0]:
            if x in FUN and FUN[x][0] == "sqrt":
                return frac(pmul(n, {((x, 1),): 1}), pmul(d, {((x, 1),): 1}))
    elif len(d) == 2 and [x for x in blocks(d) if x[:5] == "sqrt("] and not [x for x in blocks(d) if x[:5] != "sqrt("]:
        m = max(d, key=len)
        o = dict(d)
        o[m] = -o[m]                        # 1/(1 + sqrt(2)) times (1 - sqrt(2))
        return frac(pmul(n, o), pmul(d, o))
    for x in blocks(d):
        k = min([dict(m).get(x, 0) for m in list(n) + list(d)])
        if k:
            t = ((x, -k),)
            n = dict([(mono(m, t), n[m]) for m in n])
            d = dict([(mono(m, t), d[m]) for m in d])
    b = blocks(d)
    if len(b) == 1 and len(d) > 1:
        # one letter below: divide by what both have (above it may be in front of other letters)
        x = b.pop()
        c = coefs(d, x)
        g = c
        parts = {}
        for m in n:
            o = tuple([t for t in m if t[0] != x])
            parts.setdefault(o, {})[tuple([t for t in m if t[0] == x])] = n[m]
        for o in parts:
            g = lgcd(g, coefs(parts[o], x))
        if len(g) > 1:
            n = {}
            for o in parts:
                n = padd(n, pmul({o: 1}, poly(ldiv(coefs(parts[o], x), g), x)))
            d = poly(ldiv(c, g), x)
    elif len(d) > 1:
        q = exact(n, d)
        if q is not None:
            n, d = q, ONE
    g = gcd(content(n), content(d))
    if d[max(d, key=order)] < 0:
        g = -g
    return pdiv(n, g), pdiv(d, g)


def order(m):
    return (sum([n for x, n in m]), [(x, n) for x, n in m])


def exact(n, d):
    # n / d with several letters, when it comes out even; the first term by one fixed order of the letters
    xs = sorted(blocks(n) | blocks(d))

    def lead(p):
        return max(p, key=lambda m: [dict(m).get(x, 0) for x in xs])
    a = lead(d)
    q = {}
    for i in range(60):
        if not n:
            return q
        m = lead(n)
        t = mono(m, tuple([(x, -k) for x, k in a]))
        if n[m] % d[a] or [1 for x, k in t if k < 0]:
            return None
        c = {t: n[m] // d[a]}
        q = padd(q, c)
        n = padd(n, pmul(d, c), -1)
    return None


def square(n, d):
    # sqrt(u)^2 = u, sin(u)^2 stays
    for x in blocks(n) | blocks(d):
        if x in FUN and FUN[x][0] == "sqrt":
            u, v = FUN[x][1]
            for i in (0, 1):
                p = (n, d)[i]
                while p and max([dict(m).get(x, 0) for m in p]) > 1:
                    r = {}
                    k = {}
                    for m in p:
                        if dict(m).get(x, 0) > 1:
                            r[mono(m, ((x, -2),))] = p[m]
                        else:
                            k[m] = p[m]
                    p = padd(pmul(r, u), pmul(k, v))
                    if i:
                        n = pmul(n, v)
                    else:
                        d = pmul(d, v)
                if i:
                    d = p
                else:
                    n = p
    return n, d


def add(a, b, k=1):
    if a[1] == b[1]:
        return frac(padd(a[0], b[0], k), a[1])
    return frac(padd(pmul(a[0], b[1]), pmul(b[0], a[1]), k), pmul(a[1], b[1]))


def mul(a, b):
    return frac(pmul(a[0], b[0]), pmul(a[1], b[1]))


def div(a, b):
    return frac(pmul(a[0], b[1]), pmul(a[1], b[0]))


def num(n, d=1):
    return frac({(): n} if n else {}, {(): d})


def var(x):
    return {((x, 1),): 1}, ONE


def whole(a):
    # the value as a whole number or None
    return a[0].get((), 0) if isnum(a[0]) and a[1] == ONE else None


def root(n):
    # n = a*a*b -> a, b
    a = 1
    i = 2
    while i * i <= n and i < 1000:
        while n % (i * i) == 0:
            n //= i * i
            a *= i
        i += 1
    r = int(math.sqrt(n) + 0.5) if n < 10 ** 15 else 0
    return (a * r, 1) if r * r == n else (a, n)


def fun(f, a):
    n, d = a
    if f == "exp":
        if not n:
            return num(1)
        for x in FUN:                       # exp(ln(u)) = u
            if FUN[x][0] == "ln" and a == var(x):
                return FUN[x][1]
    if f == "ln" and a == num(1) or f in ("sin", "tan", "asin", "atan", "sqrt") and not n:
        return num(0)
    if f == "cos" and not n:
        return num(1)
    if f == "log":
        return div(fun("ln", a), fun("ln", num(10)))
    if f == "ln" and len(n) == 1 and d == ONE:
        m = list(n)[0]
        if len(m) == 1 and m[0][0] in FUN and FUN[m[0][0]][0] == "exp" and n[m] == 1:
            return mul(num(m[0][1]), FUN[m[0][0]][1])
    if f in ("sin", "cos", "tan") and not blocks(n) - {"pi"} and isnum(d):
        # whole parts of pi
        k = n.get((("pi", 1),), 0) * 12
        if len(n) == 1 and k and k % d[()] == 0:
            r = special(f, k // d[()] % 24)
            if r:
                return r
    if f == "abs" and isnum(n) and isnum(d):
        return num(abs(n[()]) if n else 0, d[()])
    if f == "sqrt":
        if isnum(n) and isnum(d):
            if n[()] < 0:
                raise Bad("root of a number below 0")
            k, r = root(n[()] * d[()])
            t = num(k, d[()])
            return t if r == 1 else mul(t, block("sqrt", num(r)))
        k, r = root(content(n) * content(d))
        if k > 1 or content(d) > 1:
            t = num(k, content(d))
            a = frac(pmul(pdiv(n, content(n)), {(): r}), pdiv(d, content(d)))
            return mul(t, fun("sqrt", a)) if a != (n, d) else block("sqrt", a)
    return block(f, a)


def block(f, a):
    x = f + "(" + show(a) + ")"
    FUN[x] = (f, a)
    return var(x)


def special(f, k):
    # sin, cos, tan of k*15 degrees
    if f == "tan":
        c = special("cos", k)
        s = special("sin", k)
        if not c or not s:
            return None
        if not c[0]:
            raise Bad("tan is not defined there")
        return div(s, c)
    if f == "cos":
        k = (k + 6) % 24
    s = 1
    if k >= 12:
        k -= 12
        s = -1
    if k > 6:
        k = 12 - k
    t = {0: (0, 1), 2: (1, 4), 3: (1, 2), 4: (3, 4), 6: (1, 1)}.get(k)
    return t and mul(num(s), fun("sqrt", num(t[0], t[1])))


def power(a, b):
    n = whole(b)
    if n is not None:
        if abs(n) > 60:
            raise Bad("power too large")
        if n < 0:
            return div(num(1), power(a, num(-n)))
        return frac(ppow(a[0], n), ppow(a[1], n))
    if isnum(b[0]) and b[1] == {(): 2}:
        return fun("sqrt", power(a, num(b[0][()])))
    if a == fun("exp", num(1)):
        return fun("exp", b)
    return fun("exp", mul(b, fun("ln", a)))


# ---- text
def place(t):
    x = t[0]
    return (2 if x in FUN else 0 if x == "pi" else 1, x)


def term(m):
    out = ""
    for x, n in sorted(m, key=place):
        if x[:4] == "exp(" and n > 1:
            x = "(" + x + ")"
        out = glue(out, x + ("^" + str(n) if n > 1 else ""))
    return out


def glue(a, b):
    # a times b: a space where the letters would make another word (a sin(b) is not asin(b), l n not ln)
    if a[-1:].isalpha() and b[0].isalpha():
        if b[1:2].isalpha() or a[-2:] == "pi" or b[1:2] == "(":
            return a + " " + b
        for w in NAMES:
            for k in range(1, len(w)):
                if a[-k:] == w[:k] and b[:len(w) - k] == w[k:]:
                    return a + " " + b
    return a + (" " if a[-1:].isdigit() and "^" in a and b[0].isdigit() else "") + b


def text(p):
    if not p:
        return "0"
    out = ""
    xs = sorted(blocks(p))
    for m in sorted(p, key=lambda m: [-sum([n for x, n in m])] + [-dict(m).get(x, 0) for x in xs]):
        c = p[m]
        t = term(m)
        out += (" - " if c < 0 else " + ") if out else "-" if c < 0 else ""
        out += t if t and abs(c) == 1 else str(abs(c)) + t
    return out


def show(a):
    n, d = a
    if d == ONE:
        return text(n)
    s = text(n)
    t = text(d)
    if len(n) > 1:
        s = "(" + s + ")"
    if not isnum(d) and (len(d) > 1 or d[list(d)[0]] != 1 or len(list(d)[0]) > 1):
        t = "(" + t + ")"
    return s + "/" + t


# ---- reading
class Reader:
    def __init__(self, s):
        self.w = w = []
        s = s.replace("**", "^")
        i = 0
        while i < len(s):
            c = s[i]
            j = i + 1
            if c.isdigit() or c == ".":
                while j < len(s) and (s[j].isdigit() or s[j] == "."):
                    j += 1
            elif c.isalpha():
                for n in NAMES:
                    if s[i:i + len(n)] == n:
                        j = i + len(n)
                        break
            if c != " ":
                w.append(s[i:j])
            i = j
        w.append("")

    def take(self, c):
        if self.w[0] == c:
            return self.w.pop(0)

    def sum(self):
        a = self.product()
        while self.w[0] in ("+", "-"):
            k = 1 if self.w.pop(0) == "+" else -1
            a = add(a, self.product(), k)
        return a

    def product(self):
        a = self.sign()
        while True:
            c = self.w[0]
            if c == "/":
                self.w.pop(0)
                a = div(a, self.sign())
            elif c == "*" or c == "(" or c[:1].isalpha() or c[:1].isdigit() or c[:1] == ".":
                self.take("*")
                a = mul(a, self.sign())
            else:
                return a

    def sign(self):
        if self.take("-"):
            return mul(num(-1), self.sign())
        if self.take("+"):
            return self.sign()
        a = self.item()
        if self.take("^"):
            a = power(a, self.sign())
        return a

    def item(self):
        c = self.w.pop(0)
        if c == "(":
            a = self.sum()
            if not self.take(")") and self.w[0]:
                raise Bad("missing )")
            return a
        if c[:1].isdigit() or c[:1] == ".":
            k = c.find(".")
            if c.count(".") > 1 or c == ".":
                raise Bad("not a number: " + c)
            k = 0 if k < 0 else len(c) - k - 1
            return num(int(c.replace(".", "")), 10 ** k)
        if c == "ans":
            return ANS[0]
        if c == "e":
            return fun("exp", num(1))
        if c == "pi" or len(c) == 1 and c.isalpha():
            return var(c)
        if c in NAMES:
            if self.w[0] == "(":
                return fun(c, self.item())
            return fun(c, self.sign())
        raise Bad("unexpected " + c if c else "something is missing")


def read(s):
    r = Reader(s)
    a = r.sum()
    if r.w[0]:
        raise Bad("unexpected " + r.w[0])
    return a


# ---- decimals
def value(a, env):
    v = []
    for p in a:
        t = 0
        for m in p:
            k = p[m]
            for x, n in m:
                k = k * number(x, env) ** n
            t += k
        v.append(t)
    return v[0] / v[1]


def number(x, env):
    if x in env:
        return env[x]
    if x == "pi":
        return math.pi
    if x not in FUN:
        raise Bad("what is " + x + "?")
    f, a = FUN[x]
    v = value(a, env)
    if f == "abs":
        return abs(v)
    return (math.log if f == "ln" else getattr(math, f))(v)


def letters(a):
    # all letters, also inside functions
    r = set()
    for p in a:
        for x in blocks(p):
            if x in FUN:
                r |= letters(FUN[x][1])
            elif x != "pi":
                r.add(x)
    return r


def dec(a):
    # " ~ 1.618" for what is not a whole number
    if letters(a) or whole(a) is not None:
        return ""
    try:
        return " ~ %.8g" % value(a, {})
    except (ValueError, OverflowError, ZeroDivisionError):
        return ""


# ---- factors
def divisors(n):
    n = abs(n)
    r = [i for i in range(1, min(n, 3000) + 1) if n % i == 0]
    return r + ([n] if n > 3000 else [])


def split(c):
    # whole number list -> lists that give it when multiplied
    out = []
    c = trim(c)
    while len(c) > 1 and not c[0]:
        out.append([0, 1])
        c = c[1:]
    q = 1
    while len(c) > 2:
        for f in [[s * p, k] for k in divisors(c[-1]) for p in divisors(c[0]) for s in (1, -1) if gcd(p, k) == 1]:
            t = 0
            for v in reversed(range(len(c))):       # is -p/k a root?
                t = t * -f[0] + c[v] * f[1] ** (len(c) - 1 - v)
            if t == 0:
                break
        else:
            break
        out.append(f)
        c = ldiv(c, f)
    while len(c) > 4:
        f = quadratic(c)
        if not f:
            break
        out.append(f)
        c = ldiv(c, f)
    if len(c) > 1:
        out.append(c)
    return out


def quadratic(c):
    # a factor kx^2 + bx + p: the one that also divides at x = 1 and x = -1
    s = sum(c)
    t = sum([c[i] * (-1) ** i for i in range(len(c))])
    if len(divisors(c[0])) * len(divisors(c[-1])) > 150 or not s or not t:
        return None
    for k in divisors(c[-1]):
        for p in divisors(c[0]):
            for p in (p, -p):
                for v in divisors(s):
                    for v in (v, -v):
                        b = v - k - p
                        if k + p - b and t % (k + p - b) == 0 and ldiv(c, [p, b, k]):
                            return [p, b, k]
    return None


def factors(p):
    # -> number, [(polynomial, power)]
    g = content(p)
    if p[max(p, key=order)] < 0:
        g = -g
    p = pdiv(p, g)
    out = []
    for x in sorted(blocks(p)):
        k = min([dict(m).get(x, 0) for m in p])
        if k:
            out.append(({((x, 1),): 1}, k))
            p = dict([(mono(m, ((x, -k),)), p[m]) for m in p])
    xs = sorted(blocks(p))
    y = None
    deg = [sum([n for x, n in m]) for m in p]
    if len(xs) == 2 and min(deg) == max(deg):       # x^2 - y^2: as with y = 1
        y = xs.pop()
    fs = []
    if len(xs) == 1:
        x = xs[0]
        fs = split(coefs(dict([(tuple([t for t in m if t[0] == x]), p[m]) for m in p]), x))
        s = 1
        for i in range(len(fs)):
            if fs[i][-1] < 0:
                fs[i] = [-v for v in fs[i]]
                s = -s
        g *= s
        fs = [dict([(mono(((x, i),) if i else (), ((y, len(f) - 1 - i),) if y and i < len(f) - 1 else ()), f[i])
                    for i in range(len(f)) if f[i]]) for f in fs]
    elif p != ONE:
        fs = [p]
    for f in fs:
        for i in range(len(out)):
            if out[i][0] == f:
                out[i] = (f, out[i][1] + 1)
                break
        else:
            out.append((f, 1))
    return g, out


def product(p):
    if isnum(p):
        return text(p)
    g, fs = factors(p)
    t = "" if g == 1 else "-" if g == -1 else str(g)
    for f, n in fs:
        s = text(f)
        t = glue(t, ("(" + s + ")" if len(f) > 1 and (len(fs) > 1 or n > 1 or t) else s) + ("^" + str(n) if n > 1 else ""))
    return t


def factored(a):
    s = product(a[0])
    if a[1] == ONE:
        return s
    t = product(a[1])
    if len(a[0]) > 1 and s == text(a[0]):
        s = "(" + s + ")"
    d = a[1]
    if not isnum(d) and (len(d) > 1 or d[list(d)[0]] != 1 or len(list(d)[0]) > 1):
        t = "(" + t + ")"
    return s + "/" + t


# ---- derivative and integral
def diff(a, x):
    n, d = a
    if d == ONE:
        r = num(0)
        for y in blocks(n):
            t = inner(y, x)
            if t[0]:
                p = {}
                for m in n:
                    k = dict(m).get(y, 0)
                    if k:
                        p = padd(p, {mono(m, ((y, -1),)): n[m] * k})
                r = add(r, mul((p, ONE), t))
        return r
    n = (n, ONE)
    d = (d, ONE)
    return div(add(mul(diff(n, x), d), mul(n, diff(d, x)), -1), mul(d, d))


def inner(y, x):
    if y not in FUN:
        return num(1 if y == x else 0)
    f, u = FUN[y]
    t = diff(u, x)
    if not t[0]:
        return t
    me = var(y)
    one = num(1)
    uu = mul(u, u)
    if f == "exp":
        k = me
    elif f == "ln":
        k = div(one, u)
    elif f == "sqrt":
        k = div(one, mul(num(2), me))
    elif f == "sin":
        k = fun("cos", u)
    elif f == "cos":
        k = mul(num(-1), fun("sin", u))
    elif f == "tan":
        k = add(one, mul(me, me))
    elif f == "atan":
        k = div(one, add(one, uu))
    elif f == "abs":
        k = div(u, me)
    else:
        k = div(num(1 if f == "asin" else -1), fun("sqrt", add(one, uu, -1)))
    return mul(k, t)


def integral(a, x, deep=0):
    # an antiderivative, or None when it does not know one
    if deep > 9:
        return None
    n, d = a
    if x in letters((ONE, d)):
        if blocks(n) | blocks(d) == {x}:
            return rational(n, d, x)
        return change(a, x, deep)
    r = num(0)
    for m in n:
        t = part(m, n[m], x, deep)
        if t is None:
            return change(a, x, deep)
        r = add(r, t)
    return div(r, (d, ONE))


def part(m, c, x, deep):
    # one term: numbers and other letters, a power of x, functions of x
    k = 0
    c = num(c)
    fs = []
    for y, e in m:
        if y == x:
            k = e
        elif y in FUN and x in letters(FUN[y][1]):
            fs += [y] * e
        else:
            c = mul(c, power(var(y), num(e)))
    if not fs:
        if x != "@":
            step("Power: x^n -> x^(n+1)/(n+1)" if k else "", "int(" + show(mul(c, power(var(x), num(k)))) + ") = " + show(mul(c, div(power(var(x), num(k + 1)), num(k + 1)))))
        return mul(c, div(power(var(x), num(k + 1)), num(k + 1)))
    trig = [y for y in fs if FUN[y][0] in ("sin", "cos")]
    if len(trig) > 1:                       # two of them: a sum of single ones
        p, q = trig[:2]
        rest = list(fs)
        rest.remove(p)
        rest.remove(q)
        (f, u), (g, v) = FUN[p], FUN[q]
        if f == "cos" and g == "sin":
            f, u, g, v = g, v, f, u
        h = "sin" if f != g else "cos"
        one, two = fun(h, add(u, v, -1)), fun(h, add(u, v))
        w = add(one, two, -1 if f == g == "sin" else 1)
        step("Product of two: a sum", p + " " + q + " = " + show(div(w, num(2))))
        for y in rest:
            w = mul(w, var(y))
        w = integral(mul(div(w, num(2)), power(var(x), num(k))), x, deep + 1)
        return w and mul(c, w)
    xk = power(var(x), num(k))
    if len(fs) == 2 and trig and not k:
        e = [y for y in fs if y not in trig][0]
        (f, u), (g, v) = FUN[e], FUN[trig[0]]
        p, q = diff(u, x), diff(v, x)
        if f == "exp" and not letters(p) and not letters(q):      # e^(px) sin(qx)
            o = fun("cos" if g == "sin" else "sin", v)
            w = add(mul(p, var(trig[0])), mul(q, o), -1 if g == "sin" else 1)
            return mul(c, div(mul(var(e), w), add(mul(p, p), mul(q, q))))
    if len(fs) > 1:
        return None
    f, u = FUN[fs[0]]
    me = var(fs[0])
    g = diff(u, x)
    if x in letters(g):
        return None
    if f in ("sin", "cos", "exp"):
        w = div(mul(num(-1), fun("cos", u)) if f == "sin" else fun("sin", u) if f == "cos" else me, g)
        step("", "int(" + fs[0] + ") = " + show(w))
        if not k:
            return mul(c, w)
        step("By parts: uv - int(u' v)", "u = " + show(xk), "v = " + show(w))
        t = integral(mul(power(var(x), num(k - 1)), w), x, deep + 1)       # by parts
        return t and mul(c, add(mul(xk, w), mul(num(k), t), -1))
    if f == "tan" and not k:
        return mul(c, div(fun("ln", fun("abs", fun("cos", u))), mul(num(-1), g)))
    if f in ("ln", "atan", "asin", "acos"):
        w = div(mul(xk, var(x)), num(k + 1))
        if f != "ln" and not k:
            w = add(w, div(add(u, mul(g, var(x)), -1), g))                  # (x + b/a: what is left is shorter)
        step("By parts: uv - int(u' v)", "u = " + fs[0], "v = " + show(w))
        t = integral(mul(w, diff(me, x)), x, deep + 1)
        return t and mul(c, add(mul(w, me), t, -1))
    if f == "sqrt":                         # x = (t^2 - b)/a
        step("Substitute the root:", "t = " + fs[0])
        b = put(u, x, num(0))
        t = var("@")
        w = div(add(mul(t, t), b, -1), g)
        w = integral(mul(mul(power(w, num(k)), t), div(mul(num(2), t), g)), "@", deep + 1)
        return w and mul(c, put(w, "@", me))
    return None


def change(a, x, deep):
    # f(u) u': the part in front is what the inside gives
    seen = []
    for y in sorted(blocks(a[0]) | blocks(a[1])):
        if y in FUN and x in letters(FUN[y][1]):
            seen.append((y, FUN[y][1]))
            seen.append((None, FUN[y][1]))
            seen.append((y, None))
    if len(a[1]) > 1:
        seen.append((0, (a[1], ONE)))
    for y, u in seen:
        g = diff(u or var(y), x)
        if not g[0]:
            continue
        if y == 0:
            q = div(mul(a, u), g)           # u'/u
            if x not in letters(q):
                step("Above: the derivative of below", "int(u'/u) = ln(abs(u))")
                return mul(q, fun("ln", fun("abs", u)))
            continue
        if y and u:
            f = FUN[y][0]
            q = div(a, g)
            if [z for z in blocks(q[0]) | blocks(q[1]) if z != y and (z == x or z in FUN and x in letters(FUN[z][1]))]:
                continue
            t = block(f, var("@"))
            q = swap(q, y, t)
            n = len(OUT)
            w = integral(q, "@", deep + 1)
            del OUT[n:]                     # (its letter is an inner one)
            if w:
                step("Substitute:", "u = " + show(u), "du = " + show(g) + " dx")
                return put(w, "@", u)
        elif y:
            q = div(a, g)
            if [z for z in blocks(q[0]) | blocks(q[1]) if z != y and (z == x or z in FUN and x in letters(FUN[z][1]))]:
                continue
            n = len(OUT)
            w = integral(swap(q, y, var("@")), "@", deep + 1)
            del OUT[n:]
            if w:
                step("Substitute:", "u = " + y, "du = " + show(g) + " dx")
                return put(w, "@", var(y))
    return None


def swap(a, y, b):
    # the block y itself becomes b
    r = []
    for p in a:
        s = num(0)
        for m in p:
            t = num(p[m])
            for z, n in m:
                t = mul(t, power(b if z == y else var(z), num(n)))
            s = add(s, t)
        r.append(s)
    return div(r[0], r[1])


def rational(n, d, x):
    # whole numbers only: polynomial part, then partial fractions
    n = coefs(n, x)
    d = coefs(d, x)
    n0 = list(n)
    k = 1                                   # n/(k d)
    q = [0] * max(0, len(n) - len(d) + 1)
    while len(n) >= len(d):
        if n[-1] % d[-1]:
            f = abs(d[-1])
            n = [f * v for v in n]
            q = [f * v for v in q]
            k *= f
        f = n[-1] // d[-1]
        i = len(n) - len(d)
        q[i] = f
        for j in range(len(d)):
            n[i + j] -= f * d[j]
        n.pop()
    r = num(0)
    for i in range(len(q)):
        if q[i]:
            r = add(r, mul(num(q[i], k * (i + 1)), power(var(x), num(i + 1))))
    if not any(n):
        return r
    if r[0]:
        step("Divide first:", show(frac(poly(n0, x), poly(list(d), x))) + " = " + show(diff(r, x)) + " + " + show(frac(poly(n, x), pmul({(): k}, poly(list(d), x)))))
    fs = {}
    for f in split(list(d)):
        fs[tuple(f)] = fs.get(tuple(f), 0) + 1
    todo = []                               # (factor, power, x^i above)
    for f in fs:
        if len(f) > 3 or len(f) == 3 and fs[f] > 1:
            return None
        for e in range(1, fs[f] + 1):
            for i in range(len(f) - 1):
                todo.append((f, e, i))
    rows = []
    size = len(d) - 1
    cols = []
    for f, e, i in todo:
        p = [0] * i + list(d)
        c = 1
        for j in range(e):                  # d / f^e, with the number that split() took out
            z = f[-1]
            p = [v * z ** len(p) for v in p]
            c *= z ** len(p)
            p = ldiv(p, f)
        cols.append([num(v, c) for v in p] + [num(0)] * size)
    for i in range(size):
        rows.append([c[i] for c in cols] + [num(n[i] if i < len(n) else 0, k)])
    v = linear(rows)
    if not v:
        return None
    if STEPS[0] and len(todo) > 1:
        step("Partial fractions:")
        for i in range(len(todo)):
            f, e, j = todo[i]
            if v[i][0]:
                step("", show(div(mul(v[i], power(var(x), num(j))), power((poly(list(f), x), ONE), num(e)))))
        step("Each one by itself:")
    for i in range(len(todo)):
        f, e, j = todo[i]
        u = (poly(list(f), x), ONE)
        if len(f) == 2:
            if e == 1:
                r = add(r, mul(div(v[i], num(f[1])), fun("ln", fun("abs", u))))
            else:
                r = add(r, div(v[i], mul(num(f[1] * (1 - e)), power(u, num(e - 1)))))
        elif j == 0:                        # (p + qx)/(ax^2 + bx + c)
            p, q = v[i], v[i + 1]
            D = 4 * f[2] * f[0] - f[1] * f[1]
            if D < 0:
                return None
            r = add(r, mul(div(q, num(2 * f[2])), fun("ln", u)))
            s = fun("sqrt", num(D))
            w = add(mul(num(2), p), div(mul(q, num(f[1])), num(f[2])), -1)
            if w[0]:
                r = add(r, mul(div(w, s), fun("atan", div((poly([f[1], 2 * f[2]], x), ONE), s))))
    return r


def linear(m):
    # solves the rows [a, b, ..., right side] -> values, or None
    n = len(m)
    for i in range(n):
        for j in range(i, n):
            if m[j][i][0]:
                break
        else:
            return None
        m[i], m[j] = m[j], m[i]
        p = m[i][i]
        m[i] = [div(v, p) for v in m[i]]
        for j in range(n):
            if j != i and m[j][i][0]:
                p = m[j][i]
                m[j] = [add(m[j][k], mul(p, m[i][k]), -1) for k in range(n + 1)]
    return [r[n] for r in m]


def area(a, x, lo, hi):
    n = 200
    h = (hi - lo) / n
    t = 0
    for i in range(n + 1):
        t += value(a, {x: lo + i * h}) * (1 if i in (0, n) else 4 if i % 2 else 2)
    return t * h / 3


def shown(m, c=1, d=ONE):
    return show(frac({m: c}, d))


def how(a, x, deep=0):
    # the rules for d(a), before the result
    if not STEPS[0] or deep > 3:
        return
    n, d = a
    if x in letters((ONE, d)):
        if n == ONE or not x in letters((n, ONE)):
            step("Reciprocal: (c/v)' = -c v'/v^2")
            step("", "v = " + text(d))
            how((d, ONE), x, deep + 1)
            return
        step("Quotient: (u/v)' = (u'v - uv')/v^2")
        step("", "u = " + text(n), "v = " + text(d))
        how((n, ONE), x, deep + 1)
        how((d, ONE), x, deep + 1)
        return
    if len(n) > 1 and not deep:
        step("Each part by itself:")
    for m in sorted(n, key=order, reverse=True):
        fs = [(y, k) for y, k in m if y == x or y in FUN and x in letters(FUN[y][1])]
        if not fs:
            continue
        t = frac({m: n[m]}, d)
        if len(fs) > 1:
            step("Product: (uv)' = u'v + uv'")
        elif fs[0][0] == x:
            step("Power: (x^n)' = n x^(n-1)" if fs[0][1] > 1 else "")
        for y, k in fs:
            if y in FUN:
                f, u = FUN[y]
                g = diff(u, x)
                if k > 1:
                    step("Power and inside:", "(" + y + "^" + str(k) + ")' = " + str(k) + ("" if y[:1] == "(" else " ") + y + ("^" + str(k - 1) if k > 2 else "") + " (" + y + ")'")
                if g != num(1):
                    step("Chain rule, inside u:", "u = " + show(u), "u' = " + show(g))
                    if len(u[0]) > 1 or [z for z in blocks(u[0]) if z in FUN]:
                        how(u, x, deep + 1) if [z for z in blocks(u[0]) if z in FUN] else None
                step("", "(" + y + ")' = " + show(diff(var(y), x)))
        step("", "(" + show(t) + ")' = " + show(diff(t, x)))


# ---- equations
def put(a, x, b):
    # b in the place of x
    r = []
    for p in a:
        s = num(0)
        for m in p:
            t = num(p[m])
            for y, n in m:
                v = b if y == x else fun(FUN[y][0], put(FUN[y][1], x, b)) if y in FUN else var(y)
                t = mul(t, power(v, num(n)))
            s = add(s, t)
        r.append(s)
    return div(r[0], r[1])


def quad(a, b, c):
    # -> both solutions of ax^2 + bx + c = 0
    D = add(mul(b, b), mul(num(4), mul(a, c)), -1)
    if isnum(D[0]) and isnum(D[1]) and D[0].get((), 0) < 0:
        return []
    s = fun("sqrt", D)
    a = mul(num(2), a)
    r = [div(add(mul(num(-1), b), s, k), a) for k in (-1, 1)]
    return r if r[0] != r[1] else r[:1]


def real(c):
    # all real zeros of a polynomial with decimals: between two flat places there is one at most
    n = len(c) - 1
    if n < 1:
        return []
    if n == 1:
        return [-c[0] / c[1]]

    def f(x):
        t = 0.0
        for k in reversed(c):
            t = t * x + k
        return t
    far = 1 + max([abs(k / c[-1]) for k in c[:-1]])
    at = [-far] + sorted(real([i * c[i] for i in range(1, n + 1)])) + [far]
    big = max([abs(k) for k in c])
    r = []
    for i in range(len(at) - 1):
        a, b = at[i], at[i + 1]
        u, v = f(a), f(b)
        if abs(u) < 1e-12 * big * max(1, abs(a)) ** n:
            if not r or abs(r[-1] - a) > 1e-9:
                r.append(a)
            continue
        if u * v < 0 and abs(v) >= 1e-12 * big * max(1, abs(b)) ** n:
            for j in range(100):
                m = (a + b) / 2
                if f(m) * u > 0:
                    a = m
                else:
                    b = m
            r.append((a + b) / 2)
    return r


def near(a, x, lo, hi):
    # zeros of anything, by looking for changes of the sign
    r = []

    def f(t):
        try:
            return value(a, {x: t})
        except (ValueError, OverflowError, ZeroDivisionError):
            return None
    n = 600
    h = (hi - lo) / n
    p = lo - h * 0.37
    u = f(p)
    for i in range(n + 1):
        q = p + h
        v = f(q)
        if u is not None and v is not None and u * v <= 0 and (u or v):
            a1, b1, s = p, q, u
            for j in range(60):
                m = (a1 + b1) / 2
                w = f(m)
                if w is None:
                    break
                if w * s > 0:
                    a1 = m
                else:
                    b1 = m
            w = f(a1)
            if w is not None and abs(w) < 1e-6 * (1 + abs(u) + abs(v)):
                if abs(a1 - round(a1)) < 1e-10:
                    a1 = float(round(a1))
                if not r or abs(r[-1] - a1) > 1e-7:
                    r.append(a1)
        p, u = q, v
    return r


def zeros(a, x):
    # -> (exact solutions, decimal ones, what to say)
    n, d = a
    here = [y for y in blocks(n) if y == x or y in FUN and x in letters(FUN[y][1])]
    if not here:
        return [], [], "always true" if not n else "no solution"
    if len(here) > 1:                       # x e^x (x - 1): each part by itself
        for y in here:
            k = min([dict(m).get(y, 0) for m in n])
            if k:
                p = dict([(mono(m, ((y, -k),)), n[m]) for m in n])
                one = ([num(0)], [], "") if y == x else ([], [], "") if y[:4] == "exp(" else zeros(var(y), x)
                two = zeros((p, ONE), x)
                if one[1] is None or two[1] is None:
                    return [], None, ""
                return one[0] + [t for t in two[0] if t not in one[0]], one[1] + two[1], ""
    if len(here) == 2 and x in here:
        y = here[0] if here[1] == x else here[1]
        c = up(n, y)
        if FUN[y][0] == "sqrt" and len(c) == 2:
            t = add(mul((c[0], ONE), (c[0], ONE)), mul(mul((c[1], ONE), (c[1], ONE)), FUN[y][1]), -1)
            if t[0]:
                step("Root alone, then square both sides:", text(t[0]) + " = 0")
                ok, more, say = zeros(t, x)
                if more is not None and not say:
                    def fits(v):
                        try:
                            return abs(value((n, ONE), {x: v})) < 1e-6 * (1 + abs(v))
                        except ValueError:
                            return False
                    good = [v for v in ok if letters(v) or fits(value(v, {}))]
                    if len(good) < len(ok):
                        step("Check: not every one fits the first equation")
                    return good, [v for v in more if fits(v)], ""
    if len(here) > 1:
        return [], None, ""
    y = here[0]
    c = up(n, y)
    ok = []
    dec1 = []
    if [1 for p in c if not isnum(p)]:
        if len(c) > 3:
            return [], None, ""
        c = [(p, ONE) for p in c]
        ok = [div(mul(num(-1), c[0]), c[1])] if len(c) == 2 else quad(c[2], c[1], c[0])
    else:
        for f in split([p.get((), 0) for p in c]):
            f = [num(k) for k in f]
            if len(f) == 2:
                s = [div(mul(num(-1), f[0]), f[1])]
            elif len(f) == 3:
                s = quad(f[2], f[1], f[0])
            elif len(f) % 2 and not [1 for i in range(1, len(f), 2) if f[i][0]] and len(f) == 5:
                s = []                          # x^4 + bx^2 + c: first x^2
                for t in quad(f[4], f[2], f[0]):
                    if letters(t) or value(t, {}) >= 0:
                        w = fun("sqrt", t)
                        s += [mul(num(-1), w), w]
            else:
                s = []
                dec1 += real([float(whole(k)) for k in f])
            ok += [t for t in s if t not in ok]
    if y == x:
        return ok, dec1, ""
    # the function away: its inside is ...
    f, u = FUN[y]
    if dec1 or f not in ("sqrt", "exp", "ln", "abs"):
        return [], None, ""
    out = []
    for t in ok:
        if not letters(t):
            v = value(t, {})
            if v < 0 and f in ("sqrt", "abs") or v <= 0 and f == "exp":
                continue
        for w in {"sqrt": lambda: [mul(t, t)], "exp": lambda: [fun("ln", t)], "ln": lambda: [fun("exp", t)],
                  "abs": lambda: [t, mul(num(-1), t)]}[f]():
            s = zeros(add(u, w, -1), x)
            if s[1] is None or s[1]:
                return [], None, ""
            out += [k for k in s[0] if k not in out]
    return out, [], ""


def nice(v):
    # 0.5235987 -> pi/6 as a value, or None
    if abs(v) < 1e-9:
        return num(0)
    for q in (1, 2, 3, 4, 5, 6, 8, 10, 12):
        p = v / math.pi * q
        if abs(p - round(p)) < 1e-8 * q and abs(p) < 100:
            return mul(num(int(round(p)), q), var("pi"))
    return None


def decimals(a, x):
    # zeros of anything -> numbers, trig from 0 to 2 pi
    trig = [1 for y in FUN if y[:3] in ("sin", "cos", "tan") and x in letters(FUN[y][1]) and y in blocks(a[0])]
    tell("decimals only, " + ("0 to 2pi:" if trig else "-100 to 100:"))
    r = near(a, x, 0 if trig else -100, 2 * math.pi if trig else 100)
    return [t for t in r if not trig or -1e-9 <= t <= 2 * math.pi + 1e-9]


def solve(a, x, quiet=False):
    # prints the solutions of a = 0
    ok, more, say = zeros(a, x)
    if say:
        tell(say)
        return []
    if more is None:
        if letters(a) - {x}:
            tell("I can't solve this for " + x)
            return []
        more = decimals(a, x)
        trig = "2pi" in OUT[-1]
        if trig:
            ok = [t for t in map(nice, more) if t]
            more = [t for t in more if not nice(t)]
            if not more:
                OUT[-1] = "from 0 to 2pi:"
    good = []
    for t in ok:
        if not letters(t):
            try:
                if value((a[1], ONE), {x: value(t, {})}) == 0:
                    continue
            except (ValueError, ZeroDivisionError, OverflowError):
                continue
        good.append(t)
    if not [t for t in good if letters(t)]:
        good.sort(key=lambda t: value(t, {}))
    for t in () if quiet else good:
        tell(x + " = " + show(t) + dec(t))
    for t in more:
        tell(x + " ~ %.9g" % t)
    if not good and not more:
        tell("no real solution")
    for t in complexes(a, x):
        tell(x + " = " + t)
    return good


def steps(a, x):
    # the way, for the equations of school. Without the steps mode only the main line
    if not STEPS[0]:
        c = coefs(a[0], x)
        if not c or len(c) < 2:
            return
        c = trim(c)
        if c[-1] < 0:
            c = [-k for k in c]
        if len(c) == 2 and (c[0] or c[1] != 1):
            tell(text(poly([0, c[1]], x)) + " = " + str(-c[0]))
        elif len(c) > 2:
            p = poly(c, x)
            tell(text(p) + " = 0")
            t = product(p)
            if t != text(p):
                tell(t + " = 0")
        return
    if x in blocks(a[1]):
        step("Times " + product(a[1]) + " (not 0):", text(a[0]) + " = 0")
    c = coefs(a[0], x)
    if not c or len(c) < 2:
        way(a, x)
        return
    if len(c) == 2:
        step("Numbers on the other side:")
        one_part(c, x)
        return
    g = content(a[0])
    c = trim(c)
    if c[-1] < 0:
        c = [-k for k in c]
        g = -g
    p = poly(c, x)
    step("All on one side:", text(a[0]) + " = 0")
    if g != 1:
        step("Divide by " + str(g) + ":", text(p) + " = 0")
    parts = split(list(c))
    if len(parts) > 1:
        step("Factor:", product(p) + " = 0")
        step("A product is 0 when a part is 0:")
        seen = []
        for f in parts:
            if f[-1] < 0:
                f = [-k for k in f]
            if f not in seen:
                seen.append(f)
                one_part(f, x)
    else:
        one_part(c, x)


def one_part(c, x):
    p = text(poly(c, x))
    if len(c) == 2:
        step("", text(poly([0, c[1]], x)) + " = " + str(-c[0]))
        if c[1] != 1:
            step("Divide by " + str(c[1]) + ":", x + " = " + show(num(-c[0], c[1])))
    elif len(c) == 3 and not c[1]:
        step("", p + " = 0", x + "^2 = " + show(num(-c[0], c[2])))
        if c[0] * c[2] > 0:
            step("Below 0: no real root")
        else:
            step("Root of both sides:", x + " = +-" + show(fun("sqrt", num(-c[0], c[2]))))
    elif len(c) == 3:
        q, b, a = c
        D = b * b - 4 * a * q
        step("", p + " = 0")
        step("Quadratic formula:", x + " = (-b +- sqrt(b^2 - 4ac))/(2a)", "a = %d, b = %d, c = %d" % (a, b, q),
             "b^2 - 4ac = " + str(b * b) + (" - " if a * q > 0 else " + ") + str(abs(4 * a * q)) + " = " + str(D))
        step("" if D >= 0 else "Below 0: no real solution", x + " = (" + str(-b) + " +- sqrt(" + str(D) + "))/" + str(2 * a))
    else:
        step("No exact way here: decimals", p + " = 0")


def way(a, x):
    # a function of x: it goes to one side, then its inverse
    here = [y for y in blocks(a[0]) if y == x or y in FUN and x in letters(FUN[y][1])]
    if len(here) != 1:
        if len(here) > 1 and not (len(here) == 2 and x in here and [y for y in here if y[:5] == "sqrt("]):
            step("No exact way: where does it cross 0?", text(a[0]) + " = 0")
        return
    y = here[0]
    c = up(a[0], y)
    if len(c) != 2:
        if len(c) == 3 and y == x:
            step("Quadratic formula:", x + " = (-b +- sqrt(b^2 - 4ac))/(2a)", "a = " + text(c[2]), "b = " + text(c[1]), "c = " + text(c[0]))
        return
    t = div(mul(num(-1), (c[0], ONE)), (c[1], ONE))
    if len(c[1]) != 1 or c[1] != ONE or c[0]:
        step("Get " + y + " alone:" if len(y) < 20 else "Get it alone:", y + " = " + show(t))
    if y in FUN:
        f, u = FUN[y]
        w = {"sqrt": ("Square both sides:", " = (" + show(t) + ")^2"), "exp": ("ln of both sides:", " = ln(" + show(t) + ")"),
             "ln": ("e^ of both sides:", " = exp(" + show(t) + ")"), "abs": ("Two cases:", " = +-" + ("(" + show(t) + ")" if len(t[0]) > 1 else show(t)))}.get(f)
        if w:
            step(w[0], show(u) + w[1])


def system(eqs):
    # one letter after the other goes; the last equation may be a curve
    left = [e for e in eqs if e[0]]
    xs = sorted(set([x for e in eqs for x in letters(e)]))
    done = []
    while left:
        for e, x in [(e, x) for e in left for x in xs]:
            c = up(e[0], x)
            if len(c) == 2 and x in blocks(e[0]) and not [y for y in blocks(e[0]) if y in FUN and x in letters(FUN[y][1])] and (
                    isnum(c[1]) or len(left) == 1):
                break
        else:
            break
        if len(left) == 1 and len(letters(e)) == 1:
            break
        t = div(mul(num(-1), (c[0], ONE)), (c[1], ONE))
        step("From " + text(e[0]) + " = 0:" if len(text(e[0])) < 22 else "One letter alone:")
        tell(x + " = " + show(t))
        left.remove(e)
        xs.remove(x)
        left = [put(q, x, t) for q in left]
        for q in left:
            step("Put in:", show(q) + " = 0")
        done = [(y, put(v, x, t)) for y, v in done] + [(x, t)]
        if [q for q in left if q[0] and not letters(q)]:
            tell("no solution")
            return
        left = [q for q in left if q[0]]
    if len(left) > 1:
        tell("I can't solve this")
        return
    found = [[]]
    if left:
        x = sorted(letters(left[0]))[0]
        if len(letters(left[0])) > 1:
            tell("many solutions")
            return
        quiet = bool(done)
        found = [[(x, t)] for t in solve(left[0], x, quiet)]
        xs.remove(x)
    if xs:
        tell("many solutions, any " + ", ".join(xs))
    for f in found:
        out = list(f)
        for y, v in done:
            for x, t in f:
                v = put(v, x, t)
            out.append((y, v))
        if len(found) > 1:
            tell("--")
        if done:
            for y, v in sorted(out, key=lambda t: t[0]):
                tell(y + " = " + show(v) + dec(v))


# ---- limits, sums, inequalities, complex solutions
def limit(a, x, to):
    # to: a value, or 1 / -1 as a number for infinity -> a value or a text
    if isinstance(to, int):
        n, d = a
        if not [y for y in blocks(n) | blocks(d) if y in FUN and x in letters(FUN[y][1])]:
            n, d = up(n, x), up(d, x)
            k = len(n) - len(d)
            if k < 0:
                return num(0)
            v = div((n[-1], ONE), (d[-1], ONE))
            if not k:
                return v
            if letters(v):
                return None
            return "inf" if value(v, {}) * to ** k > 0 else "-inf"
        v = []
        for k in range(1, 7):
            try:
                v.append(value(a, {x: to * 10.0 ** k}))
            except (OverflowError, ZeroDivisionError):
                break
            except ValueError:
                return None
        if len(v) < 3:                      # (e^x is soon too large)
            v = []
            for k in (5, 10, 20, 40, 80, 160):
                try:
                    v.append(value(a, {x: to * k}))
                except (OverflowError, ZeroDivisionError, ValueError):
                    break
        return guess(v) if len(v) > 2 else None
    n, d = (a[0], ONE), (a[1], ONE)
    for i in range(6):                      # above and below both 0: their derivatives instead
        p, q = put(n, x, to), put(d, x, to)
        if q[0]:
            return div(p, q)
        if p[0]:
            break
        n, d = diff(n, x), diff(d, x)
        if n[1] != ONE or d[1] != ONE:
            n, d = div(n, d), num(1)
            n, d = (n[0], ONE), (n[1], ONE)
    else:
        return None
    if letters(to) or letters(a) - {x}:
        return None
    t = value(to, {})
    v = [value(a, {x: t + h}) for h in (-1e-5, 1e-5)]
    if v[0] * v[1] < 0:
        return "none (left %sinf, right %sinf)" % ("-" if v[0] < 0 else "", "-" if v[1] < 0 else "")
    return "-inf" if v[0] < 0 else "inf"


def guess(v):
    # what the numbers go to
    a, b, c = v[-3:]
    if abs(c) > 1e6 and abs(c) > 2 * abs(b) > 4 * abs(a):
        return "inf" if c > 0 else "-inf"
    if abs(c - b) < 1e-3 * (1 + abs(c)):
        r = round(c)
        return "~ %.6g" % (r if abs(r - c) < 1e-4 else c)
    return None


def total(a, x, lo, hi):
    lo, hi = whole(lo), whole(hi)
    if lo is None or hi is None:
        raise Bad("from and to: whole numbers")
    if hi - lo > 2000:
        raise Bad("too many")
    r = num(0)
    for i in range(lo, hi + 1):
        r = add(r, put(a, x, num(i)))
    return r


def ineq(a, x, op):
    # a < 0, a > 0, a <= 0, a >= 0 -> text
    if letters(a) - {x}:
        raise Bad("one letter only")
    pts = []
    for p, hole in ((a[0], 0), (a[1], 1)):
        if x not in letters((p, ONE)):
            continue
        ok, more, say = zeros((p, ONE), x)
        if more is None:
            more = near((p, ONE), x, -100, 100)
            tell("(-100 to 100)")
        for t in ok:
            pts.append((value(t, {}), show(t), hole))
        for t in more:
            pts.append((t, "%.7g" % t, hole))
    pts.sort(key=lambda p: p[0])
    q = []
    for p in pts:                           # (above and below: a hole)
        if q and abs(q[-1][0] - p[0]) < 1e-9:
            if p[2]:
                q[-1] = p
        else:
            q.append(p)
    pts = q

    def yes(t):
        try:
            v = value(a, {x: t})
        except (ValueError, ZeroDivisionError, OverflowError):
            return False
        return v < 0 if op[0] == "<" else v > 0
    at = [p[0] for p in pts]
    mid = [(at[0] - 1) if at else 0.123] + [(at[i] + at[i + 1]) / 2 for i in range(len(at) - 1)] + ([at[-1] + 1] if at else [])
    good = [yes(t) for t in mid]
    eq = len(op) > 1
    out = []
    lo = None                               # start of the piece that is open: (text, with it?)
    if good[0]:
        lo = ("", False)
    for i in range(len(pts)):
        t, w, hole = pts[i]
        here = eq and not hole
        l, r = good[i], good[i + 1]
        if l and not (r and here):
            out.append((lo, (w, here)))
            lo = None
        if r and not (l and here):
            lo = (w, here)
        if here and not l and not r:
            out.append(((w, True), (w, True)))
    if lo:
        out.append((lo, ("", False)))
    r = []
    for (p, i), (q, j) in out:
        if p == q and p:
            r.append(x + " = " + p)
        elif not p and not q:
            return "all numbers"
        elif not p:
            r.append(x + (" <= " if j else " < ") + q)
        elif not q:
            r.append(x + (" >= " if i else " > ") + p)
        else:
            r.append(p + (" <= " if i else " < ") + x + (" <= " if j else " < ") + q)
    return "\nor ".join(r) if r else "no solution"


def complexes(a, x):
    # the solutions with i of a polynomial with whole numbers, from its factors with x^2
    c = coefs(a[0], x)
    r = []
    for f in split(list(c)) if c else []:
        if len(f) == 3:
            D = f[1] * f[1] - 4 * f[2] * f[0]
            if D < 0:
                p, q = num(-f[1], 2 * f[2]), div(fun("sqrt", num(-D)), num(abs(2 * f[2])))
                q = show(q)
                q = "i" if q == "1" else q + "i" if "/" not in q else q + " i"
                w = (show(p) + (" +- ") if p[0] else "+-") + q
                if w not in r:
                    r.append(w)
    return r


# ---- matrices: [1,2;3,4], numbers and letters
def matrix(s):
    m = [[read(w) for w in cut(r)] for r in s.strip()[1:-1].split(";")]
    if not m[0] or [r for r in m if len(r) != len(m[0])]:
        raise Bad("rows of the same length: [1,2;3,4]")
    return m


def mshow(m):
    for r in m:
        tell("[ " + ",  ".join([show(v) for v in r]) + " ]")


def mmul(a, b):
    if len(a[0]) != len(b):
        raise Bad("sizes do not fit")
    r = []
    for i in range(len(a)):
        r.append([])
        for j in range(len(b[0])):
            t = num(0)
            for k in range(len(b)):
                t = add(t, mul(a[i][k], b[k][j]))
            r[i].append(t)
    return r


def reduce(m, n):
    # to the unit matrix in the first n columns -> the determinant of those
    d = num(1)
    p = 0
    for i in range(n):
        for j in range(p, len(m)):
            if m[j][i][0]:
                break
        else:
            d = num(0)
            continue
        if j != p:
            m[p], m[j] = m[j], m[p]
            d = mul(num(-1), d)
        v = m[p][i]
        d = mul(d, v)
        m[p] = [div(w, v) for w in m[p]]
        for j in range(len(m)):
            if j != p and m[j][i][0]:
                v = m[j][i]
                m[j] = [add(m[j][k], mul(v, m[p][k]), -1) for k in range(len(m[j]))]
        p += 1
        if p == len(m):
            break
    return d


def matrices(s):
    # det([..]), inv([..]), rref([..]), [..]*[..], [..]+[..], [..]^2
    f = s[:s.index("[")].strip()
    if f:
        if s[-1] != ")":
            raise Bad("missing )")
        m = matrix(s[len(f):-1])
        n = len(m)
        if f == "rref(":
            reduce(m, len(m[0]))
            mshow(m)
            return
        if f not in ("det(", "inv("):
            raise Bad("det, inv, rref or [1,2;3,4]*[5;6]")
        if n != len(m[0]):
            raise Bad("not a square")
        if f == "det(":
            result(reduce(m, n))
            return
        m = [m[i] + [num(i == j) for j in range(n)] for i in range(n)]
        if not reduce(m, n)[0]:
            raise Bad("no inverse: det is 0")
        mshow([r[n:] for r in m])
        return
    i = s.index("]") + 1
    a = matrix(s[:i])
    t = s[i:].strip()
    while t:
        c = t[0]
        if c == "^":
            k = whole(read(t[1:]))
            if k is None or not 0 < k < 30 or len(a) != len(a[0]):
                raise Bad("a power from 1 to 29 of a square")
            b = a
            for i in range(k - 1):
                a = mmul(a, b)
            break
        if c in "+-*":
            t = t[1:].strip()
        if t[:1] != "[" or "]" not in t:
            raise Bad("a matrix goes here")
        i = t.index("]") + 1
        b = matrix(t[:i])
        t = t[i:].strip()
        if c in "+-":
            if len(a) != len(b) or len(a[0]) != len(b[0]):
                raise Bad("sizes do not fit")
            a = [[add(a[i][j], b[i][j], 1 if c == "+" else -1) for j in range(len(a[0]))] for i in range(len(a))]
        else:
            a = mmul(a, b)
    mshow(a)


# ---- tangent, Taylor, whole numbers, points of a curve
def tangent(f, x, p):
    m = put(diff(f, x), x, p)
    b = put(f, x, p)
    step("Slope there:", "m = " + show(m))
    step("Through:", "(" + show(p) + ", " + show(b) + ")")
    tell("y = " + show(add(mul(m, add(var(x), p, -1)), b)))


def taylor(f, x, p, n):
    r = num(0)
    c = 1
    for i in range(n + 1):
        v = put(f, x, p)
        step("", "f" + "'" * i + "(" + show(p) + ") = " + show(v)) if i < 5 else None
        r = add(r, div(mul(v, power(add(var(x), p, -1), num(i))), num(c)))
        c *= i + 1
        f = diff(f, x)
    return r


def primes(n):
    if n < 0:
        return "-" + primes(-n)
    if n > 10 ** 12:
        raise Bad("too large")
    out = []
    i = 2
    while i * i <= n:
        k = 0
        while n % i == 0:
            n //= i
            k += 1
        if k:
            out.append(str(i) + ("^" + str(k) if k > 1 else ""))
        i += 1 if i == 2 else 2
    if n > 1 or not out:
        out.append(str(n))
    return " * ".join(out)


def study(f, x):
    # zeros, extremes, turning points
    def find(a):
        ok, more, say = zeros(a, x)
        if more is None and not letters(a) - {x}:
            more = decimals(a, x)
            OUT.pop()
            ok = [t for t in map(nice, more) if t] if [y for y in FUN if y[:3] in ("sin", "cos", "tan")] else []
            more = [t for t in more if not (ok and nice(t))]
        return ok, more, say
    ok, more, say = find(f)
    tell("zeros: " + (", ".join([show(t) for t in ok] + ["%.6g" % t for t in more or ()]) or "none") if more is not None else "zeros: only decimals, solve it")
    g = diff(f, x)
    h = diff(g, x)
    step("Where f' = 0:", "f' = " + show(g))
    ok, more, say = find(g)
    if more is None:
        tell("extremes: I can't find them")
    n = 0
    for t in ok + (more or []):
        if isinstance(t, tuple):
            if letters(t):
                continue
            v = value(t, {})
            y = put(f, x, t)
            w = "(" + show(t) + ", " + show(y) + ")"
        else:
            v = t
            w = "(%.6g, %.6g)" % (t, value(f, {x: t}))
        l, r = value(g, {x: v - 1e-4}), value(g, {x: v + 1e-4})
        tell(("max " if l > 0 > r else "min " if l < 0 < r else "flat ") + w)
        n += 1
    if not n and more is not None:
        tell("no max, no min")
    ok, more, say = find(h)
    step("Where f'' = 0:", "f'' = " + show(h))
    for t in ok:
        if not letters(t):
            v = value(t, {})
            if value(h, {x: v - 1e-4}) * value(h, {x: v + 1e-4}) < 0:
                tell("inflection (" + show(t) + ", " + show(put(f, x, t)) + ")")


# ---- one line
def cut(s):
    # at the commas that are not in brackets
    out = [""]
    k = 0
    for c in s:
        k += (c in "([") - (c in ")]")
        if c == "," and not k:
            out.append("")
        else:
            out[-1] += c
    return [w for w in out if w.strip()]


def letter(a):
    x = sorted(letters(a))
    return "x" if "x" in x or not x else x[0]


def result(a):
    ANS[0] = a
    s = show(a)
    tell("= " + s + dec(a))
    if not isnum(a[0]) or not isnum(a[1]):
        t = factored(a)
        if t != s:
            tell("= " + t)


def one(s):
    s = s.strip()
    for w in ("d", "int"):
        if s == w:
            s = w + "(ans)"
        if s[:len(w) + 1] == w + "(" and s[-1] == ")":
            k = 0
            for i in range(len(s)):
                k += (s[i] == "(") - (s[i] == ")")
                if k == 0 and i >= len(w):
                    break
            if i < len(s) - 1:
                continue                # d(x+1)(x+2): the letter d
            a = cut(s[len(w) + 1:-1])
            if not a:
                raise Bad("something is missing")
            f = read(a[0])
            x = a.pop().strip() if len(a) in (2, 4) else letter(f)
            if w == "d":
                how(f, x)
                step("Together:")
                result(diff(f, x))
                return
            r = integral(f, x)
            if len(a) == 3:
                lo, hi = read(a[1]), read(a[2])
                if r:
                    step("From " + show(lo) + " to " + show(hi) + ":", show(r))
                if r and not [y for y in FUN if y[:4] == "ln(a" and y in blocks(r[0])]:
                    result(add(put(r, x, hi), put(r, x, lo), -1))
                else:
                    tell("~ %.8g" % area(f, x, value(lo, {}), value(hi, {})))
            elif r:
                result(r)
                tell("(+ C)")
            else:
                tell("I can't find it. With limits:\nint(f,0,1)")
            return
    if "[" in s:
        matrices(s)
        return
    for w in ("tangent", "taylor", "study", "prime", "gcd", "lcm"):
        if s[:len(w) + 1] == w + "(" and s[-1] == ")":
            a = cut(s[len(w) + 1:-1])
            if len(a) != {"tangent": 2, "taylor": 3, "study": 1, "prime": 1}.get(w, 2):
                raise Bad({"tangent": "tangent(f, 2)", "taylor": "taylor(f, 0, 4)", "study": "study(f)", "prime": "prime(60)"}.get(w, w + "(12, 18)"))
            v = [read(t) for t in a]
            x = letter(v[0])
            if w == "tangent":
                tangent(v[0], x, v[1])
            elif w == "study":
                study(v[0], x)
            else:
                k = [whole(t) for t in v]
                if w == "taylor":
                    if k[2] is None or not 0 <= k[2] < 13:
                        raise Bad("up to x^12")
                    r = taylor(v[0], x, v[1], k[2])
                    ANS[0] = r
                    if v[1][0] or r[1] != {(): r[1].get((), 0)}:
                        result(r)
                    else:                   # x - x^3/6 + ...
                        t = ""
                        for m in sorted(r[0], key=order):
                            w = show(frac({m: r[0][m]}, r[1]))
                            t += (" - " + w[1:] if w[0] == "-" else " + " + w) if t else w
                        tell("= " + (t or "0"))
                elif None in k:
                    raise Bad("whole numbers")
                elif w == "prime":
                    tell(primes(k[0]))
                elif w == "gcd":
                    result(num(gcd(*k)))
                else:
                    result(num(abs(k[0] * k[1]) // (gcd(*k) or 1)))
            return
    for w in ("lim", "sum"):
        if s[:4] == w + "(" and s[-1] == ")":
            a = cut(s[4:-1])
            f = read(a[0])
            if w == "lim":
                if len(a) != 3 and len(a) != 2:
                    raise Bad("lim(f, x, 0) or lim(f, x, inf)")
                x = a[1].strip() if len(a) == 3 else letter(f)
                t = a[-1].replace(" ", "")
                r = limit(f, x, 1 if t in ("inf", "+inf") else -1 if t == "-inf" else read(t))
                if r is None:
                    tell("I can't find it")
                elif isinstance(r, str):
                    tell("= " + r if r[0] != "~" else r)
                else:
                    result(r)
            else:
                if len(a) != 4 and len(a) != 3:
                    raise Bad("sum(f, k, 1, 10)")
                x = a[1].strip() if len(a) == 4 else letter(f)
                result(total(f, x, read(a[-2]), read(a[-1])))
            return
    for w in ("<=", ">=", "<", ">"):
        if w in s:
            k = s.split(w)
            if len(k) != 2:
                raise Bad("one < or > at a time")
            a = add(read(k[0]), read(k[1]), -1)
            tell(ineq(a, letter(a), w))
            return
    w = cut(s)
    eqs = []
    for t in w:
        k = t.split("=")
        if len(k) > 2:
            raise Bad("a comma between equations")
        if len(k) == 2:
            eqs.append(add(read(k[0]), read(k[1]), -1))
    if not eqs:
        if len(w) != 1:
            raise Bad("no = in it")
        result(read(w[0]))
    elif len(eqs) == 1:
        x = letter(eqs[0])
        if len(w) == 2:
            x = w[1].strip()
            if len(x) != 1 or not x.isalpha():
                raise Bad("which letter?")
        elif len(w) > 2:
            raise Bad("no = in it")
        if not eqs[0][0]:
            tell("always true")
            return
        steps(eqs[0], x)
        r = solve(eqs[0], x)
        if len(r) == 1:
            ANS[0] = r[0]
    elif len(eqs) < len(w):
        raise Bad("no = in it")
    else:
        system(eqs)


def forget():
    # functions that the last answer does not need
    keep = set()

    def look(a):
        for p in a:
            for y in blocks(p):
                if y in FUN and y not in keep:
                    keep.add(y)
                    look(FUN[y][1])
    look(ANS[0])
    for y in list(FUN):
        if y not in keep:
            del FUN[y]


def answer(s):
    # one line typed -> the lines to show
    del OUT[:]
    forget()
    try:
        one(s)
    except Bad as e:
        tell("? " + str(e))
    except (ZeroDivisionError, ValueError, OverflowError):
        tell("? not possible")
    except MemoryError:
        tell("? too long for the memory")
    except RuntimeError:
        tell("? too deep")
    return list(OUT)
