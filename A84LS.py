# A84LS: less, more - look through files and pipes (Arch84 module, lazily loaded). Only a window of the text is in
# memory; going back past it reads from the start again. Registers itself into COMMANDS.
# Keys: arrows, ENTER one line; 2nd+up/down, space, b, f, u, d pages; g G start end; / ? search, n N again; q CLEAR quit
from A84FS import VFSError
from A84CD import COMMANDS

KEEP = 240          # screen rows in memory


def folded(s, cols):
    # a line as screen rows, broken at spaces; only a word longer than a row breaks inside
    s = s.replace("\t", "    ")
    while len(s) > cols:
        k = s.rfind(" ", 0, cols + 1)
        if s[:k + 1].strip() == "":
            yield s[:cols]
            s = s[cols:]
        else:
            yield s[:k]
            s = s[k + 1:]
    yield s


class Text:
    # screen rows of a text, by number
    def __init__(self, lines, cols):
        self.lines = lines      # function -> new iterator of lines
        self.cols = cols
        self.total = None       # rows, once the end was seen
        self.restart()

    def restart(self):
        self.it = self.lines()
        self.base = 0
        self.rows = []

    def row(self, i):
        # row i, or None behind the end
        if i < self.base:
            self.restart()
        while i >= self.base + len(self.rows):
            if self.total is not None and i >= self.total:
                return None
            line = None
            for line in self.it:        # (the next one: next() has no default here)
                break
            if line is None:
                self.total = self.base + len(self.rows)
                return None
            for r in folded(line, self.cols):
                self.rows.append(r)
            if len(self.rows) > KEEP and i >= self.base + KEEP // 2:
                k = len(self.rows) - KEEP // 2
                self.rows = self.rows[k:]
                self.base += k
                if i < self.base:       # one very long line
                    self.restart()
                    return ""
        return self.rows[i - self.base]


