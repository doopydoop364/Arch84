# A84PW: shell parser, part 2 (Arch84 module): one pipeline -> words and redirections
from A84PE import MAX_LINE, MAX_STAGES, MAX_WORDS, More, ParseError, expand, isname, magic, mark, skip, unmark

ARR = "\x1c"            # (the words of NAME=(...) are read behind this one)
DECLARE = ("declare", "typeset", "local", "readonly", "export")      # their NAME=value is no list of words either


def bracket(line, i):
    # line[i] is [ : the index of its ], or 0
    d = 0
    while i < len(line) and line[i] != "\n":
        d += 1 if line[i] == "[" else -1 if line[i] == "]" else 0
        if d == 0:
            return i
        i += 1
    return 0


def parse(line, env, home):
    # one pipeline -> [(words, out, infile, err, assigns), ...], one entry per stage.
    # out / err: None, (">" | ">>", target), or (">&", "1" | "2"): where that went before this command.
    # The same tuple in both: both go there. infile: a path, or "\x1e" + the text of a <<<;
    # assigns: the NAME=value before the words.
    # env: the variables, plus "@" (the arguments) and functions for the hard cases: "$()" and "*"
    # (A84SX), "|" (aliases after a pipe)
    stages = []
    words = []
    out = err = infile = None
    asg = []
    st = env.get("?")
    pend = None         # the redirection waiting for its target: (which, operator)
    cur = []            # the pieces of the word being read
    started = False
    lit = True          # nothing in it was quoted or expanded so far
    isasg = False       # it is NAME=value
    wild = False        # it may hold unquoted * ? [ {
    n = len(line)
    if n > MAX_LINE:
        raise ParseError("command line too long")

    def finish():
        nonlocal cur, started, lit, isasg, wild, pend, out, err, infile
        if not started:
            wild = False                # (an empty $X leaves nothing behind, not even for the 2 of 2>)
            lit = True
            return
        w = "".join(cur)
        if pend is not None:
            which, op = pend
            w = unmark(w)
            if which == "0":
                if infile is not None:
                    raise ParseError("only one input redirection allowed")
                infile = "\x1e" + w if op == "<<<" else w
            elif which == "2":
                err = (op, w)
            else:
                if out is not None:
                    raise ParseError("only one redirection allowed")
                out = (op, w)
                if which == "&":
                    err = out
            pend = None
        elif isasg:
            (words if words else asg).append(unmark(w))
        elif wild and magic(w) and "*" in env:
            words.extend(env["*"](w))
        else:
            words.append(unmark(w))
        if asg and len(words) == 1 and "?" in env:
            env["?"] = st               # X=$(...) COMMAND: the words count as read before it
        if len(words) > MAX_WORDS:
            raise ParseError("too many arguments")
        cur = []
        started = isasg = wild = False
        lit = True

    i = 0
    while i < n:
        c = line[i]
        if c == " " or c == "\t" or c == "\n":
            finish()
            i += 1
        elif c == "|":
            finish()
            if pend is not None or not (words or asg or out or infile):
                raise ParseError("syntax error near |")
            stages.append((words, out, infile, err, asg))
            if len(stages) >= MAX_STAGES:
                raise ParseError("too many pipeline stages")
            words = []
            asg = []
            out = err = infile = None
            i += 1
            if line[i:i + 1] == "&":        # |& : errors too
                i += 1
                stages[-1] = stages[-1][:3] + (stages[-1][1] or (">&", "1"), stages[-1][4])
            if "?" in env:
                env["?"] = st
            if "|" in env:
                line = env["|"](line[i:])
                i = 0
                n = len(line)
        elif c == "'":
            k = line.find("'", i + 1)
            if k < 0:
                raise More("unterminated quote")
            cur.append(mark(line[i + 1:k]))
            started = True
            lit = False
            i = k + 1
        elif c == '"':
            i += 1
            quoted = i
            while True:
                if i >= n:
                    raise More("unterminated quote")
                d = line[i]
                if d == '"':
                    i += 1
                    break
                if d == "\\" and i + 1 < n and line[i + 1] in '"\\$`\n':
                    if line[i + 1] != "\n":
                        cur.append(line[i + 1])
                    i += 2
                elif d == "$" and line[i + 1:i + 2] == "@" or line[i:i + 4] == "${@}":
                    # "$@": every argument stays one word
                    args = env.get("@", ())
                    if isasg:
                        args = [" ".join(args)]     # X="$@" is one word
                    for k in range(len(args)):
                        if k:
                            started = True
                            finish()
                        cur.append(mark(args[k]))
                    i += 2 if d == "$" and line[i + 1] == "@" else 4
                    if not args and line[i:i + 1] == '"' and i - quoted <= 4 and not cur:
                        quoted = -1             # "$@" without arguments is no word at all
                elif d == "$" and line[i + 1:i + 2] == "'":
                    cur.append(d)
                    i += 1
                elif d == "$" and line[i + 1:i + 2] == "{" and "@" in line[i:skip(line, i)] and "[]" in env:
                    k = skip(line, i)               # "${NAME[@]}": the same
                    args = env["[]"](line[i + 2:k - 1])
                    if args is None:
                        env['"'] = 4
                        args = [expand(line, i, env)[0]]
                    if isasg:
                        args = [" ".join(args)]
                    for w in range(len(args)):
                        if w:
                            started = True
                            finish()
                        cur.append(mark(args[w]))
                    if not args and line[k:k + 1] == '"' and i == quoted and not cur:
                        quoted = -1
                    i = k
                elif d == "$" or d == "`":
                    env['"'] = 4
                    t, i = expand(line, i, env)
                    cur.append(mark(t))
                else:
                    k = i + 1
                    while k < n and line[k] not in '"\\$`':
                        k += 1
                    cur.append(mark(line[i:k]))
                    i = k
            lit = False
            if quoted >= 0:
                started = True
        elif c == "\\":
            if line[i + 1:i + 2] != "\n":
                cur.append(mark(line[i + 1:i + 2] or c))
                started = True
                lit = False
            i += 2
        elif c == "$" and line[i + 1:i + 2] == "'":
            k = skip(line, i)
            from A84SP import unescape
            cur.append(mark(unescape(line[i + 2:k - 1].replace("\\'", "'").replace('\\"', '"'))))
            started = True
            lit = False
            i = k
        elif c == "$" or c == "`":
            env['"'] = 0 if isasg or pend is not None else 5
            t, i = expand(line, i, env)
            t = t.replace("{", "\x14")      # (as mark(): no {a,b} out of a variable)
            lit = False
            if isasg or pend is not None:
                cur.append(mark(t))
                started = True
                continue
            wild = True
            if "\x18" in t or env.get("IFS", " \t\n") != " \t\n":
                from A84SX import fields
                parts, tail = fields(t, env.get("IFS", " \t\n"), "" if started else None)
                lead = False
            else:
                parts = t.split()           # unquoted: spaces separate words
                lead = t[:1] in (" ", "\t", "\n")
                tail = t[-1:] in (" ", "\t", "\n")
            if parts and lead:
                finish()
                wild = True
            for k in range(len(parts)):
                if k:
                    finish()
                    wild = True
                cur.append(parts[k])
                started = True
                lit = False
            if tail:
                finish()
        elif c == ">" or c == "<" or (c == "&" and line[i + 1:i + 2] == ">"):
            which = "0" if c == "<" else "1"
            if c == "&":
                finish()
                which = c
                i += 1
            elif c == ">" and lit and cur in (["1"], ["2"]):
                which = cur[0]
                cur = []
                started = False
            finish()
            if pend is not None:
                raise ParseError("syntax error near " + c)
            op = line[i]
            i += 1
            while line[i:i + 1] == op[0]:
                op += op[0]
                i += 1
            if op not in (">", ">>", "<", "<<<"):
                raise ParseError("syntax error near " + op)
            if op == ">" and line[i:i + 1] == "&" and line[i + 1:i + 2] in ("1", "2"):
                if which == "1":
                    if line[i + 1] == "2":
                        out = err or (">&", "2")
                elif line[i + 1] == "1":        # (the order counts: 2>&1 > c leaves the errors where they went)
                    err = out or (">&", "1")
                i += 2
            else:
                if op == ">" and line[i:i + 1] == "|":
                    i += 1
                pend = (which, op)
        elif c == "~" and (not started or (isasg and cur[-1][-1:] == "=")) and (i + 1 == n or line[i + 1] in " \t\n/>;"):
            cur.append(home)
            started = True
            lit = False
            i += 1
        elif c == "#" and not started:
            i = line.find("\n", i)
            if i < 0:
                i = n
        elif c == ";" or c == "&":
            raise ParseError("unsupported syntax: " + c)
        elif c == "[" and not started and words[:1] == [ARR] and line[bracket(line, i) + 1:][:1] == "=":     # [KEY]=value
            b = bracket(line, i)
            cur.append("[" + " ".join(parse("_ " + line[i + 1:b], env, home)[0][0][1:]) + "]=")
            started = isasg = True
            lit = False
            i = b + 2
        else:
            k = i
            if not started and (not words or words[0] in DECLARE) and pend is None and not ("0" <= c <= "9"):
                while k < n and isname(line[k]):
                    k += 1
                b = bracket(line, k) if k > i and line[k:k + 1] == "[" else 0
                if b and (line[b + 1:b + 2] == "=" or line[b + 1:b + 3] == "+="):     # NAME[KEY]=value
                    w = line[k + 1:b]
                    if "$" in w or "'" in w or '"' in w or "`" in w:
                        w = " ".join(parse("_ " + w, env, home)[0][0][1:])
                    cur.append(line[i:k] + "[" + w + "]")
                    i = k = b + 1
                    isasg = True
                if line[k:k + 2] == "+=":
                    k += 1
                isasg = (k > i or isasg) and line[k:k + 1] == "="
                if isasg:
                    k += 1
                    if line[k:k + 1] == "(" and not cur:                # NAME=(...)
                        b = skip("$" + line[k:], 0) - 1 + k
                        from A84SD import literal
                        cur.append(line[i:k] + literal(parse(ARR + " " + line[k + 1:b - 1], env, home)[0][0][1:]))
                        started = True
                        i = b
                        finish()
                        continue
            if not isasg or started:
                k = i + 1
                while k < n and line[k] not in " \t\n'\"\\$`><~#|;&":
                    k += 1
                if k < n and line[k] in "~#":
                    k += 1
            t = line[i:k]
            if not isasg:
                wild = wild or magic(t) or "[" in t or "{" in t
            cur.append(t)
            started = True
            i = k
    finish()
    if pend is not None:
        raise ParseError("missing file after " + pend[1])
    if stages and not words and not asg and out is None and infile is None:
        raise More("syntax error near |")
    stages.append((words, out, infile, err, asg))
    return stages
