# A84FZ: what might be meant (Arch84 module, loaded at the prompt by A84LE.LineEditor.look): old commands and files that have the
# typed letters in this order, as fzf finds them (package fzf). Up to three, the best first
import time
from A84FS import VFSError, ms_since, now_ms

ROWS = 3
WAIT = 120          # ms without a key before it looks
FILES = 300         # so many files at most are looked at


def quiet(t):
    # nothing typed for a moment? (A key that comes is kept: the prompt reads it next)
    t0 = now_ms()
    while True:
        k = t.ti.get_key(0)
        if k:
            t.keys.append(k)
            return False
        if (ms_since(t0) or 0) >= WAIT:
            return True
        time.sleep(0.01)


def points(s, p):
    # as fzf counts: 16 a letter, more at the start of a word and one after the other, less for gaps
    n = run = 0
    old = -2
    for i in p:
        a = s[i - 1] if i else " "
        b = 10 if a == " " else 9 if a in "/,:;|" else 0 if a.isalpha() or a.isdigit() else 8
        if i == old + 1:
            b = max(b, run, 4)
            run = max(run, b)
        else:
            if old >= 0:
                n -= 1 + i - old
            run = b
        n += 16 + (b * 2 if old < 0 else b)
        old = i
    return n


def places(w, s):
    # where the letters of w are in s (both small letters), as close together as the first way through allows, or None
    k = s.find(w)
    if k >= 0:
        # as it is: at the start of a word if there is one
        j = s.find(" " + w)
        k = k if j < 0 else j + 1
        return list(range(k, k + len(w)))
    k = -1
    for c in w:
        k = s.find(c, k + 1)
        if k < 0:
            return None
    p = [k]
    for i in range(len(w) - 2, -1, -1):
        k = s.rfind(w[i], 0, k)
        p.append(k)
    p.reverse()
    return p


def fits(words, s):
    # -> (points, places) or None. Every word has to be there; letters far apart are chance
    s = s.lower()
    n = 0
    at = []
    for w in words:
        p = places(w, s)
        if p is None or p[-1] - p[0] > 3 * len(w) + 4:
            return None
        at += p
        n += points(s, p)
    return n, at


def below(v, d, pre, out):
    for n in v.listdir(d):
        if len(out) >= FILES:
            return
        if n[:1] != ".":
            p = d.rstrip("/") + "/" + n
            if v.isdir(p) and not v.islink(p):
                out.append(pre + n + "/")
                below(v, p, pre + n + "/", out)
            else:
                out.append(pre + n)


def quoted(p):
    for c in p:
        if not (c.isalpha() or c.isdigit() or c in "/._-+,@%"):
            return "'" + p.replace("'", "'\\''") + "'"
    return p


def look(sh, ed):
    # -> [(text, places of the letters)] for the line as typed so far
    buf = ed.buf
    words = buf.lower().split()
    if len(buf.strip()) < 2 or ed.pos != len(buf):
        return []
    out = []
    seen = {buf, ed.suggest()}          # (that one is in the line already, in grey)
    h = ed.hist
    for i in range(len(h) - 1, -1, -1):
        s = h[i]
        if s not in seen:
            seen.add(s)
            m = fits(words, s)
            if m:
                out.append((len(s) // 3 - m[0], len(out), s, m[1]))
    k = buf.rfind(" ") + 1
    w = buf[k:].lower()
    if k and len(w) > 1 and w[0] not in "-'\"$~/.":
        # the last word is a file
        if ed.files is None:
            ed.files = []
            try:
                below(sh.vfs, sh.cwd, "", ed.files)
            except VFSError:
                pass
        n = sum([points(buf.lower(), places(x, buf.lower())) for x in words[:-1]])      # (what is before it fits as it is)
        for p in ed.files:
            m = fits([w], p)
            if m and p.lower() != w:
                q = quoted(p)
                s = buf[:k] + q
                if s not in seen:
                    out.append((len(s) // 3 - m[0] - n, len(p), s, [k + i + (q != p) for i in m[1]]))
    out.sort()
    return [(x[2], x[3]) for x in out[:ROWS]]


def rows(ed, cols):
    # the lines below the input: what fits in green, the chosen one in yellow
    out = []
    for i in range(len(ed.found)):
        s, at = ed.found[i]
        on = i == ed.sel
        c = "y" if on else "d"
        r = [("> " if on else "  ", "y")]
        k = 0
        s = s[:cols - 3]
        while k < len(s):
            e = k
            while e < len(s) and (e in at) == (k in at):
                e += 1
            r.append((s[k:e], "g" if k in at else c))
            k = e
        out.append(r)
    return out
