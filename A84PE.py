# A84PE: shell parser, part 1 (Arch84 module): cutting a line into commands, and $NAME. Part 2 is
# A84PW, the line editor A84LE: separate modules keep each one's compile-time memory peak low.


class ParseError(Exception):
    pass


class More(ParseError):
    pass                    # the text stops in the middle of something: read another line


class Compound(Exception):
    pass                    # loops, functions, here-documents: the whole language is in A84SL


MAX_LINE = 8192             # a command must fit the calculator's small heap
MAX_COMMANDS = 32
MAX_WORDS = 256
MAX_STAGES = 16
KEYWORDS = " if for while until case { ! function [[ "
# quoted * ? [ { travel as these characters until the word is finished, so only unquoted ones are special
MARKS = (("*", "\x11"), ("?", "\x12"), ("[", "\x13"), ("{", "\x14"))


def isname(c):
    return c == "_" or ("a" <= c <= "z") or ("A" <= c <= "Z") or ("0" <= c <= "9")


def mark(s):
    for a, b in MARKS:
        if a in s:
            s = s.replace(a, b)
    return s


def unmark(s):
    for a, b in MARKS:
        if b in s:
            s = s.replace(b, a)
    return s


def magic(w):
    # would this word be replaced by file names (or is it {a,b} / {1..3})?
    return ("*" in w or "?" in w or ("[" in w and w.find("]", w.find("[") + 2) > 0)
            or ("{" in w and "}" in w and ("," in w or ".." in w)))


def first(line, k, pattern):
    # is the word at line[k] where a command starts (so "case" or "esac" is a keyword, not an argument)?
    p = k - 1
    while line[p] in " \t":
        p -= 1
    c = line[p]
    if c in "\n;(&|" or c == ")" and pattern:
        return True
    j = p
    while j >= 0 and line[j] not in " \t\n;(&|)":
        j -= 1
    return line[j + 1:p + 1] in ("then", "do", "else", "elif", "if", "while", "until", "{", "!", "in")


def skip(line, i):
    # line[i] is ` or $: the index after the whole `...`, $(...), ${...} (after the $ otherwise)
    n = len(line)
    if line[i] == "`":
        k = i + 1
        while k < n and line[k] != "`":
            k += 2 if line[k] == "\\" else 1
        if k >= n:
            raise More("unterminated `")
        return k + 1
    a = line[i + 1:i + 2]
    if a == "'":                    # $'...'
        k = i + 2
        while k < n and line[k] != "'":
            k += 2 if line[k] == "\\" else 1
        if k >= n:
            raise More("unterminated quote")
        return k + 1
    if a != "(" and a != "{":
        return i + 1
    b = ")" if a == "(" else "}"
    d = 0
    q = ""
    cs = []                         # $(... case ... esac ...): the depths with a case open, whose "x)" ends a pattern
    k = i + 1
    while k < n:
        c = line[k]
        if c == "\\" and q != "'":
            k += 1
        elif q != "":
            if c == q:
                q = ""
        elif c == "'" or c == '"':
            q = c
        elif c == a:
            d += 1
        elif c == b:
            if cs and cs[-1] == d:
                pass
            else:
                d -= 1
                if d == 0:
                    return k + 1
        elif a == "(" and (c == "c" or c == "e") and line[k - 1] in " \t\n;(|&)" and line[k + 4:k + 5] in ("", " ", "\t", "\n", ";", ")"):
            w = line[k:k + 4]
            if (w == "case" or w == "esac" and cs) and first(line, k, cs and cs[-1] == d):
                if w == "case":
                    cs.append(d)
                else:
                    cs.pop()
        k += 1
    raise More("unterminated $" + a)


def expand(line, i, env):
    # line[i] is $ or `; returns (text, next_index)
    n = len(line)
    j = i + 1
    c = line[j:j + 1]
    if line[i] == "`" or c == "(" or c == "{":
        k = skip(line, i)
        if c == "{" and line[i] == "$":
            name = line[j + 1:k - 1]
            if name in ("?", "#", "@", "*"):
                return expand("$" + name, 0, env)[0], k
            for x in name:
                if not isname(x):
                    break
            else:
                if name:
                    return lookup(name, env), k
        f = env.get("$()")
        if f is None:
            raise ParseError("unsupported syntax: " + line[i:j + 1])
        return f(line[i:k], env), k
    if c == "?" or c == "#":
        return env.get(c, "0"), j + 1
    if c == "-" or c == "!":
        return env.get(c, ""), j + 1
    if c == "@" or c == "*":
        return glue(env, c).join(env.get("@", ())), j + 1
    if c == "$":
        return "84", j + 1                      # (there is only one process)
    if "0" <= c <= "9":
        return env.get(c, ""), j + 1            # $0..$9: one digit (${10} for more)
    k = j
    while k < n and isname(line[k]):
        k += 1
    if k == j:
        return "$", j
    return lookup(line[j:k], env), k


