# A84PY: python - run Python from normal files (Arch84 module, lazily loaded): programs that come in
# packages, `python -c CODE`, and a >>> prompt. A program sees print and input going through the shell
# (so pipes work), `argv`, and `sh`, the shell itself.
from A84FS import VFSError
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
    return {"exit": leave, "quit": leave, "__name__": "__main__", "print": show, "input": ask, "argv": argv, "sh": sh}


def problem(sh, e):
    if isinstance(e, MemoryError):
        sh.err("python: out of memory")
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
        return v if isinstance(v, int) else 0 if v is None else 1
    except Exception as e:
        return problem(sh, e) if not show else problem(sh, e) and None
    return None if show else 0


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


def cmd_python(sh, args):
    if args and args[0] == "-c" and len(args) > 1:
        return attempt(sh, args[1], names(sh, ["-c"] + args[2:]))
    if not args and sh.stdin is None:
        return prompt(sh, names(sh, [""]))
    if args and args[0][:1] == "-" and len(args[0]) > 1:
        sh.err("usage: python [FILE [ARG...] | -c CODE]")
        return 2
    f = args[0] if args else "-"
    try:
        code = "\n".join(sh.lines(f)) + "\n"
        import gc
        gc.collect()
    except VFSError as e:
        sh.err("python: " + f + ": " + str(e))
        return 2
    except MemoryError as e:
        return problem(sh, e)
    return attempt(sh, code, names(sh, args or ["-"]))


COMMANDS["python"] = cmd_python
