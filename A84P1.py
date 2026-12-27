# A84P1: the user's own prompt, $PS1 as in bash (Arch84 module, loaded only when there is one: A84SH.prompt)
from A84FS import CLR, mono_s
from A84UI import strip

SGR = "drgybmnw"            # \e[30m ... \e[37m: the letters of A84GX.COL (black would not be seen: grey)


def two(n):
    return ("0" + str(n))[-2:]


def name_end(s, i):
    j = i
    while j < len(s) and (s[j].isdigit() or s[j].isalpha() or s[j] == "_"):
        j += 1
    return j


def ps1(sh):
    env = sh.k.env
    s = env["PS1"]
    out = ""
    i = 0
    while i < len(s):
        c = s[i]
        i += 1
        if c == "$" and i < len(s):
            if s[i] == "?":
                out += str(sh.status)
                i += 1
                continue
            braces = s[i] == "{"
            j = name_end(s, i + braces)
            if j > i + braces:
                out += env.get(s[i + braces:j], "")
                i = j + braces
                continue
        if c != "\\" or i == len(s):
            out += c
            continue
        c = s[i]
        i += 1
        if s[i - 1:i + 2] == "033" or s[i - 1:i + 2] == "x1b":
            c = "e"
            i += 2
        if c == "e":
            j = s.find("m", i)
            if s[i:i + 1] == "[" and j > 0:
                letter = "w"
                for n in s[i + 1:j].split(";"):
                    if len(n) == 2 and n[0] in "39" and n[1] in "01234567":
                        letter = SGR[int(n[1])]
                out += CLR + letter
                i = j + 1
        elif c == "u":
            out += (sh.k.who or env.get("USER", "evo"))
        elif c == "h" or c == "H":
            out += sh.k.hostname()
        elif c == "w" or c == "W":
            p = sh.cwd
            home = env.get("HOME", "")
            if home and (p + "/").startswith(home + "/"):
                p = "~" + p[len(home):]
            out += p[p.rfind("/") + 1:] or "/" if c == "W" else p
        elif c == "$":
            out += "#" if (sh.k.who or env.get("USER")) == "root" else "$"
        elif c in "tAT@":
            if sh.vfs.clk is not None:
                n = (sh.vfs.clk + mono_s()) % 86400
                out += two(n // 3600) + ":" + two(n // 60 % 60) + (":" + two(n % 60) if c in "tT" else "")
        elif c == "!":
            out += str(len(sh.k.history) + 1)
        elif c == "s":
            out += "ash"
        elif c == "n":
            out += " "              # (the prompt is one line here)
        elif c not in "[]":         # (those two are round what cannot be seen)
            out += c
    t = sh.term
    if not hasattr(t, "palette"):
        return strip(out)
    if CLR not in out:
        return out
    if not hasattr(t, "own_echo"):
        t.own_echo = True
        # the terminal cuts long lines without looking for marks: such a line goes there without them. (From here:
        # nobody without a coloured prompt pays for it)
        def echo(text):
            t.write((text if len(strip(text)) <= t.cols else strip(text)) + "\n")
        t.echo = echo
    return out + CLR + "w"
