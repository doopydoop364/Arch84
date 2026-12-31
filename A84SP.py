# A84SP: printf, and commands that wait or run other commands (Arch84 module, lazily loaded).
# Registers into COMMANDS.
from A84FS import ms_since, now_ms
from A84CD import COMMANDS

ESC = {"n": "\n", "t": "\t", "\\": "\\", "a": "", "r": "\r", "b": "", "e": "\x1b", '"': '"', "'": "'"}


HEX = "0123456789abcdefABCDEF"


def unescape(s):
    out = []
    i = 0
    while i < len(s):
        c = s[i]
        i += 1
        if c == "\\" and i < len(s):
            c = s[i]
            i += 1
            if c in ESC:
                c = ESC[c]
            elif "0" <= c <= "7":
                k = i
                while k < len(s) and k < i + 2 + (c == "0") and "0" <= s[k] <= "7":
                    k += 1
                c = chr(int(s[i - 1:k], 8) & 127)
                i = k
            elif c == "x" and s[i:i + 1] and s[i] in HEX:
                k = i + (2 if s[i + 1:i + 2] and s[i + 1] in HEX else 1)
                c = chr(int(s[i:k], 16) & 127)
                i = k
            else:
                c = "\\" + c
        out.append(c)
    return "".join(out)


def integer(s):
    # [the number s starts with, whether that is all of s], as C reads it: 0x1f is hex, 017 octal
    s = s.lstrip()
    t = s[1:] if s[:1] in ("-", "+") else s
    b = 8 if t[:1] == "0" else 10
    if t[:2] in ("0x", "0X"):
        b = 16
        t = t[2:]
    k = 0
    while k < len(t) and t[k] in HEX and int(t[k], 16) < b:
        k += 1
    n = int(t[:k] or "0", b)
    return [-n if s[:1] == "-" else n, 0 < k == len(t)]


def cmd_printf(sh, args):
    if args[:1] == ["--"]:
        args = args[1:]
    if not args:
        sh.err("usage: printf FORMAT [ARG...]")
        return 2
    fmt = args[0]
    args = args[1:]
    st = 0
    while True:
        out = []
        i = 0
        used = False
        while i < len(fmt):
            j = fmt.find("%", i)
            if j < 0:
                j = len(fmt)
            out.append(unescape(fmt[i:j]))
            i = j + 1
            if j == len(fmt):
                break
            while i < len(fmt) and fmt[i] in "-+ 0123456789.":
                i += 1
            c = fmt[i:i + 1]
            spec = fmt[j:i]
            i += 1
            if c == "%":
                out.append("%")
                continue
            if c == "" or c not in "sdiuxXocbfeg":
                sh.err("printf: %" + c + ": invalid format")
                return 1
            a = args.pop(0) if args else None
            used = True
            if c in "scb":
                a = a or ""
                a = a[:1] if c == "c" else unescape(a) if c == "b" else a
                c = "s"
            else:
                w = a = a or "0"
                ok = True
                if a[0] in "'\"":
                    a = ord(a[1:2] or "\0")
                elif c in "feg":
                    try:
                        a = float(a)
                    except ValueError:
                        a = 0
                        ok = False
                else:
                    a, ok = integer(a)
                if not ok:              # (the numbers before the wrong letter still count, as in bash)
                    sh.err("printf: " + w + ": invalid number")
                    st = 1
                if c in "iu":
                    c = "d"
            out.append((spec + c) % (a,))
        sh.out("".join(out))
        if not args or not used:
            return st


def pause(sh, seconds):
    try:
        from time import sleep
    except ImportError:
        sleep = None
    t0 = now_ms()
    while True:
        sh.poll(True)
        d = ms_since(t0)
        if d is None or d >= seconds * 1000:
            return
        if sleep is not None:
            sleep(min(0.05, max(0, seconds - d / 1000)))


def seconds(s):
    n = 1
    if s[-1:] in ("s", "m", "h"):
        n = {"s": 1, "m": 60, "h": 3600}[s[-1]]
        s = s[:-1]
    v = float(s) * n
    if v < 0:
        raise ValueError
    return v


def cmd_sleep(sh, args):
    try:
        t = sum([seconds(a) for a in args])
    except ValueError:
        args = []
    if not args:
        sh.err("usage: sleep SECONDS")
        return 1
    sh.flush_out()
    f = getattr(sh.term, "busy", None)
    if f is not None and t >= 0.5:
        f()                     # what was printed before it shows now, not after it
    pause(sh, t)


