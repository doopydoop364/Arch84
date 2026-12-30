# A84LE: line editor (Arch84 module, split from A84PE)


class LineEditor:
    # Pure state machine: feed() takes a char or action name; no drawing.
    def __init__(self, history, completer):
        self.hist = history
        self.completer = completer
        self.buf = ""
        self.pos = 0
        self.done = False
        self.hi = -1
        self.hprefix = ""
        self.cyc = None
        self.hint = ""
        self.more = False   # reading the rest of an unfinished command
        self.cancel = False
        self.finder = None  # look for what might be meant (A84FZ) whenever nothing is typed for a moment
        self.found = []     # [(line, places of its letters that fit)]
        self.sel = -1       # which of them is in the line now
        self.due = False
        self.files = None
        self.scroll = 0     # requested scrollback delta (consumed by terminal)

    def set_buf(self, s):
        self.buf = s
        self.pos = len(s)

    def insert(self, s):
        self.buf = self.buf[:self.pos] + s + self.buf[self.pos:]
        self.pos += len(s)

    def feed(self, act):
        # act: one printable char to insert, or an action name
        if len(act) == 1:
            self.cyc = None
            self.hi = -1
            self.hint = ""
            self.insert(act)
            self.changed()
            self.update_hint()
            return
        if act != "tab":
            self.cyc = None
        if act != "up" and act != "down" and act != "search":
            self.hi = -1
        self.hint = ""
        if act == "search":
            old = self.hi
            self.hist_move(-1, True)
            self.hint = "2nd+ENTER: older" if self.hi != old else "not in the history"
        elif act == "left":
            if self.pos > 0:
                self.pos -= 1
        elif act == "right":
            if self.pos < len(self.buf):
                self.pos += 1
            else:
                s = self.suggest()
                if s is not None:
                    self.set_buf(s)
        elif act == "home":
            self.pos = 0
        elif act == "end":
            self.pos = len(self.buf)
        elif act == "bs":
            if self.pos > 0:
                self.buf = self.buf[:self.pos - 1] + self.buf[self.pos:]
                self.pos -= 1
                self.changed()
        elif act == "del":
            self.buf = self.buf[:self.pos] + self.buf[self.pos + 1:]
            self.changed()
        elif act == "clear":
            if self.buf == "" and self.more:
                self.done = self.cancel = True      # CLEAR on an empty "> " line gives up
                return
            self.set_buf("")
            self.changed()
        elif act == "enter":
            self.done = True
            return
        elif act == "up":
            if self.sel >= 0:
                self.choose(-1)
            else:
                self.found = []
                self.hist_move(-1)
        elif act == "down":
            if self.hi < 0 and self.found:
                self.choose(1)
            else:
                self.hist_move(1)
        elif act == "tab" and self.completer is not None:
            self.do_tab()
        elif act == "pgup":
            self.scroll = 5
        elif act == "pgdn":
            self.scroll = -5
        if not self.hint:
            self.update_hint()

    def changed(self):
        self.sel = -1
        self.due = self.finder is not None
        if len(self.buf) < 2:
            self.found = []

    def choose(self, d):
        # into the list below the line, and through it; above the first one is what was typed
        if self.sel < 0:
            self.typed = self.buf
        self.sel = min(self.sel + d, len(self.found) - 1)
        self.set_buf(self.found[self.sel][0] if self.sel >= 0 else self.typed)

    def look(self):
        self.due = False
        try:
            old = self.found
            self.found = self.finder(self)
            return old or self.found
        except MemoryError:         # (it is only a help)
            self.found = []
            self.finder = None

    def suggest(self):
        # newest history entry that extends the current line
        if self.buf == "" or self.pos != len(self.buf):
            return None
        i = len(self.hist) - 1
        while i >= 0:
            h = self.hist[i]
            if len(h) > len(self.buf) and h.startswith(self.buf):
                return h
            i -= 1
        return None

    def update_hint(self):
        if self.cyc is not None:
            return
        s = self.suggest()
        if s is not None:
            self.hint = ">" + s[len(self.buf):]

    def hist_move(self, d, anywhere=False):
        # to the next entry that begins with what was typed, or has it anywhere (2nd + ENTER)
        if self.hi == -1:
            if d > 0:
                return
            self.hprefix = self.buf
            i = len(self.hist)
        else:
            i = self.hi
        i += d
        while 0 <= i < len(self.hist):
            if self.hist[i].startswith(self.hprefix) or (anywhere and self.hprefix in self.hist[i]):
                self.hi = i
                self.set_buf(self.hist[i])
                return
            i += d
        if d > 0:
            self.hi = -1
            self.set_buf(self.hprefix)

    def do_tab(self):
        # the completer (A84CP) is loaded at the first Tab
        try:
            from A84CP import tab
            tab(self)
        except (ImportError, MemoryError):
            # a full or fragmented heap can fail a lazy compile: Tab must not lose the input line
            import sys
            sys.modules.pop("A84CP", None)
            self.hint = "no matches"
