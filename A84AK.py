# A84AK: awk (Arch84 module, lazily loaded). It works in stages, each of which leaves the memory again: the words of
# the program are read by A84AT, A84AV and A84AW make Python functions of them, and A84AO runs those, with A84AU
# (functions, printf) and A84AG (files, commands) if it uses them. Loading takes a program's text and its code at once.
from A84FS import VFSError
from A84CD import COMMANDS, RUN, empty, load_command

USAGE = "usage: awk [-F SEP] [-v NAME=VALUE] 'PROGRAM' | -f FILE  [FILE...]"
LAST = [None, (), ()]           # the program before: its text, its functions, the parameters that are arrays


def translate(sh, prog):
    t = sh.helper("A84AT").tokens(prog)
    empty("A84AT")
    sh.helper("A84AV")
    t = sh.helper("A84AW").translate(t)
    empty("A84AW", "A84AV")
    return t


def finish(sh, outs):
    # what was written to files and commands, from here: inside of the program the stack is nearly used up
    todo = []
    for n in outs:
        how, path, text, size = outs[n]
        if path:
            sh.vfs.append(path, "".join(text))
        else:
            todo.append((n, "".join(text)))
    outs.clear()
    keep = sh.stdin
    for n, text in todo:
        load_command(n.split(" ")[0])
        sh.stdin = [text]
        sh.execute(n)
    sh.stdin = keep


def cmd_awk(sh, args):
    prog = []
    sets = []
    i = 0
    try:
        while i < len(args) and args[i][:1] == "-" and args[i] != "-":
            o = args[i]
            i += 1
            if o == "--":
                break
            if o[1] not in "Fvf" or len(o) == 2 and i >= len(args):
                sh.err(USAGE)
                return 1
            w = o[2:]
            if w == "":
                w = args[i]
                i += 1
            if o[1] == "f":
                prog.append("\n".join(sh.lines(w)))
            elif o[1] == "F":
                sets.append("FS=" + w)
            elif "=" in w:
                sets.append(w)
            else:
                raise ValueError("-v needs NAME=VALUE")
        if not prog:
            if i >= len(args):
                sh.err(USAGE)
                return 1
            prog = [args[i]]
            i += 1
        prog = "\n".join(prog)
        if LAST[0] != prog:
            LAST[:] = None, (), ()
            empty("A84AO", "A84AU", "A84AG")            # (of the program before this one)
            LAST[1:] = translate(sh, prog)
            LAST[0] = prog
        prog = None
        a = sh.helper("A84AO").Awk(sh)
        a.arrays = LAST[2]
        for w in sets:
            a.setvar(w)
        v = a.v
        v["ARGC"] = len(args) - i + 1
        v["ARGV"] = {"0": "awk"}
        for k in range(i, len(args)):
            v["ARGV"][str(k - i + 1)] = (args[k],)
        v["ENVIRON"] = {}
        for k in sh.k.env:
            v["ENVIRON"][k] = (str(sh.k.env[k]),)
        RUN.append("awk")
        try:
            st = a.run(LAST[1])
        finally:
            RUN.pop()
        n = a.outs
        a = v = None
        finish(sh, n)
        return st
    except (VFSError, ValueError, TypeError, NameError, SyntaxError, OverflowError) as e:
        sh.err("awk: " + str(e))
    except Exception as e:
        if type(e).__name__ not in ("AwkError", "PatternError"):
            raise
        sh.err("awk: " + str(e))
        return 1 if type(e).__name__ == "AwkError" else 2
    return 2


COMMANDS["awk"] = cmd_awk
