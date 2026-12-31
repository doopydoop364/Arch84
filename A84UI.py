# A84UI: terminals (Arch84 module 5/10)
# Verified on a TI-84 Evo (OS 7.0): get_key(1) blocks and returns the
# positional key code, get_key(0) returns 0 when no key is down,
# disp_at(row, text, align) with rows 1..10 and 31 columns.
from A84FS import BLK, CLR, ERR, ms_since, now_ms

ROWS = 10
COLS = 31


def strip(s):
    # a line as plain text: no error mark, no colour markers
    s = s.replace(ERR, "")
    i = s.find(CLR)
    while i >= 0:
        if s[i + 1:i + 2] == "^":
            s = s[:i + 2] + " " * 14 + s[i + 16:]       # (a picture, A84GX.draw_row)
        s = s[:i] + s[i + 2:]
        i = s.find(CLR)
    return s.replace(BLK, "#")


def row_end(s, i, cols):
    # where the row that starts at i ends: after the last space that fits; only a word longer than a row breaks inside
    k = i + cols
    if k < len(s) and s[k] != " ":
        j = s.rfind(" ", i, k) + 1
        if s[i:j].strip() != "":
            return j
    return k


def wrap(s, cols):
    # rows of a line that is too long. A colour marker takes no room, and the next row goes on in the same colour
    out = []
    c = ""
    t = strip(s)
    i = 0
    while i < len(t):
        n = row_end(t, i, cols) - i
        i += n
        r = c
        m = s.find(CLR)
        while 0 <= m <= n:
            c = s[m:m + 2]
            r += s[:m + 2]
            s = s[m + 2:]
            n -= m
            m = s.find(CLR)
        out.append(r + s[:n])
        s = s[n:]
        if s[:1] == " ":                # (the row ended with a word)
            s = s[1:]
            i += 1
    return out


# key code -> char. Letters live on the green alpha layer.
LET_CODES = (41, 42, 43, 51, 52, 53, 54, 55, 61, 62, 63, 64, 65, 71, 72,
             73, 74, 75, 81, 82, 83, 84, 85, 91, 92, 93)
ALPHA = {95: '"', 102: " ", 103: ":", 104: "?"}
for _i in range(26):
    ALPHA[LET_CODES[_i]] = "abcdefghijklmnopqrstuvwxyz"[_i]
NORM = {
    11: '"', 12: "'", 13: "$", 14: ">", 15: "=", 33: "~", 41: ">", 51: "^",
    55: "/", 62: ",", 63: "(", 64: ")", 65: "*", 72: "7", 73: "8",
    74: "9", 75: "-", 82: "4", 83: "5", 84: "6", 85: "+", 92: "1",
    53: "<", 52: "|", 61: "\\", 54: ";", 44: "&",
    93: "2", 94: "3", 95: " ", 102: "0", 103: ".", 104: "_",
}
ACT = {22: "tab", 23: "bs", 24: "left", 25: "up", 26: "right", 34: "down",
       45: "clear", 105: "enter"}
ACT2 = {23: "del", 24: "home", 26: "end", 25: "pgup", 34: "pgdn", 105: "search"}     # 105: "entry"
# 2nd + 1 2 3 5: what shift + the digit types on a PC keyboard; 2nd + window (') is `
SEC = {52: "&", 41: ">", 63: "{", 64: "}", 75: "[", 85: "]", 92: "!", 93: "@", 94: "#", 83: "%", 12: "`"}