class Less:
    def __init__(self, sh, names):
        self.sh = sh
        self.term = sh.term
        self.names = names
        self.box = sh.given() if "-" in names else None
        self.data = self.box and self.box[0]
        self.k = 0
        self.h = self.term.rows - 1
        self.pat = None
        self.back = False
        self.msg = ""
        self.cmd = None         # the search being typed

    def lines(self, name):
        # from the start, each time
        if name == "-":
            self.box[0] = self.data
            self.sh.stdin = self.box
        return self.sh.lines(name)

    def open(self, k):
        name = self.names[k]
        self.text = Text(lambda: self.lines(name), self.term.cols)
        self.text.row(0)        # a missing file raises here
        self.k = k
        self.top = 0

    def go(self, top):
        while top > 0 and self.text.row(top + self.h - 1) is None:
            t = self.text.total
            if top <= t - self.h or t <= self.h:
                break
            top = t - self.h
        self.top = top if top > 0 and self.text.row(self.h) is not None else 0

    def find(self, start, step):
        i = start
        n = 0
        while i >= 0:
            r = self.text.row(i)
            if r is None:
                break
            if self.pat.search(r) is not None:
                self.go(i)
                if self.top != i:
                    self.msg = "found"      # near the end: it is on this screen, coloured
                return
            i += step
            n += 1
            if n % 50 == 0 and self.term.cancelled():
                return
        self.msg = "not found"

    def search(self, again=1):
        if self.pat is None:
            self.msg = "no search yet"
        else:
            step = again if not self.back else -again
            self.find(self.top + step, step)

    def segs(self, r):
        # a row with what was searched in colour
        out = []
        i = 0
        while self.pat is not None and i <= len(r):
            m = self.pat.search(r, i)
            if m is None:
                break
            if m[1] == m[0]:
                i = m[1] + 1
                continue
            out.append((r[i:m[0]], "w"))
            out.append((r[m[0]:m[1]], "y"))
            i = m[1]
        out.append((r[i:], "w"))
        return [x for x in out if x[0]]

    def paint(self):
        gfx = hasattr(self.term, "td")
        out = []
        for i in range(self.h):
            r = self.text.row(self.top + i)
            if gfx:
                out.append([("~", "d")] if r is None else self.segs(r))
            else:
                out.append("~" if r is None else r)
        end = self.text.row(self.top + self.h) is None
        if self.cmd is not None:
            st = ("?" if self.back else "/") + self.cmd
        else:
            st = "" if self.names[self.k] == "-" else self.names[self.k].split("/")[-1][:14] + " "
            if len(self.names) > 1:
                st += "(" + str(self.k + 1) + "/" + str(len(self.names)) + ") "
            t = self.text.total
            st += str(self.top + 1) + ("/" + str(t) if t is not None else "")
            st += " " + (self.msg or ("(END) q quits" if end else ""))
        self.msg = ""
        if gfx:
            out.append([(st[:self.term.cols - 1], "y" if self.cmd is not None else "b")] + ([(" ", "c")] if self.cmd is not None else []))
        else:
            out.append(st[:self.term.cols])
        self.term.paint(out)

    def key(self, a):
        # -> True to leave
        h = self.h
        if self.cmd is not None:
            if a == "enter":
                if self.cmd:
                    RE = self.sh.helper("A84RE")
                    try:
                        self.pat = RE.Pattern(self.cmd, True, self.cmd == self.cmd.lower())
                    except RE.PatternError as e:
                        self.msg = str(e)
                        self.cmd = None
                        return False
                self.cmd = None
                if self.pat is not None:
                    self.find(self.top + (-1 if self.back else 0 if self.top == 0 else 1), -1 if self.back else 1)
            elif a == "clear":
                self.cmd = None
            elif a == "bs":
                self.cmd = self.cmd[:-1] if self.cmd else None
            elif len(a) == 1:
                self.cmd += a
            return False
        if a == "clear" or a == "q" or a == "Q":
            return True
        if a == "down" or a == "enter" or a == "j" or a == "e":
            self.go(self.top + 1)
        elif a == "up" or a == "k" or a == "y":
            self.go(self.top - 1)
        elif a == "pgdn" or a == " " or a == "f":
            self.go(self.top + h)
        elif a == "pgup" or a == "b":
            self.go(self.top - h)
        elif a == "d":
            self.go(self.top + h // 2)
        elif a == "u":
            self.go(self.top - h // 2)
        elif a == "g" or a == "home" or a == "<":
            self.go(0)
        elif a == "G" or a == "end" or a == ">":
            i = self.top
            while self.text.total is None and self.text.row(i) is not None:
                i += 1
            self.go(max(0, self.text.total - h))
        elif a == "/" or a == "?":
            self.back = a == "?"
            self.cmd = ""
        elif a == "n":
            self.search()
        elif a == "N":
            self.search(-1)
        elif a == "right" or a == "left":
            k = self.k + (1 if a == "right" else -1)
            if 0 <= k < len(self.names):
                self.open(k)
            else:
                self.msg = "no other file"
        elif a == "h":
            self.msg = "/ n N g G space b q"
        return False


def cmd_less(sh, args):
    names = [a for a in args if a == "-" or a[:1] != "-"]
    if not names:
        if sh.stdin is None:
            sh.err("usage: less FILE...   or   COMMAND | less")
            return 1
        names = ["-"]
    term = sh.term
    if sh._sink is not None or not hasattr(term, "translate"):
        return sh.find_command("cat")(sh, names)
    sh.flush_out()
    less = Less(sh, names)
    try:
        less.open(0)
    except VFSError as e:
        sh.err("less: " + names[0] + ": " + str(e))
        return 1
    if less.text.row(less.h) is None and len(names) == 1 and names[0] == "-":
        less.box[0] = less.data
        sh.stdin = less.box
        return sh.find_command("cat")(sh, names)            # it fits the screen: like less -F
    term.reset()
    st = 0
    while True:
        try:
            less.paint()
            a = term.translate(term.read_key())
            if a is not None and less.key(a):
                break
        except VFSError as e:
            less.msg = str(e)[:30]
        except MemoryError:
            import gc
            less.text.restart()
            gc.collect()
            less.msg = "out of memory"
        except EOFError:
            st = 1
            break
    term.mod = ""
    term.up = False
    return st


COMMANDS["less"] = cmd_less
COMMANDS["more"] = cmd_less
