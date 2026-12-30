# A84SX: the shell's harder expansions (Arch84 module, loaded the first time a line needs one):
# $(command), subshells, one word, matching a pattern. Maths is in A84SM, ${...} in A84SV, files in A84SG.
from A84FS import dtext
from A84PE import expand, mark, skip, unmark
from A84CD import JOBS



def subst(sh, text, how=0):
    # what a `...`, $(...), $((...)) or ${...} stands for; how: the keep of word()
    if text[0] == "`":
        return capture(sh, text[1:-1].replace("\\`", "`").replace("\\$", "$").replace("\\\\", "\\"))
    if text[1] == "{":
        return sh.helper("A84SV").braces(sh, text[2:-1], how)
    return capture(sh, text[2:-1])


def apart(sh, fn, arg):
    # a subshell: its folder, variables and `exit` are its own
    env = sh.k.env
    old = dict(env)
    keep = (sh.cwd, sh.opts, sh.args, sh._loop, sh.hidden, sh.traps, sh.stdin, sh._sink, sh._esink)
    sh.traps = {}
    sh.hidden = set(sh.hidden)
    sh._loop += 1
    sh._apart += 1
    try:
        fn(arg)
        if sh.traps:
            sh.helper("A84SE").fire(sh, "EXIT")
        sh.flush_out()
    finally:
        sh._apart -= 1
        sh.cwd, sh.opts, sh.args, sh._loop, sh.hidden, sh.traps, sh.stdin, sh._sink, sh._esink = keep
        sh._jump = ""
        env.clear()
        env.update(old)


def capture(sh, code):
    if code.strip()[:1] == "<":
        code = "cat " + code
    sh.flush_out()          # (what a program printed before this is not part of the answer)
    sink = sh._sink
    opts = sh.opts
    sh.opts = opts.replace("e", "")         # (as in bash: set -e goes into ( ), not into $( ))
    sh._sink = box = [""]
    try:
        apart(sh, sh.execute, code)
        if JOBS:
            sh.helper("A84PJ").drain(sh, box)
    finally:
        sh._sink = sink
        sh.opts = opts
    sh._sub = sh.status
    return dtext(box[0]).rstrip("\n")


def word(sh, s, keep=False):
    # expand one word as inside ${X:-word}: no splitting. keep: quoted * ? [ stay marked (a pattern);
    # keep = 2: quoted characters are made plain for a search pattern (=~); 3: a quoted & or \ is marked (${x/a/<&>});
    # the word of ${X:-word}: 4 inside "...", where a ' is plain, 5 outside: quoted text stays between two \x18 for fields()
    def lit(t):
        if keep == 4:
            return t
        if keep == 5:
            return "\x18" + mark(t) + "\x18"
        if keep == 3:
            return t.replace("&", "\x15").replace("\\", "\x16")
        if keep != 2:
            return mark(t)
        return "".join(["\\" + c if c in "\\.[]*^$+?{}()|" else c for c in t])
    out = []
    i = 0
    q = ""
    env = sh.vars()
    while i < len(s):
        c = s[i]
        if c == "\\" and q != "'" and i + 1 < len(s):
            c = s[i + 1]
            if c != "\n":
                # in "..." the \ stays before most characters (but not in "${X:-"..."}")
                gone = (q == "") != (keep == 4) or c in '$`"\\' or (c == "}" and q == "")
                out.append(lit(c if gone else "\\" + c))
            i += 2
        elif (c == '"' or (c == "'" and keep != 4)) and (q == "" or q == c):
            q = "" if q else c
            if keep == 5:
                out.append(lit(""))
            i += 1
        elif c == "$" and s[i + 1:i + 2] == "'" and q == "":      # $'...'
            k = skip(s, i)
            from A84SP import unescape
            out.append(lit(unescape(s[i + 2:k - 1].replace("\\'", "'").replace('\\"', '"'))))
            i = k
        elif (c == "$" or c == "`") and q != "'":
            w = None
            if keep == 5 and q and s[i + 1:i + 2] in ("@", "{"):        # "$@", "${a[@]}": one word each
                k = i + 2 if s[i + 1] == "@" else skip(s, i)
                if "@" in s[i:k]:
                    w = sh.items(s[i + 2:k - 1] or "@")
            if w is None:
                env['"'] = 4 if q else keep
                t, i = expand(s, i, env)
                if keep == 1 and q == "" and "\\" in t:       # a \ out of a variable: the next character is plain
                    k = t.find("\\")
                    while 0 <= k < len(t) - 1:
                        t = t[:k] + mark(t[k + 1]) + t[k + 2:]
                        k = t.find("\\", k + 1)
                out.append(lit(t) if q else t)
            else:
                out.append("\x19".join([lit(x) for x in w]))
                i = k
        elif c == "~" and i == 0 and s[1:2] in ("", "/") and keep != 4:
            out.append(env.get("HOME", ""))
            i += 1
        else:
            out.append(lit(c) if q else c)
            i += 1
    s = "".join(out)
    return s if keep else unmark(s)