class TiTerm:
    # text-console terminal (disp_at); GfxTerm in A84GX draws in color
    def __init__(self, ti):
        self.ti = ti
        self.rows = ROWS
        self.cols = COLS
        self.lines = []
        self.off = 0
        self.mod = ""
        self.went = 0           # was poweroff typed because of power()?
        self.up = False
        self.prev = []
        self.keys = []  # pressed while something else was running
        self.nw = 0     # lines added by the last write()
        self.at = None  # when the last key was pressed (autosave waits for a pause)

    def write(self, text):
        if "\x1b" in text:
            from A84P1 import ansi
            text = ansi(self, text)
        n0 = len(self.lines)
        mark = ""
        if text.startswith(ERR):
            mark = ERR
            text = text[1:]
        for line in text.split("\n"):
            # (nothing is allocated for a line that fits: what is made before a line that stays splits the free memory)
            if len(line) <= self.cols or CLR in line and len(strip(line)) <= self.cols:
                self.lines.append(mark + line)
                continue
            for part in wrap(line, self.cols):
                self.lines.append(mark + part)
        if text.endswith("\n"):
            self.lines.pop()
        self.nw = len(self.lines) - n0
        self.lines = self.lines[-self.rows * 8:]
        self.off = 0

    def echo(self, text):
        self.write(text + "\n")

    def clear(self):
        self.lines = []
        self.off = 0

    def reset(self):
        self.ti.disp_clr()
        self.prev = []

    def close(self):
        self.reset()
        for line in self.lines[-(self.rows - 1):]:
            print(strip(line))

    def translate(self, k):
        # raw key code -> char / action name, or None (modifier or unknown)
        m = self.mod
        if k == 32:             # (the bridge's: nobody pressed it, so ALPHA stays)
            return None
        if k == 21:
            if m == "alpha" or m == "lock":
                self.up = True
            elif m == "2nd":
                self.mod = ""
            else:
                self.mod = "2nd"
            return None
        if k == 31:
            if m == "2nd":
                self.mod = "lock"
            elif m == "":
                self.mod = "alpha"
            else:
                self.mod = ""
            return None
        if m == "2nd":
            self.mod = ""
            m = ""
            if k in ACT2:
                return ACT2[k]
            if k in SEC:
                return SEC[k]
        if k in ACT:
            if m == "alpha":
                self.mod = ""
            return ACT[k]
        if (m == "alpha" or m == "lock") and k in ALPHA:
            c = ALPHA[k]
            if self.up:
                c = c.upper()
                self.up = False
            if m == "alpha":
                self.mod = ""
            return c
        if m == "alpha":
            self.mod = ""
        return NORM.get(k)

    def read_key(self):
        self.lastkey = k = self.keys.pop(0) if self.keys else self.ti.get_key(1)
        self.waiting(k)
        self.at = now_ms()
        return k

    def waiting(self, last):
        # keep the keys pressed meanwhile (a pause must not lose them); the same one again is a held key.
        # -> was CLEAR among them?
        q = self.keys
        if q:
            last = q[-1]
        while True:
            k = self.ti.get_key(0)
            if not k:
                return False
            if k == 45 and last is None:
                return True
            if k != last and len(q) < 60:
                q.append(k)
            last = k

    def cancelled(self):
        # is CLEAR pressed? (looked at while loops and scripts run)
        if self.waiting(None) or 45 in self.keys:
            self.keys = []
            return True
        return False

    def scroll_by(self, ed):
        self.off += ed.scroll
        if self.off > len(self.lines) - 1:
            self.off = len(self.lines) - 1
        if self.off < 0:
            self.off = 0
        ed.scroll = 0

    def shown(self, space):
        end = len(self.lines) - self.off
        if end < 0:
            end = 0
        return self.lines[max(0, end - space):end]

    def draw(self, prompt, ed):
        # rows 1..rows-1: scrollback then the input line; last row: hint
        text = prompt + ed.buf[:ed.pos] + "|" + ed.buf[ed.pos:]
        inrows = wrap(text, self.cols)
        area = self.rows - 1
        maxin = area - 1
        if len(inrows) > maxin:
            n = len(prompt) + ed.pos
            while len(inrows) > maxin and len("".join(inrows[:-1])) > n:
                inrows.pop()            # (rows after the cursor's)
            inrows = inrows[-maxin:]
        out = [strip(l) for l in self.shown(area - len(inrows))]
        out.extend(inrows)
        while len(out) < area:
            out.append("")
        flag = ""
        if self.up:
            flag = "^ "
        out.append((flag + ed.hint)[:self.cols])
        self.paint(out)

    def paint(self, out):
        # draw only the rows that changed since the last frame
        for i in range(self.rows):
            s = out[i] + " " * (self.cols - len(out[i]))
            if i >= len(self.prev) or self.prev[i] != s:
                self.ti.disp_at(i + 1, s, "left")
            out[i] = s
        self.prev = out

    def post(self, text, pending=False):
        # boot/progress output: show it right now. A pending line is only
        # drawn (not kept) and gets replaced by the next real line.
        if pending:
            out = self.lines[-(self.rows - 1):] + [text.rstrip("\n")[:self.cols]]
        else:
            self.write(text)
            out = self.lines[-self.rows:]
        out = [strip(l) for l in out]
        while len(out) < self.rows:
            out.append("")
        self.paint(out)

    def safe_key(self, tick=None):
        # hold CLEAR while Arch84 starts to skip the startup files
        t0 = now_ms()
        while True:
            if self.ti.get_key(0) == 45:
                return True
            if tick is not None:
                tick()
            d = ms_since(t0)        # ticks_diff: correct across a counter wrap
            if d is None or d > 500:
                return False

    def busy(self):
        # a command is running: show the submitted line and a cursor on a
        # fresh line below it
        out = [strip(l) for l in self.lines[-(self.rows - 1):]]
        out.append("|")
        while len(out) < self.rows:
            out.append("")
        self.paint(out)

    def power(self, *a):
        # was 2nd + ON pressed? From then on there are only CLEARs, until Arch84 has ended (arch84_gfx.c, raw_key)
        f = getattr(self.ti, "power", None)
        return f is not None and f(*a)

    def readline(self, prompt, ed):
        self.reset()
        while not ed.done:
            self.draw(prompt, ed)
            if ed.due and not self.keys:
                from A84FZ import quiet
                if quiet(self) and ed.look():       # (while typing goes on there is no time for suggestions)
                    self.draw(prompt, ed)
            k = self.read_key()
            a = self.translate(k)
            if a is not None:
                ed.feed(a)
                # (back here after a poweroff: it could not save. If nobody asked for it, go on)
                if k == 45 and not ed.more and self.power(*[-3] * self.went):
                    ed.set_buf("poweroff")
                    ed.done = True
                    self.went = 1
                if ed.scroll != 0:
                    self.scroll_by(ed)
            elif k != 21 and k != 31 and k != 32:       # (32: the network bridge's keepalive press)
                ed.hint = "key " + str(k)
        self.mod = ""
        self.up = False
        return ed.buf