def glue(env, c):
    # what stands between the words of $* or $@ (c): the first character of IFS for "$*"; \x19 always splits
    f = env.get("IFS")
    if f is None:
        return " "
    return "\x19" if env.get('"') == 5 else f[:1] if c == "*" else " "


def lookup(name, env):
    v = env.get(name)
    if v is None:
        v = ""
        if name == "IFS":
            v = " \t\n"
        elif name in ("RANDOM", "SECONDS") and "$()" in env:
            v = env["$()"]("${" + name + "}")
        elif "-u" in env:
            raise ParseError(name + ": unbound variable")
    elif v[:1] == "\x1c":           # an array (A84SD): its first value
        v = env["$()"]("${" + name + "[0]}") if "$()" in env else ""
    return v


def split_commands(line):
    # [(text, connector)] cut at unquoted ";", newline, "&&" and "||"; connector is None for the
    # first piece, else what precedes it. Raises Compound when a piece needs the full language.
    if len(line) > MAX_LINE:
        raise ParseError("command line too long")
    out = []
    seg = lst = 0           # where this command starts, and the list it is in (what a `&` puts in the background)
    nout = 0
    lconn = conn = None
    q = ""
    start = True            # at the start of a word (a "#" there begins a comment)
    first = True            # ... of a command
    pipe = False            # the last thing was a "|"
    i = 0
    n = len(line)
    while i < n:
        c = line[i]
        if q != "":
            if c == q:
                q = ""
            elif q == '"':
                if c == "\\":
                    i += 1
                elif c == "`" or (c == "$" and line[i + 1:i + 2] != "'"):
                    i = skip(line, i)
                    continue
            i += 1
            continue
        if first and c not in " \t\n;|&#":
            first = pipe = False
            k = i
            while k < n and line[k] not in " \t\n;|&()<>'\"$\\`":
                k += 1
            if c == "(" or (k > i and (" " + line[i:k] + " " in KEYWORDS or (line[k:].lstrip()[:2] == "()" and line[k - 1] != "="))):
                raise Compound()
        if c == "\\":
            if i + 1 >= n:
                raise More("unexpected end after \\")
            i += 2
            start = False
            continue
        if c == "`" or c == "$":
            i = skip(line, i)
            start = False
            continue
        if c == "(" and i and line[i - 1] == "=":       # NAME=(...)
            i += skip("$" + line[i:], 0) - 1
            continue
        if c == "'" or c == '"':
            q = c
            start = False
        elif c == "<" and line[i:i + 2] == "<<" and line[i + 2:i + 3] != "<":
            raise Compound()
        elif c == "<" and line[i:i + 3] == "<<<":
            i += 2
        elif c == ";" or c == "\n" or (c == "#" and start) or (c == "&" and line[i + 1:i + 2] != ">" and line[i - 1:i] not in (">", "<", "|")) \
                or (c == "|" and line[i + 1:i + 2] == "|"):
            op = c
            end = i
            if c == "#":                        # a comment ends like its line does
                c = op = "\n"
                i = line.find("\n", i)
                if i < 0:
                    i = n
            if pipe and c == "\n":
                first = start = True            # `a |` at the end of a line: the pipeline goes on
                i += 1
                continue
            if c == "|" or c == "&" and line[i + 1:i + 2] == "&":
                op = c + c
                i += 1
            part = line[seg:end]
            seg = i + 1
            start = first = True
            if part.strip() == "":
                if c != "\n":
                    raise ParseError("syntax error near " + op)
            else:
                if len(out) >= MAX_COMMANDS:
                    raise ParseError("too many commands")
                out.append((part, conn))
                conn = ";" if c == "\n" else op
                if op == "&":
                    del out[nout:]              # a && b &: both of them
                    out.append(("\x06" + line[lst:end], lconn))
                    conn = ";"
                if conn == ";":
                    lst = seg
                    nout = len(out)
                    lconn = conn
        else:
            if c == "|":
                first = pipe = True
            start = c == " " or c == "\t" or c == "|"
        i += 1
    if q != "":
        raise More("unterminated quote")
    part = line[seg:]
    if pipe:
        raise More("syntax error near |")
    if part.strip() == "":
        if conn is not None and conn != ";":
            raise More("syntax error near " + conn)
        if not out:
            out.append((part, None))
    else:
        if len(out) >= MAX_COMMANDS:
            raise ParseError("too many commands")
        out.append((part, conn))
    return out