def cmd_yes(sh, args):
    # on Linux it stops when nobody reads any more; here pipes are collected first, so it has a limit
    s = (" ".join(args) or "y") + "\n"
    n = 0
    while sh._sink is None or n < 200:
        sh.out(s)
        n += 1
        sh.poll(True)


def cmd_time(sh, args):
    t0 = now_ms()
    st = sh.call(args) if args else 0
    d = ms_since(t0) or 0
    sh.err("real " + str(d // 1000) + "." + ("00" + str(d % 1000))[-3:] + "s")
    return st


TIMED = []                  # one entry for each `timeout` that runs


def cmd_timeout(sh, args):
    # the time is looked at where CLEAR is: in loops, between commands, while waiting
    try:
        limit = seconds(args[0]) * 1000
    except (ValueError, IndexError):
        sh.err("timeout: invalid time interval '" + args[0] + "'" if args else "usage: timeout SECONDS COMMAND")
        return 125
    if len(args) < 2:
        sh.err("usage: timeout SECONDS COMMAND")
        return 125
    t0 = now_ms()
    before = sh.poll
    nested = TIMED[:]
    TIMED.append(1)
    was = sh._loop, sh._depth, sh._sink, sh.stdin
    late = []

    def poll(now=False):
        before(now)
        if limit and (ms_since(t0) or 0) >= limit:
            late.append(1)
            raise KeyboardInterrupt()
    sh.poll = poll
    try:
        return sh.call(args[1:])
    except KeyboardInterrupt:
        if not late:
            raise                   # CLEAR
        sh._loop, sh._depth, sh._sink, sh.stdin = was
        return 124
    finally:
        TIMED.pop()
        if nested:
            sh.poll = before
        else:
            del sh.poll             # the class has it


def arguments(lines, whole):
    # the arguments in the input of xargs: '...', "..." and \ keep blanks. whole (-I): one for each line
    out = []
    cur = None
    q = ""
    for ln in lines:
        for c in ln + "\n":
            if q == "\\":
                cur += c
                q = ""
            elif q:
                if c == "\n":
                    raise ValueError("unmatched " + q)
                if c == q:
                    q = ""
                else:
                    cur += c
            elif c in "'\"\\":
                q = c
                cur = cur or ""
            elif c == "\n" or c in " \t" and not whole:
                if cur is not None:
                    out.append(cur)
                cur = None
            elif cur is not None or c not in " \t":
                cur = (cur or "") + c
    return out


def cmd_xargs(sh, args):
    size = 0
    mark = None
    empty = True
    while args and args[0][:1] == "-":
        a = args[0]
        if a[:2] in ("-n", "-I") and (len(a) > 2 or len(args) > 1):
            v = a[2:]
            if v == "":
                v = args[1]
                args = args[1:]
            if a[1] == "I":
                mark = v
            elif v.isdigit() and int(v):
                size = int(v)
            else:
                sh.err("xargs: bad number: " + v)
                return 1
        elif a == "-r":
            empty = False
        else:
            sh.err("usage: xargs [-r] [-n COUNT] [-I MARK] [COMMAND [ARG...]]")
            return 1
        args = args[1:]
    args = args or ["echo"]
    try:
        items = arguments(sh.lines("-"), mark is not None)
    except ValueError as e:
        sh.err("xargs: " + str(e))
        return 1
    if not items and not empty:
        return 0
    st = 0
    keep = sh.stdin
    sh.stdin = [""]
    try:
        if mark is not None:
            for x in items:
                sh.poll(True)
                if sh.call([a.replace(mark, x) for a in args]):
                    st = 123
            return st
        size = size or max(1, len(items))
        for i in range(0, max(1, len(items)), size):
            sh.poll(True)
            if sh.call(args + items[i:i + size]):
                st = 123
        return st
    finally:
        sh.stdin = keep


def cmd_watch(sh, args):
    wait = 2
    if args and args[0][:2] == "-n":
        try:
            wait = seconds(args[0][2:] or args[1])
            args = args[1 if args[0][2:] else 2:]
        except (ValueError, IndexError):
            args = []
    if not args:
        sh.err("usage: watch [-n SECONDS] COMMAND")
        return 1
    while True:
        sh.term.clear()
        sh.out("Every " + str(wait) + "s: " + " ".join(args) + "   (hold CLEAR)\n")
        sh.call(args)
        sh.term.busy()
        pause(sh, wait)


COMMANDS.update({"printf": cmd_printf, "sleep": cmd_sleep, "yes": cmd_yes, "time": cmd_time, "timeout": cmd_timeout, "xargs": cmd_xargs,
                 "watch": cmd_watch})
