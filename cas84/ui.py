# ---- CAS84, the screen. Formulas are drawn from their text: box() gives (width, above the middle, below, what to draw)
import ti_draw as D
import ti_system as T

W = 10                  # a character
BACK = (18, 22, 34)
BAR = (40, 52, 84)
LINE = (30, 37, 58)
WHITE = (240, 240, 245)
GREEN = (130, 225, 150)
BLUE = (120, 190, 255)
GREY = (140, 148, 170)
RED = (255, 130, 120)
CUR = "\x01"            # the cursor in a text


def tbox(t):
    return (W * len(t), 8, 8, [("t", 0, 0, t)]) if t else (0, 8, 8, [])


def move(b, x, y):
    return [(k, a + x, c + y, d) for k, a, c, d in b[3]]


def row(bs):
    x = 0
    u = d = 8
    out = []
    for b in bs:
        out += move(b, x, 0)
        x += b[0]
        u = max(u, b[1])
        d = max(d, b[2])
    return x, u, d, out


def over(a, b):
    w = max(a[0], b[0], W) + 6
    return w, a[1] + a[2] + 2, b[1] + b[2] + 3, move(a, (w - a[0]) // 2, -a[2] - 2) + [("r", 1, -1, (w - 2, 2))] + move(b, (w - b[0]) // 2, b[1] + 3)


def raised(a, b):
    y = -a[1] - b[2] + 10
    return a[0] + b[0], max(a[1], b[1] - y), a[2], a[3] + move(b, a[0], y)


def rooted(a):
    h = a[1] + a[2]
    return a[0] + 14, a[1] + 4, a[2], [("r", 0, 0, (4, 2)), ("r", 4, 0, (2, a[2])), ("r", 6, -a[1] - 3, (2, h + 3)), ("r", 6, -a[1] - 3, (a[0] + 8, 2))] + move(a, 11, 0)


def closed(a, l="(", r=")"):
    if a[1] + a[2] < 20 and l != "|":
        return row([tbox(l), a, tbox(r)])
    u, d = a[1], a[2]
    h = u + d
    out = [("r", 3, -u, (2, h)), ("r", a[0] + 9, -u, (2, h))]
    if l == "(":
        out += [("r", 3, -u, (5, 2)), ("r", 3, d - 2, (5, 2)), ("r", a[0] + 6, -u, (5, 2)), ("r", a[0] + 6, d - 2, (5, 2))]
    return a[0] + 14, u, d, out + move(a, 7, 0)


def box(s):
    # the text of a formula, also an unfinished one
    b, i = line(s, 0)
    while i < len(s):                       # a ) too many
        c, j = line(s, i + 1)
        b = row([b, tbox(s[i]), c])
        i = j
    return b


def line(s, i):
    out = []
    prod = []                               # what a / would take
    while i < len(s) and s[i] != ")":
        c = s[i]
        if c == "/":
            while i + 1 < len(s) and s[i + 1] == " ":
                i += 1
            up = prod[0] if len(prod) == 1 else row(prod)
            cur = s[i + 1:i + 2] == CUR
            b, i = item(s, i + 1 + cur, True)
            if cur:
                b = row([tbox(CUR), b])
            prod = [over(bare(prod, up), b)]
        elif c in "+-=<>,~" or c == " " and s[i + 1:i + 2] in ("+", "-", "=", "<", ">", "~", "o"):
            j = i + 1
            while j < len(s) and s[j] in " +=<>-~":
                j += 1
            if s[i:i + 4] == " or ":
                j = i + 4
            out += prod + [tbox(s[i:j])]
            prod = []
            i = j
        else:
            b, i = item(s, i)
            prod.append(b)
    return row(out + prod), i


def bare(prod, up):
    # (x + 1)/2: no brackets above a line
    return up[4] if len(prod) == 1 and len(up) > 4 else up


def group(s, i):
    # after "(" -> (inside, what follows)
    b, i = line(s, i)
    return b, i + 1, i < len(s)


def item(s, i, low=False):
    # one thing with its powers. low: below a line, brackets go
    if i >= len(s):
        return tbox(""), i
    c = s[i]
    j = i + 1
    b = None
    if c == "(":
        a, j, done = group(s, j)
        b = closed(a) if done else row([tbox("("), a])
        if done:
            b += (a,)
        if low and done and s[j:j + 1] != "^":
            return a, j
    elif c.isdigit() or c == ".":
        while j < len(s) and (s[j].isdigit() or s[j] == "."):
            j += 1
    elif c == "-" and low:
        b, j = item(s, j)
        return row([tbox("-"), b]), j
    elif c.isalpha():
        for n in NAMES + ("int", "lim", "sum", "inf", "none", "study", "tangent", "taylor", "prime", "det", "inv", "rref", "zeros", "max", "min", "flat", "inflection", "from", "to"):
            if s[i:i + len(n)] == n:
                j = i + len(n)
                if s[j:j + 1] == "(" and n in ("sqrt", "exp", "abs"):
                    a, j, done = group(s, j + 1)
                    if n == "exp":
                        b = raised(tbox("e"), a)
                    elif n == "abs":
                        b = closed(a, "|", "|")
                    else:
                        b = rooted(a)
                break
    if b is None:
        b = tbox(s[i:j])
    while s[j:j + 1] == "^":
        cur = s[j + 1:j + 2] == CUR
        a, j = item(s, j + 1 + cur, True)
        if cur:
            a = row([tbox(CUR), a])
        b = raised(b, a)
    return b, j


def rows(s, w=306):
    # a formula too wide for the screen goes on in the next line, at a + or - outside of all brackets
    b = box(s)
    if b[0] <= w:
        return [b]
    k = 0
    best = 0
    for i in range(len(s)):
        k += (s[i] == "(") - (s[i] == ")")
        if not k and s[i] == " " and s[i + 1:i + 2] in ("+", "-", "o", "~", "=") and i:
            if best and box(s[:i])[0] > w:
                break
            best = i
    if not best:
        n = w // W
        return [tbox(s[i:i + n]) for i in range(0, len(s), n)]
    return [box(s[:best])] + rows("  " + s[best + 1:], w)


def move_in(b):
    return b[0] + 20, b[1], b[2], move(b, 20, 0)


def color(c):
    D.set_color(c[0], c[1], c[2])


def fill(x, y, w, h):
    # (only what is on the screen, and never less than 2 x 2)
    if x < 0:
        w += x
        x = 0
    if y < 0:
        h += y
        y = 0
    w = min(w, 320 - x)
    h = min(h, 240 - y)
    if w > 1 and h > 1:
        D.fill_rect(x - 1, y - 1, w + 1, h + 1)     # (the first row and column of a rectangle stay as they were)


def draw(b, x, y, c, top=0, end=240):
    # y: the middle
    color(c)
    for k, a, d, t in b[3]:
        if k == "r":
            if y + d >= top and y + d + t[1] <= end:
                fill(x + a, y + d, t[0], t[1])
        elif t == CUR:
            color(BLUE)
            fill(x + a, y + d - 8, 2, 16)
            color(c)
        elif y + d - 8 >= top and y + d + 8 <= end and x + a > -W:
            n = max(0, (-x - a + W - 1) // W)
            t = t[n:(320 - x - a) // W]
            if t:
                D.draw_text(x + a + n * W, y + d + 12, t)


LET = (41, 42, 43, 51, 52, 53, 54, 55, 61, 62, 63, 64, 65, 71, 72, 73, 74, 75, 81, 82, 83, 84, 85, 91, 92, 93)
KEYS = {32: "x", 41: "x", 42: "/", 51: "^", 52: "sin(", 53: "cos(", 54: "tan(", 55: "/", 61: "^2", 62: ",", 63: "(", 64: ")", 65: "*",
        71: "log(", 72: "7", 73: "8", 74: "9", 75: "-", 81: "ln(", 82: "4", 83: "5", 84: "6", 85: "+", 91: "=", 92: "1", 93: "2",
        94: "3", 95: "<", 102: "0", 103: ".", 104: "-", 44: "y"}
KEYS2 = {52: "asin(", 53: "acos(", 54: "atan(", 61: "sqrt(", 71: "10^(", 81: "e^(", 92: "[", 93: "]", 94: ";", 55: "e", 51: "pi", 104: "ans", 95: ">", 65: "abs("}
MENUS = (
    ("Solve", ((" =   equation", "="), ("x^2-5x+6=0", "x^2-5x+6=0"), (" ,   next equation / letter", ","), (" <   inequality", "<"),
               (" >", ">"), (" <=", "<="), (" >=", ">="))),
    ("Algebra", (("ans  the last answer", "ans"), ("sqrt  root", "sqrt("), ("abs  absolute value", "abs("), ("pi", "pi"), ("e", "e"), ("log  base 10", "log("), ("ln   base e", "ln("))),
    ("Calc", (("d(f)     derivative", "d("), ("int(f)   integral", "int("), ("int(f,0,1)  area", "int("), ("lim(f,x,0) or inf", "lim("),
              ("study(f)  max, min, zeros", "study("), ("tangent(f,2)", "tangent("))),
    ("Graph", None),
    ("More", (("Help", None), ("Steps on, off  (mode key)", 0), ("sum(f,k,1,10)", "sum("), ("taylor(f,0,4)", "taylor("), ("prime(60)", "prime("), ("det  inv  rref  [1,2;3,4]", "det(["), ("[ ; ]  matrix", "[;]"))))
HELP = ("Type and press enter:", "x^2-9        factor, simplify", "x^2-5x+6=0   solve", "v=pi r^2 h,r solve for r", "x+y=3,x-y=1  system",
        "x^2<4        inequality", "x key: x   sto: =", "alpha: letters  vars: y", "2nd: sqrt, asin, pi, ans", "2nd 1 2 3: [ ] ;", "mode: steps on, off  up: again",
        "2nd up, down: scroll", "clear twice, 2nd quit: end")


def press():
    # the bridge on the PC presses stat (33) now and then to keep the calculator awake: not a key here
    k = 33
    while k == 33:
        k = T.get_key(1)
    return k


class App:
    def __init__(self):
        self.bye = False
        self.s = ""
        self.at = 0
        self.mod = ""
        self.old = []                       # typed lines
        self.pick = 0
        self.log = []                       # (box, colour, right side?)
        self.off = 0                        # pixels scrolled up
        self.shift = 0
        self.note = ""

    def bar(self):
        color(BACK)
        fill(0, 188, 320, 2)
        color(BAR)
        fill(0, 190, 320, 20)
        color(WHITE)
        for i in range(5):
            t = MENUS[i][0]
            D.draw_text(i * 64 + (64 - W * len(t)) // 2, 210, t)

    def inbox(self):
        return box(self.s[:self.at] + CUR + self.s[self.at:])

    def paint(self, all=True):
        b = self.inbox()
        h = max(b[1] + b[2] + 6, 24)
        if h != getattr(self, "h", 0):
            all = True
        self.h = h
        y = 188 - h
        if all:
            color(BACK)
            fill(0, 0, 320, y)
            if not self.log:
                draw(tbox("CAS84"), 135, 40, BLUE)
                draw(tbox("Type a formula or an equation"), 15, 70, GREY)
                draw(tbox("and press enter"), 85, 90, GREY)
            n = 4                           # all of it: how far up it goes
            for b2, c, right in self.log:
                n += b2[1] + b2[2] + 4
            self.off = min(self.off, max(0, n - y))
            p = y - 4 + self.off
            for b2, c, right in reversed(self.log):
                p -= b2[1] + b2[2] + 4
                if p + b2[1] + b2[2] < 0:
                    break
                # (half a formula would be a wrong one: b for b^2)
                if p < y and (p >= 0 and p + b2[1] + b2[2] <= y or b2[1] + b2[2] > 80):
                    draw(b2, max(4, 314 - b2[0]) if right else 6, p + b2[1], c, 0, y)
            if n > y:                       # where we are
                color(BAR)
                fill(317, 0, 3, y)
                color(BLUE)
                k = max(10, y * y // n)
                fill(317, (y - k) * (n - y - self.off) // (n - y), 3, k)
        color(LINE)
        fill(0, y, 320, h)
        x = 8
        cx = 0
        for k, a, d, t in b[3]:
            if t == CUR:
                cx = a
        if b[0] > 300:
            x = min(8, 290 - cx)
        draw(b, x, y + 3 + b[1], WHITE, y, 188)
        self.note = ""
        self.state()

    def state(self):
        # 2nd or alpha pressed: a box at the right end of the line
        t = {"alpha": "a", "lock": "A", "2nd": "2"}.get(self.mod, "")
        if t or self.note:
            y = 188 - self.h
            color(BLUE if t else LINE)
            fill(304, y, 16, self.h)
            color(BACK)
            if t:
                D.draw_text(307, y + 22, t)
        self.note = t

    def put(self, t):
        if len(self.s) + len(t) < 200:
            self.s = self.s[:self.at] + t + self.s[self.at:]
            self.at += len(t)

    def enter(self):
        s = self.s.strip()
        if not s:
            return
        if s not in self.old[-1:]:
            self.old = (self.old + [s])[-20:]
        self.pick = len(self.old)
        self.s = ""
        self.at = self.off = 0
        for b in rows(s):
            self.log.append((b, WHITE, False))
        self.paint()
        color(BLUE)
        D.draw_text(8, 184, "...")
        for t in answer(s):
            c = RED if t[:1] == "?" else GREEN
            if t[:1] == NOTE:               # (words: not drawn as a formula)
                self.log.append((tbox(t[1:31]), GREY, False))
                continue
            if t[:1] == WORK:
                for b in rows(t[1:], 290):
                    self.log.append((move_in(b), BLUE, False))
                continue
            for b in rows(t[2:] if t[:2] in ("= ", "? ") else t):
                self.log.append((b, c, True))
        self.log = self.log[-40:]
        self.paint()

    def recall(self, n):
        p = self.pick + n
        if 0 <= p <= len(self.old):
            self.pick = p
            self.s = self.old[p] if p < len(self.old) else ""
            self.at = len(self.s)

    def menu(self, i):
        name, items = MENUS[i]
        if name == "Graph":
            self.graph()
            return
        n = 0
        full = True
        h = len(items) * 18 + 6
        while True:
            for k in range(len(items)):
                if full or k in (n, was):
                    color(BLUE if k == n else BAR)
                    fill(10, 190 - h + 3 + k * 18, 300, 18)
                    color(BACK if k == n else WHITE)
                    D.draw_text(16, 190 - h + 22 + k * 18, str(k + 1) + " " + items[k][0])
            full = False
            was = n
            k = press()
            if k == 25:
                n = (n - 1) % len(items)
            elif k == 34:
                n = (n + 1) % len(items)
            elif k == 105 or k in (92, 93, 94, 82, 83, 84, 72) and (92, 93, 94, 82, 83, 84, 72).index(k) < len(items):
                t = items[n if k == 105 else (92, 93, 94, 82, 83, 84, 72).index(k)][1]
                if t is None:
                    self.help()
                elif t == 0:
                    self.steps()
                else:
                    self.put(t)
                return
            elif k in (45, 22, 24, 26, 23) or 11 <= k <= 15:
                return

    def steps(self):
        STEPS[0] = not STEPS[0]
        self.off = 0
        self.log.append((tbox("Steps: " + ("on" if STEPS[0] else "off")), GREY, True))

    def help(self):
        color(BACK)
        fill(0, 0, 320, 210)
        for i in range(len(HELP)):
            color(BLUE if i in (0,) else WHITE)
            if HELP[i]:
                D.draw_text(6, 18 + i * 16, HELP[i])
        press()
        self.bar()

    def graph(self):
        s = self.s.strip() or (self.old[-1] if self.old else "x^2")
        try:
            k = s.split("=")
            a = read(k[-1]) if len(k) < 2 or k[0].strip() in ("y", "f(x)") else add(read(k[0]), read(k[1]), -1)
            if letters(a) - {"x"}:
                raise Bad("only x in a graph")
        except (Bad, ZeroDivisionError, ValueError, OverflowError) as e:
            self.log.append((tbox(str(e)), RED, True))
            return
        mx, r, my, ry = 0.0, 10.0, 0.0, 0.0
        t = None
        while True:
            v = []
            for i in range(161):
                try:
                    v.append(float(value(a, {"x": mx + (i - 80) * r / 80})))
                except (ValueError, OverflowError, ZeroDivisionError, TypeError):
                    v.append(None)
            if not ry:                      # the height: what most of the curve needs
                q = sorted([w for w in v if w is not None and abs(w) < 1e12])
                q = q[len(q) // 10:len(q) - len(q) // 10] or [-1.0, 1.0]
                my, ry = (0.0, 10.0) if len([w for w in q if -10 <= w <= 10]) * 6 > len(q) and max(q) - min(q) > 2 else ((q[0] + q[-1]) / 2, max((q[-1] - q[0]) * 0.6, 1.0))
            color(BACK)
            fill(0, 0, 320, 210)
            color(BAR)
            x0 = int(160 - mx / r * 160)
            y0 = int(95 + my / ry * 95)
            if 0 <= x0 < 319:
                fill(x0, 0, 2, 190)
            if 0 <= y0 < 189:
                fill(0, y0, 320, 2)
            color(GREEN)
            last = None
            for i in range(161):
                y = v[i]
                if y is None or abs(y - my) > 4 * ry:
                    last = None
                    continue
                y = int(95 - (y - my) / ry * 95)
                p = y if last is None else last
                lo, hi = max(0, min(p, y)), min(190, max(p, y) + 2)
                if hi - lo > 1:
                    fill(i * 2, lo, 2, hi - lo)
                last = y
            while True:
                color(BAR)
                fill(0, 190, 320, 20)
                color(WHITE)
                if t is None:
                    D.draw_text(4, 210, "x %.4g..%.4g  +- zoom" % (mx - r, mx + r))
                else:
                    D.draw_text(4, 210, "x=%.5g y=%s" % (mx + (t - 80) * r / 80, "none" if v[t] is None else "%.5g" % v[t]))
                    y = None if v[t] is None else int(95 - (v[t] - my) / ry * 95)
                    if y is not None and 3 < y < 186:
                        color(RED)
                        fill(t * 2 - 2, y - 2, 6, 6)
                k = press()
                if k in (24, 26):
                    t = 80 if t is None else max(0, min(160, t + (2 if k == 26 else -2)))
                    continue
                break
            if k == 85:
                r /= 2
                ry = 0.0
            elif k in (75, 104):
                r *= 2
                ry = 0.0
            elif k == 25:
                my += ry / 2
            elif k == 34:
                my -= ry / 2
            else:
                break
            if t is not None:
                mx += (t - 80) * r / 80 * (2 if k == 85 else 0.5 if k in (75, 104) else 0)
                t = None
        color(BACK)
        fill(0, 0, 320, 210)
        self.bar()

    def key(self, k):
        # -> False: the end. What changed is painted here
        m = self.mod
        if k != 45:
            self.bye = False
        if k == 21:
            self.mod = "" if m == "2nd" else "2nd"
        elif k == 31:
            self.mod = "lock" if m == "2nd" else "" if m else "alpha"
        else:
            if m != "lock":
                self.mod = ""
            n = len(self.log)
            if k == 105:
                self.enter()
                return True
            if 11 <= k <= 15:
                self.menu(k - 11)
                self.paint()
                return True
            if k == 22 and m == "2nd":      # quit
                return False
            if k == 22:                     # mode
                self.steps()
                self.paint()
                return True
            if m == "2nd" and k in (25, 34):
                self.off = max(0, self.off + (90 if k == 25 else -90))
                self.paint()
                return True
            if k == 45:
                if not self.s:              # (one clear too many is quick, a new start takes 80 s)
                    if self.bye:
                        return False
                    self.bye = True
                    color(LINE)
                    fill(0, 188 - self.h, 320, self.h)
                    color(GREY)
                    D.draw_text(8, 184, "clear again: end")
                    return True
                self.s = ""
                self.at = 0
            elif k == 23:
                if self.at:
                    w = 1
                    for t in list(KEYS.values()) + list(KEYS2.values()):       # sin( goes as it came
                        if len(t) > 2 and self.s[:self.at].endswith(t):
                            w = max(w, len(t))
                    self.s = self.s[:self.at - w] + self.s[self.at:]
                    self.at -= w
            elif k == 24:
                self.at = 0 if m == "2nd" else max(0, self.at - 1)
            elif k == 26:
                self.at = len(self.s) if m == "2nd" else min(len(self.s), self.at + 1)
            elif k == 25:
                self.recall(-1)
            elif k == 34:
                self.recall(1)
            elif m in ("alpha", "lock") and k in LET:
                self.put("abcdefghijklmnopqrstuvwxyz"[LET.index(k)])
            elif m == "2nd" and k in KEYS2:
                self.put(KEYS2[k])
            elif k in KEYS:
                self.put(KEYS[k])
            self.paint(False)
            return True
        self.state()
        return True

    def run(self):
        self.bar()
        self.paint()
        while self.key(press()):
            pass
        T.disp_clr()
