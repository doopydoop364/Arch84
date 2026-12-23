# A84C2: text commands: true false grep find (Arch84 module, split from A84C2 so each lazily loaded piece
# has a small compile-time memory peak). Registers itself into COMMANDS.

from A84FS import LINK, VFSError, basename
from A84CD import COMMANDS, join


def cmd_true(sh, args):
    return 0


def cmd_false(sh, args):
    return 1


def glob_match(pat, s):
    # * and ? only; iterative
    p = 0
    i = 0
    star = -1
    mark = 0
    while i < len(s):
        if p < len(pat) and pat[p] == "*":
            star = p
            mark = i
            p += 1
        elif p < len(pat) and (pat[p] == "?" or pat[p] == s[i]):
            p += 1
            i += 1
        elif star >= 0:
            p = star + 1
            mark += 1
            i = mark
        else:
            return False
    while p < len(pat) and pat[p] == "*":
        p += 1
    return p == len(pat)


def cmd_find(sh, args):
    start = "."
    name = None
    typ = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-name" and i + 1 < len(args):
            name = args[i + 1]
            i += 2
        elif a == "-type" and i + 1 < len(args):
            typ = args[i + 1]
            i += 2
        elif a[:1] == "-":
            sh.err("find: unknown predicate '" + a + "'")
            return 1
        else:
            start = a
            i += 1
    root = sh.resolve(start)
    if not sh.vfs.exists(root):
        sh.err("find: '" + start + "': No such file or directory")
        return 1
    stack = [(start, root)]
    while stack:
        disp, ab = stack.pop()
        node = sh.vfs.get(ab, False)
        ok = name is None or glob_match(name, basename(ab))
        if typ == "d" and not node.is_dir:
            ok = False
        if typ == "f" and (node.is_dir or node.m == LINK) or typ == "l" and node.m != LINK:
            ok = False
        if ok:
            sh.out(disp + "\n")
        if node.is_dir:
            names = sh.vfs.listdir(ab)
            for j in range(len(names) - 1, -1, -1):
                stack.append((join(disp, names[j]), join(ab, names[j])))

COMMANDS.update({
    "true": cmd_true, "false": cmd_false, "find": cmd_find,
})
