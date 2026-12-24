# A84NM: room for more names (Arch84 module, loaded once in a session, from the prompt).
# MicroPython 1.13 keeps every name it has met. At 1,260 its table doubles: 5,136 bytes in one piece, or no program
# loads any more, with 40 KB free. So once a session has used some different programs, the table is made to grow
# here, at the prompt, where everything else can go first. (The next time is at 2,500 names)
# tidy() is for a session in which a command did not fit although there is enough free memory.
import gc

FULL = 1260             # names after the launcher's when the table has surely grown (it has some 50 of its own)


def number():
    # of a new name
    for n in (lambda **k: k)(**{"~" + str(gc.mem_free()): 0}):
        return id(n) >> 3


def grow(k, now=False):
    # -> the length of the list of programs from which to try again (A84SH.run). now: whatever the number is
    if not hasattr(gc, "mem_free") or k.grown:
        return 9999
    import builtins
    left = FULL - number()                      # (below 0: a large command made it grow)
    for n in dir(builtins):
        if n == "_seen":
            left += id(n) >> 3                  # (one of the launcher's names. Counted here: a line for it there cost 2.3 KB)
    if left > 220 and not now:
        return len(_seen[0]) + 3 * (left // 70 - 2)     # (a program brings some 70 names)
    if k.reclaim is not None:
        k.reclaim()
    k.release_spare()
    free = gc.mem_free()
    try:
        for i in range(left):
            getattr(k, "~" + chr(33 + i % 90) + chr(33 + i // 90), None)
            if i % 16 == 15:
                gc.collect()
                if gc.mem_free() < free - 5000:
                    break
        k.__class__.grown = True
    except MemoryError:
        pass
    k.hold_spare()
    return 9999 if k.grown else len(_seen[0]) + 3


def fresh(x):
    # a copy of a text, which goes to the lowest gap (names in MicroPython's table are no objects: id() not divisible by 4)
    return x[:1] + x[1:] if isinstance(x, str) and len(x) > 1 and not id(x) & 3 else x


def tidy(d):
    # What a large command made (files, their names) was put above its code and stays there, a few bytes here and there:
    # 34 KB free, but only 3 KB in one piece after an installation. Copies of all of it go below. Only at the prompt:
    # nothing else may hold an entry of the tree. Each entry is changed at once, so running out of memory does no harm.
    Node = d.__class__
    names = {}
    for k in d.children:
        o = d.children[k]
        if o.is_dir:
            tidy(o)
        n = Node(False)
        for a in ("is_dir", "data", "children", "t", "m"):
            v = getattr(o, a)
            if v != getattr(Node, a):
                if a == "data" and hasattr(v, "ids"):
                    v = v.__class__(v.store, list(v.ids), v.n)
                setattr(n, a, fresh(v))
        names[fresh(k)] = n
    d.children = names


def save_again(k):
    # The last save before the end did not fit, and nothing is left to take apart: what is missing is one block of a few hundred
    # bytes among many smaller ones. With a block of another size held each time, everything lands elsewhere -> saved?
    for i in range(1, 6):
        pad = None
        gc.collect()
        try:
            pad = bytearray(300 * i)
            k.sync()
            return True
        except Exception:           # (any: the next thing that happens is that the files are lost)
            pass
    return False


def make_room(sh, line):
    # -> the line, if it is to be tried again: its only command could not even be loaded (sh.tight 2), so nothing of it ran
    if sh.vfs._tx is None:
        try:
            tidy(sh.vfs.root)
        except MemoryError:             # (as far as it got: every step leaves a whole tree)
            pass
    sh.k.release_spare()
    sh.k.hold_spare()
    if sh.tight != 2 or line == getattr(sh, "redone", None):
        sh.redone = None
        return ""
    for c in ";|&<>$`(\n":
        if c in line:
            return ""
    sh.redone = line                    # (once)
    sh.warn("ash: made room, trying again\n")
    return line
