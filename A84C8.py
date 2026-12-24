# A84C8: cut tr nl seq (Arch84 module, lazily loaded). Registers itself into COMMANDS.
from A84FS import VFSError
from A84CD import COMMANDS, pad


def ranges(spec):
    # "1,3-5,7-" -> [(lo, hi)]  (hi None = to the end); None if malformed
    out = []
    for part in spec.split(","):
        k = part.find("-")
        a = part if k < 0 else part[:k]
        b = "" if k < 0 else part[k + 1:]
        sep = k >= 0
        try:
            lo = int(a) if a != "" else 1
            hi = int(b) if sep and b != "" else (None if sep else lo)
        except ValueError:
            return None
        if lo < 1 or (hi is not None and hi < lo):
            return None
        out.append((lo, hi))
    return out


def picked(rs, i):
    for lo, hi in rs:
        if i >= lo and (hi is None or i <= hi):
            return True
    return False


def cmd_cut(sh, args):
    delim = "\t"
    glue = None
    mode = spec = ""
    only = inv = False
    files = []
    args = list(args)
    while args:
        a = args.pop(0)
        if a == "-s" or a == "--only-delimited":
            only = True
        elif a == "--complement":
            inv = True
        elif a[:19] == "--output-delimiter=":
            glue = a[19:]
        elif a[:2] in ("-d", "-f", "-c", "-b"):
            if len(a) == 2 and not args:
                sh.err("cut: option requires an argument -- '" + a[1] + "'")
                return 2
            v = a[2:] or args.pop(0)
            if a[1] == "d":
                delim = v
            else:
                mode = "f" if a[1] == "f" else "c"
                spec = v
        elif a[:1] == "-" and len(a) > 1:
            sh.err("cut: invalid option -- '" + a[1:] + "'")
            return 2
        else:
            files.append(a)
    rs = ranges(spec) if mode else None
    if rs is None:
        sh.err("cut: you must specify a list of fields (-f) or characters (-c)")
        return 2
    if len(delim) != 1:
        sh.err("cut: the delimiter must be a single character")
        return 2
    if glue is None:
        glue = delim
    if not files:
        files = ["-"]
    st = 0
    for f in files:
        try:
            for line in sh.lines(f):
                if mode == "c":
                    sh.out("".join([line[k] for k in range(len(line)) if picked(rs, k + 1) != inv]) + "\n")
                elif delim in line:
                    parts = line.split(delim)
                    sh.out(glue.join([parts[k] for k in range(len(parts)) if picked(rs, k + 1) != inv]) + "\n")
                elif not only:
                    sh.out(line + "\n")
        except VFSError as e:
            sh.err("cut: " + f + ": " + str(e))
            st = 1
    return st


def expand(s):
    # tr set: ranges a-z and the escapes \n \t \\
    out = ""
    i = 0
    while i < len(s):
        c = s[i]
        if c == "\\" and i + 1 < len(s):
            c = {"n": "\n", "t": "\t"}.get(s[i + 1], s[i + 1])
            i += 1
        if i + 2 < len(s) and s[i + 1] == "-":
            hi = s[i + 2]
            for k in range(ord(c), ord(hi) + 1):
                out += chr(k)
            i += 3
            continue
        out += c
        i += 1
    return out


def cmd_tr(sh, args):
    delete = False
    sets = []
    for a in args:
        if a == "-d" and not sets:
            delete = True
        else:
            sets.append(a)
    if len(sets) != (1 if delete else 2):
        sh.err("usage: tr SET1 SET2 | tr -d SET   (reads standard input)")
        return 2
    a = expand(sets[0])
    b = ""
    if not delete:
        b = expand(sets[1])
        if b == "":
            sh.err("tr: SET2 is empty")
            return 2
    for line in sh.lines("-"):
        out = ""
        for c in line + "\n":
            k = a.find(c)
            if k < 0:
                out += c
            elif not delete:
                out += b[k] if k < len(b) else b[-1]
        sh.out(out)
    return 0


def number(sh, cmd, files, how, end=""):
    # how: "a" all lines get a number, "t" all but empty ones, "n" none; s in it: only one of several empty lines
    n = 0
    st = 0
    last = "x"
    for f in files or ["-"]:
        try:
            for line in sh.lines(f):
                if "s" in how and line == last == "":
                    continue
                last = line
                if "a" in how or "t" in how and line:
                    n += 1
                    line = pad(n, 6) + "\t" + line
                elif cmd == "nl":
                    line = "       "
                sh.out(line + end + "\n")
        except VFSError as e:
            sh.err(cmd + ": " + f + ": " + str(e))
            st = 1
    return st


def cmd_nl(sh, args):
    how = "t"
    args = list(args)
    while args and args[0][:2] == "-b":
        a = args.pop(0)[2:] or (args.pop(0) if args else "")
        if a not in ("a", "t", "n"):
            sh.err("nl: invalid body numbering style: '" + a + "'")
            return 1
        how = a
    return number(sh, "nl", args, how)


def cat(sh, args):
    # cat with options (A84CD.cmd_cat has the rest)
    how = "n"
    end = ""
    files = []
    for a in args:
        if len(a) > 1 and a[0] == "-":
            for c in a[1:]:
                if c == "n":
                    how = how if "t" in how else how.replace("n", "a")
                elif c == "b":
                    how = "t" + how[1:]
                elif c == "s":
                    how += "s"
                elif c == "E" or c == "A":
                    end = "$"
                elif c != "u":
                    sh.err("cat: invalid option -- '" + c + "'")
                    return 1
        else:
            files.append(a)
    return number(sh, "cat", files, how, end)


def cmd_seq(sh, args):
    # decimals as whole numbers of the smallest place: 0.1 three times is 0.3
    glue = "\n"
    wide = False
    nums = []
    args = list(args)
    while args:
        a = args.pop(0)
        if a == "-w":
            wide = True
        elif a[:2] == "-s" and (a[2:] or args):
            glue = expand(a[2:] or args.pop(0))
        else:
            nums.append(a)
    if not 0 < len(nums) < 4:
        sh.err("usage: seq [-w] [-s STRING] [FIRST [INCREMENT]] LAST")
        return 1
    if len(nums) == 1:
        nums.insert(0, "1")
    if len(nums) == 2:
        nums.insert(1, "1")
    dot = [len(a) - a.find(".") - 1 if "." in a else 0 for a in nums]
    p = max(dot)
    show = max(dot[0], dot[1])
    try:
        first, step, last = [int(nums[k].replace(".", "") + "0" * (p - dot[k])) for k in range(3)]
    except ValueError:
        sh.err("seq: invalid number")
        return 1
    if step == 0:
        sh.err("seq: zero increment")
        return 1
    if abs(last - first) // abs(step) > 2000:
        sh.err("seq: too many numbers (limit 2000)")
        return 1

    def text(k):
        s = str(abs(k))
        if p:
            s = "0" * (p + 1 - len(s)) + s
            s = s[:-p] + ("." + s[-p:][:show] if show else "")
        return "-" + s if k < 0 else s
    n = (last - first) // step
    if n < 0:
        return 0
    size = max([len((nums[i].split(".")[0] or "0")) for i in (0, 2)]) + (show + 1 if show else 0) if wide else 0
    for i in range(n + 1):
        s = text(first + i * step)
        if len(s) < size:
            s = "-" + "0" * (size - len(s)) + s[1:] if s[0] == "-" else "0" * (size - len(s)) + s
        sh.out(s + (glue if i < n else "\n"))
    return 0


COMMANDS.update({"cut": cmd_cut, "tr": cmd_tr, "nl": cmd_nl, "seq": cmd_seq})
