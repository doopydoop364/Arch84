# A84AT: awk, reading the words of a program (Arch84 module, loaded by A84AK and gone before the next stage).
KEYS = ("BEGIN END function func if else while for do break continue next exit return delete in getline print printf ")
FUNCS = ("length substr index split sub gsub match sprintf tolower toupper sin cos atan2 exp log sqrt int rand srand "
         "system close fflush gensub systime strftime ")
OPS = ("**=", "&&", "||", "++", "--", "+=", "-=", "*=", "/=", "%=", "^=", "==", "<=", ">=", "!=", "!~", ">>", "**")
ESC = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", '"': '"', "/": "/", "a": "\x07", "b": "\x08", "f": "\x0c", "v": "\x0b"}
VALUE = ("num", "str", "re", "name", ")", "]", "$", "++", "--", "func0")


class AwkError(Exception):
    pass


def digits(s, i):
    # -> the number that starts at i, and where it ends
    j = i
    n = len(s)
    if s[i:i + 2] in ("0x", "0X"):
        i += 2
        while i < n and s[i] in "0123456789abcdefABCDEF":
            i += 1
        return str(int(s[j + 2:i] or "0", 16)), i
    while i < n and ("0" <= s[i] <= "9" or s[i] == "."):
        i += 1
    if s[i:i + 1] in ("e", "E"):
        k = i + 2 if s[i + 1:i + 2] in ("+", "-") else i + 1
        if "0" <= s[k:k + 1] <= "9":
            i = k
            while i < n and "0" <= s[i] <= "9":
                i += 1
    t = s[j:i]
    if t.isdigit():             # 017 is octal
        t = str(int(t, 8 if t[0] == "0" and "8" not in t and "9" not in t else 10))
    return t, i


def escaped(s, i, q):
    # the character after a backslash
    c = s[i]
    i += 1
    if q == "/":
        return c if c == "/" or c == '"' else ESC[c] if c in "ntr" else "\\" + c, i
    if c == "\n":
        return "", i
    if "0" <= c <= "7":
        k = i
        while k < i + 2 and "0" <= s[k:k + 1] <= "7":
            k += 1
        return chr(int(s[i - 1:k], 8)), k
    return ESC.get(c, "\\" + c), i


def quoted(s, i, q):
    # "text" or /pattern/, from behind its first quote
    b = []
    inside = False              # of [ ] in a pattern, where / is a character
    while True:
        c = s[i:i + 1]
        i += 1
        if c == "" or c == "\n":
            raise AwkError("unterminated " + ("string" if q == '"' else "regexp"))
        if c == q and not inside:
            return "".join(b), i
        if c == "\\" and i < len(s):
            c, i = escaped(s, i, q)
        elif q == "/" and c == "[" and not inside:
            inside = True
            for x in "^]":
                if s[i:i + 1] == x:
                    c += x
                    i += 1
        elif q == "/" and c == "]":
            inside = False
        b.append(c)


def word(s, i):
    j = i
    while i < len(s) and (s[i] == "_" or s[i].isalpha() or s[i].isdigit()):
        i += 1
    w = s[j:i]
    if (" " + KEYS).find(" " + w + " ") >= 0:
        return "key", w, i
    k = i
    while s[k:k + 1] == " ":
        k += 1
    if (" " + FUNCS).find(" " + w + " ") >= 0:
        return "func" if s[k:k + 1] == "(" else "func0", w, i
    return "call" if s[i:i + 1] == "(" else "name", w, i


def sign(s, i):
    for o in OPS:
        if s.startswith(o, i):
            return o
    if s[i] not in "{}()[];,+-*/%^!<>|?:~$=":
        raise AwkError("syntax error at '" + s[i:i + 12] + "'")
    return s[i]


def tokens(s):
    # [(kind, text)]: num str re name call (a name with its bracket) func (built in) key nl, or an operator itself
    out = []
    i = 0
    n = len(s)
    while i < n:
        c = s[i]
        if c == " " or c == "\t" or c == "\r":
            i += 1
            continue
        if c == "\\" and s[i + 1:i + 2] == "\n":
            i += 2
            continue
        if c == "#":
            while i < n and s[i] != "\n":
                i += 1
            continue
        k = "nl"
        w = ""
        if c == "\n":
            i += 1
        elif "0" <= c <= "9" or c == "." and "0" <= s[i + 1:i + 2] <= "9":
            k = "num"
            w, i = digits(s, i)
        elif c == "_" or c.isalpha():
            k, w, i = word(s, i)
        elif c == '"' or c == "/" and not (out and out[-1][0] in VALUE):
            k = "str" if c == '"' else "re"
            w, i = quoted(s, i + 1, c)
        else:
            w = sign(s, i)
            i += len(w)
            k = w.replace("**", "^")
        out.append((k, w))
    out.append(("nl", ""))
    out.append(("", "the end"))
    return out


OWN = (globals(),)      # for A84CD.empty
