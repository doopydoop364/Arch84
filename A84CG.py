# A84CG: rm rmdir cp mv head tail (Arch84 module, lazily loaded; split from A84CD so the
# always-resident part stays small). Registers itself into COMMANDS.

from A84FS import LINK, Node, VFSError, basename, normalize, usual
from A84CD import COMMANDS, fail, need


def real(vfs, path, last=True):
    # the path without links in it (last False: the last name may be one). What isn't there stays as it is
    for n in range(9):
        node = vfs.root
        parts = normalize(path).split("/")[1:]
        for i in range(len(parts)):
            node = node.children.get(parts[i]) if node.is_dir else None
            if node is None:
                return "/" + "/".join(parts)
            if node.m == LINK and (last or i < len(parts) - 1):
                path = "/".join([normalize(node.data, "/" + "/".join(parts[:i]))] + parts[i + 1:])
                break
        else:
            return "/" + "/".join(parts)
    raise VFSError("Too many levels of symbolic links")


def differ(vfs, src, dst):
    # never put a file in its own place, or a link in the place of what it points to
    a = vfs.get(src, False)
    b = vfs.get(dst, False)
    if a is not None and b is not None:
        if a is b or a.m == LINK and vfs.get(src) is b:
            raise VFSError("they are the same file")
    return vfs.real(src, False), vfs.real(dst, False)


