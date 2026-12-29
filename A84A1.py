# A84A1: python - run Python from normal files (Arch84 module, lazily loaded): programs that come in
# packages, `python -c CODE`, and a >>> prompt. A program sees print and input going through the shell
# (so pipes work), `argv`, `sh` (the shell itself), and lines(), text(), options(): see docs/APPS.md.
from A84FS import VFSError, dpieces
from A84CD import COMMANDS


def names(sh, argv):
    def show(*a, sep=" ", end="\n"):
        sh.out(sep.join([str(x) for x in a]) + end)

    def ask(prompt=""):
        line = sh.ask(str(prompt))
        if line is None:
            raise EOFError()
        return line

    def leave(code=0):
        raise SystemExit(code)

    prog = argv[0].split("/")[-1]
    bad = [0]                   # a file could not be read: the exit status is then 1, as with the real commands

    def trouble(name, e):
        sh.err(prog + ": " + name + ": " + str(e))
        bad[0] = 1

    def lines(name="-"):
        try:
            for ln in sh.lines(name):
                yield ln
        except VFSError as e:
            trouble(name, e)

    def text(name="-"):
        try:
            if name != "-":
                return "".join(dpieces(sh.vfs._file(sh.resolve(name)).data))
            if sh.stdin is None:
                return "".join([ln + "\n" for ln in sh.lines("-")])
            d = sh.stdin[0]
            sh.stdin[0] = ""
            return "".join(dpieces(d))
        except VFSError as e:
            trouble(name, e)

    def options(spec, usage=""):
        # options("nw:") -> ({"n": True, "w": "12"}, the other arguments); "w:" takes a value. `--` ends them
        got = {}
        rest = []
        a = argv[1:]
        while a:
            w = a.pop(0)
            if w == "--":
                rest += a
                break
            if len(w) < 2 or w[0] != "-":
                rest.append(w)
                continue
            i = 1
            while i < len(w):
                c = w[i]
                k = spec.find(c)
                i += 1
                if k < 0 or c == ":" or w[:2] == "--":
                    sh.err(prog + ": " + ("unrecognized option '" + w if w[:2] == "--" else "invalid option -- '" + c) + "'")
                    if usage:
                        sh.err("usage: " + usage)
                    raise SystemExit(1)
                if spec[k + 1:k + 2] != ":":
                    got[c] = True
                    continue
                if i >= len(w) and not a:
                    sh.err(prog + ": option requires an argument -- '" + c + "'")
                    raise SystemExit(1)
                got[c] = w[i:] or a.pop(0)
                break
        return got, rest
    return {"lines": lines, "text": text, "options": options, "_bad": bad, "exit": leave, "quit": leave, "__name__": "__main__", "print": show, "input": ask, "argv": argv, "sh": sh}


def problem(sh, e):
    if isinstance(e, MemoryError):
        sh.err("python: out of memory")
        sh.tight = 1
    else:
        t = str(e)
        sh.err(type(e).__name__ + (": " + t if t else ""))
    return 1


def attempt(sh, code, ns, show=False):
    # -> exit status, or None to go on (show: print the value of an expression, like the prompt does)
    try:
        if show:
            try:
                v = eval(code, ns)
            except SyntaxError:
                exec(code, ns)
                v = None
            if v is not None:
                ns["_"] = v
                sh.out(repr(v) + "\n")
        else:
            exec(code, ns)
    except SystemExit as e:
        v = e.args[0] if e.args else 0
        return (v or ns["_bad"][0]) if isinstance(v, int) else ns["_bad"][0] if v is None else 1
    except Exception as e:
        return problem(sh, e) if not show else problem(sh, e) and None
    return None


def prompt(sh, ns):
    sh.out("Python on Arch84. exit() or CLEAR on an empty line leaves.\n")
    while True:
        line = sh.ask(">>> ")
        if line is None:
            return 0
        if line.rstrip()[-1:] == ":" or line[:1] == "@":
            part = "x"
            while part is not None and part.strip():
                part = sh.ask("... ")
                line += "\n" + (part or "")
        if line.strip():
            if line.strip() == "exit":
                return 0
            st = attempt(sh, line, ns, True)
            sh.flush_out()
            if st is not None:
                return st


