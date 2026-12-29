# A84TK: the toolkit for programs that use the whole screen (Arch84 module, lazily loaded): a list to choose from, a
# line to type, a question, a message. See docs/APPS.md.
#   ui = App(sh, "Files")
#   k, i = ui.choose(rows, i, "ENTER opens", "right clear")
from A84LE import LineEditor


class App:
    def __init__(self, sh, title):
        self.sh = sh
        self.t = sh.term
        self.title = title
        self.msg = ""               # shown once in the last row
        self.gfx = hasattr(self.t, "td")
        self.h = self.t.rows - 2    # rows between the title and the last row
        self.w = self.t.cols

    def ok(self):
        # is there a screen to draw on? (not in a pipe, not on a simple terminal)
        return self.sh._sink is None and hasattr(self.t, "translate")

    def paint(self, body, foot=""):
        # body: texts or [(text, colour)...] rows
        w = self.w
        foot = self.msg or foot
        self.msg = ""
        out = [[(self.title[:w], "g")]]
        for r in body[:self.h]:
            out.append([(r[:w], "w")] if isinstance(r, str) else r)
        while len(out) <= self.h:
            out.append([])
        out.append([(foot[:w - 1], "b")])
        if self.gfx:
            self.t.paint([[x for x in r if x[0]] for r in out])
        else:
            self.t.paint(["".join([x[0] for x in r])[:w] for r in out])

    def key(self):
        # the next key: a character or left right up down pgup pgdn home end enter clear bs tab
        a = None
        while a is None:
            a = self.t.translate(self.t.read_key())
        return a

    def choose(self, rows, i=0, foot="", keys="clear"):
        # -> (key, index): "enter" or one of `keys` was pressed. A row is a text or (text, colour)
        n = len(rows)
        h = self.h
        i = max(0, min(i, n - 1))
        top = max(0, i - h // 2)
        keys = keys.split(" ")
        while True:
            top = max(0, min(top, n - h))
            if i < top:
                top = i
            elif i >= top + h:
                top = i - h + 1
            body = []
            for k in range(top, min(n, top + h)):
                r = rows[k]
                c = "w"
                if not isinstance(r, str):
                    r, c = r
                body.append([("> " if k == i else "  ", "y"), (r[:self.w - 2], "y" if k == i else c)])
            self.paint(body or ["  (nothing here)"], foot)
            a = self.key()
            if a == "enter" and n or a in keys:
                return a, i
            if a == "down":
                i = i + 1 if i < n - 1 else 0
            elif a == "up":
                i = i - 1 if i else max(0, n - 1)
            elif a == "pgdn":
                i = min(n - 1, i + h)
            elif a == "pgup":
                i = max(0, i - h)
            elif a == "home":
                i = 0
            elif a == "end":
                i = n - 1
            elif len(a) == 1 and a != " ":
                # a letter: the next row that starts with it
                for k in range(1, n + 1):
                    r = rows[(i + k) % n]
                    if (r if isinstance(r, str) else r[0])[:1].lower() == a.lower():
                        i = (i + k) % n
                        break

    def ask(self, prompt, text="", ed=None):
        # a line typed below what is on the screen; None: CLEAR. ed: another line editor (A84LO.Hidden)
        t = self.t
        t.lines = [self.title, ""]
        ed = ed or LineEditor([], None)
        ed.more = True
        ed.buf = text
        ed.pos = len(text)
        self.reset()
        try:
            line = t.readline(prompt, ed)
        except EOFError:
            line = None
        self.reset()
        return None if line is None or ed.cancel else line

    def yes(self, question):
        k, i = self.choose(["No", "Yes"], 0, question)
        return k == "enter" and i == 1

    def reset(self):
        self.t.mod = ""
        self.t.up = False
        self.t.reset()

    def run(self, line):
        # a shell command with the normal screen; its output stays until a key is pressed when there is any
        t = self.t
        t.lines = []
        self.reset()
        self.sh.execute(line)
        self.sh.flush_out()
        if t.lines:
            t.busy()
            t.read_key()
        self.reset()
        return self.sh.status

    def close(self):
        self.t.lines = []
        self.reset()


def quoted(name):
    # a file name as one word of a command
    return "'" + name.replace("'", "'\\''") + "'"