def vfs_copyfile(vfs, src, dst):
    # pieces are immutable strings, so a copy shares them: a 100 KB file
    # costs one small list, not another 100 KB
    s = vfs._file(src)
    d = s.data
    if s is vfs.get(dst):
        raise VFSError("they are the same file")
    if vfs.islink(dst) and not vfs.exists(dst):
        raise VFSError("not writing through a link to nothing")
    if isinstance(d, list):
        d = list(d)               # (a str or an external file's data is immutable and shared)
    parent, name = vfs._parent(dst, True)
    node = parent.children.get(name)
    if node is None:
        vfs._record(parent, name)
        node = parent.children[name] = Node(False, d)
        keep_mode(node, src, dst, s, usual(dst, False) // 4096)
    elif node.is_dir:
        raise VFSError("Is a directory")
    else:
        vfs._record(parent, name)
        node.data = d
    vfs.stamp(node)


def keep_mode(node, src, dst, old, user=None):
    if old.m == LINK:
        node.m = LINK
        return
    # the usual mode depends on the path (755 in .../bin): in another place it has to be written down
    m = usual(src, old.is_dir) if old.m is None else old.m
    if user is not None:
        m = m % 4096 + 4096 * user
    if m != usual(dst, old.is_dir):
        node.m = m
    elif node.m is not None:
        del node.m


def vfs_rename(vfs, src, dst):
    if src == "/":
        raise VFSError("Device or resource busy")
    if vfs.get(src, False) is None:
        raise VFSError("No such file or directory")
    src, dst = differ(vfs, src, dst)
    if dst.startswith(src + "/"):
        raise VFSError("Invalid argument")
    sparent, sname = vfs._parent(src)
    node = sparent.children.get(sname)
    if node is None:
        raise VFSError("No such file or directory")
    dparent, dname = vfs._parent(dst)
    old = dparent.children.get(dname)
    if old is not None:
        if old.is_dir:
            if not node.is_dir:
                raise VFSError("Is a directory")
            if old.children:
                raise VFSError("Directory not empty")
        elif node.is_dir:
            raise VFSError("Not a directory")
    vfs._record(sparent, sname)
    vfs._record(dparent, dname)
    keep_mode(node, src, dst, node)
    del sparent.children[sname]
    dparent.children[dname] = node
    vfs.dirty = True


def rm_tree(vfs, path):
    # iterative: no recursion limit to hit on a deep tree
    stack = [path]
    order = []
    while stack:
        p = stack.pop()
        order.append(p)
        if vfs.get(p, False).is_dir:        # (what a link points to stays)
            for n in vfs.listdir(p):
                stack.append(p.rstrip("/") + "/" + n)
    while order:
        vfs.remove(order.pop())


def cmd_rm(sh, args):
    rec = False
    force = False
    files = []
    opts = True
    for a in args:
        if opts and a == "--":
            opts = False
        elif opts and len(a) > 1 and a[0] == "-" and a.strip("rRf-") == "" and a.strip("-") != "":
            for c in a:
                if c == "r" or c == "R":
                    rec = True
                elif c == "f":
                    force = True
        else:
            files.append(a)
    if not files:
        if not force:
            sh.err("rm: missing operand")
            return 1
        return 0
    st = 0
    for a in files:
        path = sh.resolve(a)
        try:
            if sh.vfs.isdir(path) and not sh.vfs.islink(path):
                if not rec:
                    raise VFSError("Is a directory")
                path = sh.vfs.real(path)
                if path == "/" or (sh.vfs.real(sh.cwd) + "/").startswith(path + "/"):
                    raise VFSError("refusing to remove cwd or /")
                rm_tree(sh.vfs, path)
            elif force and sh.vfs.get(path, False) is None:
                continue
            else:
                sh.vfs.remove(path)
        except VFSError as e:
            st = fail(sh, "rm", "cannot remove '" + a + "'", e)
    return st


def cmd_rmdir(sh, args):
    if not need(sh, "rmdir", args):
        return 1
    st = 0
    for a in args:
        path = sh.resolve(a)
        try:
            if not sh.vfs.isdir(path) or sh.vfs.islink(path):
                if sh.vfs.get(path, False) is not None:
                    raise VFSError("Not a directory")
                raise VFSError("No such file or directory")
            if (sh.vfs.real(sh.cwd) + "/").startswith(sh.vfs.real(path) + "/"):
                raise VFSError("is the current directory")
            sh.vfs.remove(path)
        except VFSError as e:
            st = fail(sh, "rmdir", "failed to remove '" + a + "'", e)
    return st


def dest_for(sh, src, dst):
    d = sh.resolve(dst)
    if sh.vfs.isdir(d):
        return d.rstrip("/") + "/" + basename(sh.resolve(src))
    return d


def copy_tree(vfs, src, dst):
    # iterative; files share their (immutable) pieces
    stack = [(src, dst)]
    while stack:
        s, d = stack.pop()
        node = vfs.get(s, False)
        if node.m == LINK:
            s, d = differ(vfs, s, d)
            old = vfs.get(d, False)
            if old is not None:
                if old.is_dir:
                    raise VFSError("Is a directory")
                vfs.remove(d)
            vfs.write(d, node.data)
            vfs.get(d, False).m = LINK
        elif node.is_dir:
            if vfs.get(d, False) is None:
                vfs.mkdir(d)
            elif not vfs.isdir(d):
                raise VFSError("Not a directory")
            for n in vfs.listdir(s):
                stack.append((s.rstrip("/") + "/" + n, d.rstrip("/") + "/" + n))
        else:
            vfs.copyfile(s, d)


def cmd_cp(sh, args):
    rec = False
    rest = []
    for a in args:
        if a == "-r" or a == "-R":
            rec = True
        else:
            rest.append(a)
    args = rest
    if len(args) < 2:
        sh.err("cp: missing file operand")
        return 1
    srcs = args[:-1]
    dst = args[-1]
    if len(srcs) > 1 and not sh.vfs.isdir(sh.resolve(dst)):
        sh.err("cp: target '" + dst + "' is not a directory")
        return 1
    st = 0
    for s in srcs:
        try:
            sp = sh.resolve(s)
            dp = dest_for(sh, s, dst)
            if rec and sh.vfs.islink(sp):
                copy_tree(sh.vfs, sp, dp)
            elif sh.vfs.isdir(sp):
                if not rec:
                    raise VFSError("omitting directory")
                sp = sh.vfs.real(sp)
                if (sh.vfs.real(dp) + "/").startswith(sp.rstrip("/") + "/"):
                    raise VFSError("cannot copy a directory into itself")
                copy_tree(sh.vfs, sp, dp)
            else:
                sh.vfs.copyfile(sp, dp)   # shares the pieces
        except VFSError as e:
            st = fail(sh, "cp", "cannot copy '" + s + "'", e)
    return st


def cmd_mv(sh, args):
    if len(args) < 2:
        sh.err("mv: missing file operand")
        return 1
    srcs = args[:-1]
    dst = args[-1]
    if len(srcs) > 1 and not sh.vfs.isdir(sh.resolve(dst)):
        sh.err("mv: target '" + dst + "' is not a directory")
        return 1
    st = 0
    for s in srcs:
        try:
            sp = sh.resolve(s)
            if (sh.vfs.real(sh.cwd) + "/").startswith(sh.vfs.real(sp, False) + "/"):
                raise VFSError("is the current directory")
            sh.vfs.rename(sp, dest_for(sh, s, dst))
        except VFSError as e:
            st = fail(sh, "mv", "cannot move '" + s + "'", e)
    return st


def head_tail(sh, name, args):
    # -n N, -nN, -N; "-c N" characters; head -n -N: all but the last N; tail -n +N: from line N on
    w = "10"
    unit = "n"
    files = []
    args = list(args)
    while args:
        a = args.pop(0)
        if a[:2] in ("-n", "-c") and (len(a) > 2 or args):
            unit = a[1]
            w = a[2:] or args.pop(0)
        elif len(a) > 1 and a[0] == "-" and a[1:].strip("0123456789") == "":
            w = a[1:]                       # head -5
        else:
            files.append(a)
    try:
        n = int(w)
    except ValueError:
        sh.err(name + ": invalid number of " + ("lines" if unit == "n" else "bytes") + ": '" + w + "'")
        return 1
    if not files and sh.stdin is not None:
        files = ["-"]
    if not need(sh, name, files):
        return 1
    head = name == "head"
    # skip: tail +N; keep: how many of the last ones are held back (printed by tail, left out by head)
    skip = max(0, n - 1) if not head and w[0] == "+" else -1
    keep = abs(n) if not head or n < 0 else 0
    st = 0
    more = ""
    for a in files:
        try:
            it = sh.lines(a)
            if unit == "c":
                t = "".join([ln + "\n" for ln in it])[:sh.fsize(a)]
        except VFSError as e:
            st = fail(sh, name, a, e)
            continue
        if len(files) > 1:
            sh.out(more + "==> " + ("standard input" if a == "-" else a) + " <==\n")
            more = "\n"
        if unit == "c":
            sh.out(t[:n] if head else t[skip if skip > 0 else 0:] if skip >= -1 and w[0] == "+" else t[-keep:] if keep else "")
            continue
        held = []
        i = 0
        if keep or skip >= 0 or n:
            for line in it:
                i += 1
                if skip >= 0:
                    if i > skip:
                        sh.out(line + "\n")
                elif not keep:
                    sh.out(line + "\n")
                    if i >= n:
                        break
                else:
                    held.append(line)
                    if head and i > keep:
                        sh.out(held.pop(0) + "\n")
                    elif len(held) > 2 * keep + 32:
                        held = held[-keep:]      # a rolling window: tail never holds the file
        if not head and keep and skip < 0:
            for line in held[-keep:]:
                sh.out(line + "\n")
    return st


def cmd_head(sh, args):
    return head_tail(sh, "head", args)


def cmd_tail(sh, args):
    return head_tail(sh, "tail", args)

COMMANDS.update({"rm": cmd_rm, "rmdir": cmd_rmdir, "cp": cmd_cp, "mv": cmd_mv,
                 "head": cmd_head, "tail": cmd_tail})
