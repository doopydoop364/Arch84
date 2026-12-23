# A84AG: awk's files and commands: > >> | getline close system, and records that are not lines (Arch84 module,
# loaded by A84AK when a program uses them). a_ is the running awk.
from A84FS import VFSError, iter_lines
from A84CD import load_command


def write(a_, s, op="", to=""):
    if op == "" or to == "/dev/stdout" or to == "-":
        a_.sh.out(s)
        return
    if to == "/dev/stderr":
        a_.sh.err(s[:-1] if s[-1:] == "\n" else s)
        return
    o = a_.outs.get(to)
    if o is None:
        o = a_.outs[to] = [op[:1], None if op == "|" else a_.sh.opened((op, to))[0], [], 0]
    o[2].append(s)
    o[3] += len(s)
    if o[1] and o[3] > 500:
        flush(a_, o)


def flush(a_, o):
    if o[1] and o[2]:
        a_.sh.vfs.append(o[1], "".join(o[2]))
        o[2] = []
        o[3] = 0


def close(a_, name):
    st = -1
    if a_.ins.pop(name, None) is not None:
        st = 0
    o = a_.outs.pop(name, None)
    if o is not None:
        st = 0
        flush(a_, o)
        if not o[1]:
            st = command(a_, name, ["".join(o[2])])
    return st


def command(a_, line, stdin=None, sink=None):
    sh = a_.sh
    for o in a_.outs.values():
        flush(a_, o)
    sh.flush_out()
    keep = (sh.stdin, sh._sink)
    if stdin is not None:
        sh.stdin = stdin
    if sink is not None:
        sh._sink = sink
    try:
        load_command(line.split(" ")[0])        # now: inside of the shell the stack may not be enough for that
        sh.execute(line)
        sh.flush_out()
    finally:
        sh.stdin, sh._sink = keep
    return sh.status


def records(a_, lines):
    rs = a_.text(a_.v["RS"])
    if rs == "\n":
        return lines
    if rs == "":
        return paragraphs(a_, lines)
    s = "\n".join(lines)
    if s == "":
        return iter(())
    s += "\n"
    if len(rs) > 1:
        f = a_.split(s, rs)
    else:
        f = s.split(rs)
    if f[-1] == "":
        f.pop()
    return iter(f)


def paragraphs(a_, lines):
    a = []
    for ln in lines:
        if ln != "":
            a.append(ln)
        elif a:
            yield "\n".join(a)
            a = []
    if a:
        yield "\n".join(a)


def getline(a_, d, k, src=None, run=0):
    if src is None:
        x = a_.following()
    else:
        it = a_.ins.get(src)
        if it is None:
            o = a_.outs.get(src)
            if o:
                flush(a_, o)
            try:
                if run:
                    box = [""]
                    command(a_, src, None, box)
                    it = iter_lines(box[0])
                else:
                    a_.sh.vfs.size(a_.sh.resolve(src)) if src != "-" else 0
                    it = a_.sh.lines(src)
            except VFSError:
                return -1
            it = a_.ins[src] = records(a_, it)
        x = None
        for x in it:
            break
    if x is None:
        return 0
    if d is None:
        a_.r[0] = (x,)
    else:
        d[k] = (x,)
    return 1


OWN = (globals(),)     # for A84CD.empty