def fields(t, ifs, w):
    # the words of an unquoted $X, cut at the characters of IFS: spaces, tabs and new lines count as one, of the others
    # each ends a word. What is between two \x18 is quoted (word(..., 5)). w: "" when a word stands right before it, which
    # the first one continues, or None. Also: does it end with a cut?
    out = []
    q = cut = False                 # (cut: the last thing was one of the others, or spaces after it)
    for c in t:
        if c == "\x18":
            q = not q
            w = w or ""
        elif not q and (c == "\x19" or c in ifs):
            soft = c in " \t\n\x19"
            if w is not None or not soft and (cut or not out):
                out.append(w or "")
            cut = not soft or cut and w is None
            w = None
        else:
            w = (w or "") + c
    if w is not None:
        out.append(w)
    return out, w is None


def inside(name, c):
    # [:name:]
    low = "a" <= c <= "z"
    up = "A" <= c <= "Z"
    num = "0" <= c <= "9"
    if name == "xdigit":
        return num or "a" <= c.lower() <= "f"
    if name == "punct":
        return "!" <= c <= "~" and not (low or up or num)
    if name in ("space", "blank"):
        return c in (" \t\n\r" if name == "space" else " \t")
    return (low and name in ("alpha", "alnum", "lower")) or (up and name in ("alpha", "alnum", "upper")) or (num and name in ("alnum", "digit"))


def match(pat, s):
    # * ? [a-z] [!a-z]; quoted ones are marked and match themselves
    p = i = back = 0
    star = -1
    while i < len(s):
        c = pat[p:p + 1]
        if c == "*":
            star = p
            back = i
            p += 1
            continue
        ok = False
        nxt = p + 1
        if c == "?":
            ok = True
        elif c == "[" and pat.find("]", p + 2) > 0:
            nxt = pat.find("]", p + 3 if pat[p + 1] in "!^" else p + 2)
            while pat.rfind("[:", p, nxt) >= 0 and pat[nxt - 1] == ":" and pat.find("]", nxt + 1) > 0:      # [[:alpha:]]
                nxt = pat.find("]", nxt + 1)
            t = pat[p + 1:nxt]
            nxt += 1
            neg = t[0] in "!^"
            if neg:
                t = t[1:]
            k = 0
            while k < len(t):
                if t[k:k + 2] == "[:" and t.find(":]", k) > 0:
                    e = t.find(":]", k)
                    ok = ok or inside(t[k + 2:e], s[i])
                    k = e + 2
                elif t[k + 1:k + 2] == "-" and k + 2 < len(t):
                    ok = ok or t[k] <= s[i] <= t[k + 2]
                    k += 3
                else:
                    ok = ok or t[k] == s[i]
                    k += 1
            ok = ok != neg
        elif c != "":
            ok = unmark(c) == s[i]
        if ok:
            p = nxt
            i += 1
        elif star >= 0:
            p = star + 1
            back += 1
            i = back
        else:
            return False
    return pat[p:].replace("*", "") == ""