def parts(it):
    # The program in pieces of about 1000 characters, compiled and run one after the other: compiling needs some
    # five times the size of the text, and all of it at once would not fit. A piece ends at an empty line that is
    # followed by a new statement at the left edge (not inside a \"\"\" text).
    a = []
    n = 0
    inside = False
    blank = False
    for ln in it:
        if blank and n > 900 and not inside and (ln[:1].isalpha() or ln[:1] in "_#@") and ln[:4] not in ("else", "elif", "exce", "fina"):
            yield "\n".join(a)
            a = []
            n = 0
        blank = ln == ""
        if not blank or inside:
            if (ln.count('"""') + ln.count("'''")) % 2:
                inside = not inside
        a.append(ln)
        n += len(ln) + 1
    a.append("")
    yield "\n".join(a)


PACKS = ""          # tools/bundle.py: "SLOT PACKAGE PACKAGE..." lines, which program (A84K<slot>) has which packages
MARK = "# in the Archive: "


def archived(sh, f):
    # (package, path, characters) when the file only says that its text is in the Archive (A84PI.stub), or None
    d = sh.vfs._file(sh.resolve(f)).data
    if not isinstance(d, str) or len(d) > 200 or MARK not in d:
        return None
    d = d[d.find(MARK) + len(MARK):].split()
    return (d[0], d[1], int(d[2])) if len(d) == 3 else None


def pieces(name):
    # the package's text out of its program, in short pieces; each one is let go when it was read
    import sys
    import gc
    for ln in PACKS.split("\n"):
        if name in ln.split(" ")[1:]:
            prog = "A84K" + ln[0]
            break
    else:
        raise VFSError("package " + name + " is not in this Arch84 (pacman -S " + name + ")")
    try:
        packs = __import__(prog).P
        t = None
        for file in packs:
            if file[:file.rfind("-")] == name:
                t = list(packs[file])
        packs = None
    except (ImportError, AttributeError):
        t = None
    finally:
        sys.modules.pop(prog, None)
    if t is None:
        raise VFSError(prog + " does not have " + name + " (send Arch84 again)")
    gc.collect()
    t.reverse()
    while t:
        yield t.pop()


def flash_lines(name, path):
    # the lines of one file of a package: a record "F path size sum", then records "+ text" (A84PM)
    want = "F\t" + path + "\t"
    carry = rest = ""
    on = False
    for p in pieces(name):
        p = (carry + p).split("\n")
        carry = p.pop()
        for ln in p:
            if ln[:2] != "+\t":
                if on:
                    if rest:
                        yield rest
                    return
                on = ln[:len(want)] == want
            elif on:
                ln = ln[2:].replace("\\\\", "\0").replace("\\n", "\n").replace("\\t", "\t").replace("\\r", "\r").replace("\0", "\\")
                ln = (rest + ln).split("\n")
                rest = ln.pop()
                for x in ln:
                    yield x
    raise VFSError("package " + name + " has no " + path + " any more")


def cmd_python(sh, args):
    if args and args[0] == "-c" and len(args) > 1:
        ns = names(sh, ["-c"] + args[2:])
        st = attempt(sh, args[1], ns)
        return ns["_bad"][0] if st is None else st
    if not args and sh.stdin is None:
        return prompt(sh, names(sh, [""]))
    if args and args[0][:1] == "-" and len(args[0]) > 1:
        sh.err("usage: python [FILE [ARG...] | -c CODE]")
        return 2
    f = args[0] if args else "-"
    import gc
    ns = names(sh, args or ["-"])
    big = False
    try:
        inside = archived(sh, f) if f != "-" else None
        size = inside[2] if inside else sh.fsize(f) if f != "-" else 0
        if (size > 2000 or inside) and hasattr(gc, "mem_free") and gc.mem_free() < min(48000, 14000 + 4 * size + (9000 if inside else 0)):
            # a large program gets the room of the commands used before (they load again when needed)
            from A84CD import evict
            evict()
            sh.k.release_spare()
            big = True
        for code in parts(flash_lines(inside[0], inside[1]) if inside else sh.lines(f)):
            gc.collect()
            st = attempt(sh, code, ns)
            if st is not None:
                return st
    except VFSError as e:
        sh.err("python: " + f + ": " + str(e))
        return 2
    except MemoryError as e:
        return problem(sh, e)
    finally:
        if big:
            gc.collect()
            sh.k.hold_spare()
    return ns["_bad"][0]


COMMANDS["python"] = cmd_python
