# A84CG: rm rmdir cp mv (Arch84 module, lazily loaded; split from A84CD so the
# always-resident part stays small). Registers itself into COMMANDS.

from A84FS import DEFAULT_DIRS, LINK, Node, VFSError, basename, normalize, usual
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


def options(sh, cmd, args, known):
    # -> (the letters given, the names), or None after a complaint
    got = ""
    names = []
    for n in range(len(args)):
        a = args[n]
        if a == "--":
            names += args[n + 1:]
            break
        if len(a) < 2 or a[0] != "-":
            names.append(a)
            continue
        for c in LONG.get(a, a[1:]):
            if c not in known:
                sh.err(cmd + ": " + ("unrecognized option '" + a + "'" if a[1] == "-" else "invalid option -- '" + c + "'"))
                return None
            got += c
    return got, names


LONG = {"--recursive": "r", "--force": "f", "--verbose": "v", "--interactive": "i", "--no-clobber": "n", "--update": "u",
        "--parents": "p", "--dir": "d", "--archive": "a", "--no-preserve-root": "!", "--no-target-directory": "T"}


def yes(sh, question):
    a = sh.ask(question + "? ")
    return a is not None and a.strip()[:1].lower() == "y"


def quoted(path):
    return "'" + path + "'"


def cmd_rm(sh, args):
    o = options(sh, "rm", args, "rRfivdI!")
    if o is None:
        return 1
    o, files = o
    if not files:
        if "f" not in o:
            sh.err("rm: missing operand")
            return 1
        return 0
    st = 0
    vfs = sh.vfs
    n = len(files)
    if o.rfind("I") > max(o.rfind("f"), o.rfind("i")) and (n > 3 or "r" in o.lower()) and not yes(
            sh, "rm: remove " + str(n) + " argument" + ("s" if n > 1 else "") + (" recursively" if "r" in o.lower() else "")):
        return 0
    for a in files:
        path = sh.resolve(a)
        try:
            folder = vfs.isdir(path) and not vfs.islink(path)
            if folder:
                if "r" not in o.lower() and ("d" not in o or vfs.listdir(path)):
                    raise VFSError("Directory not empty" if "d" in o else "Is a directory")
                path = vfs.real(path)
                if path == "/" or (vfs.real(sh.cwd) + "/").startswith(path + "/"):
                    raise VFSError("refusing to remove cwd or /")
                if "!" not in o and (path in DEFAULT_DIRS or path == sh.k.env.get("HOME")):
                    # (on Linux only / is safe; here there is no root password between a typing mistake and /etc)
                    raise VFSError("the system needs it (--no-preserve-root removes it)")
            elif "f" in o and vfs.get(path, False) is None:
                continue
            # (the last one of -i and -f counts)
            if o.rfind("i") > o.rfind("f") and vfs.get(path, False) is not None and not yes(
                    sh, "rm: remove " + ("directory " if folder else "file ") + quoted(a)):
                continue
            if folder:
                rm_tree(vfs, path)
            else:
                vfs.remove(path)
            if "v" in o:
                sh.out("removed " + ("directory " if folder else "") + quoted(a) + "\n")
        except VFSError as e:
            st = fail(sh, "rm", "cannot remove " + quoted(a), e)
    return st


def cmd_rmdir(sh, args):
    o = options(sh, "rmdir", args, "pv")
    if o is None or not need(sh, "rmdir", o[1]):
        return 1
    o, todo = o
    st = 0
    todo = [a.rstrip("/") or "/" for a in todo]
    while todo:
        a = todo.pop(0)
        path = sh.resolve(a)
        try:
            if not sh.vfs.isdir(path) or sh.vfs.islink(path):
                if sh.vfs.get(path, False) is not None:
                    raise VFSError("Not a directory")
                raise VFSError("No such file or directory")
            if (sh.vfs.real(sh.cwd) + "/").startswith(sh.vfs.real(path) + "/"):
                raise VFSError("is the current directory")
            if "v" in o:
                sh.out("rmdir: removing directory, " + quoted(a) + "\n")
            sh.vfs.remove(path)
            if "p" in o and "/" in a.strip("/"):        # a/b/c, then a/b, then a
                todo.insert(0, a[:a.rfind("/")])
        except VFSError as e:
            st = fail(sh, "rmdir", "failed to remove " + quoted(a), e)
    return st


def mkdir(sh, args):
    # mkdir with more than -p (A84CD.cmd_mkdir has the rest)
    o = options(sh, "mkdir", args, "pv")
    if o is None or not need(sh, "mkdir", o[1]):
        return 1
    st = 0
    for a in o[1]:
        todo = [a]
        if "p" in o[0]:
            parts = a.split("/")
            todo = [t for t in ["/".join(parts[:n + 1]) for n in range(len(parts))] if t and not sh.vfs.isdir(sh.resolve(t))]
        for t in todo:
            try:
                if "p" in o[0] and sh.vfs.exists(sh.resolve(t)):
                    raise VFSError("Not a directory")
                sh.vfs.mkdir(sh.resolve(t))
                if "v" in o[0]:
                    sh.out("mkdir: created directory " + quoted(t) + "\n")
            except VFSError as e:
                st = fail(sh, "mkdir", "cannot create directory " + quoted(t), e)
                break
    return st


def dest_for(sh, src, dst):
    d = sh.resolve(dst)
    if sh.vfs.isdir(d):
        if src.rstrip("/").split("/")[-1] in (".", ".."):       # cp -r a/. DIR: what is in a, not a itself
            return d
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


def target(sh, cmd, args, known):
    # the common part of cp and mv -> (letters, [(source, its path, where it goes)], the directory or None), or None
    at = None
    for i in range(len(args)):
        a = args[i]
        if a == "--":
            break
        if a[:19] == "--target-directory=":
            at = a[19:]
            args = args[:i] + args[i + 1:]
            break
        t = a.find("t") if a[:1] == "-" and a[:2] != "--" else -1
        if t > 0 and (a[t + 1:] or i + 1 < len(args)):          # -t DIR, -tDIR, -vt DIR
            at = a[t + 1:] or args[i + 1]
            args = args[:i] + ([a[:t]] if t > 1 else []) + args[i + (1 if a[t + 1:] else 2):]
            break
    o = options(sh, cmd, args, known + "T")
    if o is None:
        return None
    o, names = o
    if at is not None:                  # -t DIR: it comes first
        if not sh.vfs.isdir(sh.resolve(at)):
            sh.err(cmd + ": target directory " + quoted(at) + ": No such file or directory")
            return None
        if names:
            names.append(at)
    if len(names) < 2:
        sh.err(cmd + ": missing " + ("destination file operand after " + quoted(names[0]) if names else "file operand"))
        return None
    dst = names.pop()
    folder = sh.vfs.isdir(sh.resolve(dst)) and "T" not in o
    if len(names) > 1 and not folder:
        sh.err(cmd + ": target '" + dst + "' is not a directory")
        return None
    out = []
    for s in names:
        out.append((s, sh.resolve(s), dest_for(sh, s, dst) if folder else sh.resolve(dst), dst))
    return o, out


def wanted(sh, cmd, o, sp, dp, dst, made):
    # may dp be written? -n -i -u, and a name that ends in "/" is a directory. made: what this command has put where so far
    vfs = sh.vfs
    if dst[-1:] == "/" and not vfs.isdir(sh.resolve(dst)) and not vfs.isdir(sp) and vfs.get(sp, False) is not None:
        raise VFSError("'" + dst + "' is not a directory")
    old = vfs.get(dp, False)
    new = vfs.get(sp, False)
    if old is None or new is None or old.is_dir:
        return True
    twice = dp in made and not new.is_dir   # (mv a/x b/x DIR: the first x would be gone)
    if twice and made[dp] == sp:
        return False
    if "u" in o and new.t <= old.t:
        return False
    k = max(o.rfind("n"), o.rfind("i"), o.rfind("f"))        # (the last one counts)
    if k >= 0 and o[k] != "f" and not (o[k] == "i" and yes(sh, cmd + ": overwrite " + quoted(dp))):
        return False
    if twice:                           # -n, -u and a "no" skip it first, as on Linux
        raise VFSError("will not overwrite just-created " + quoted(dp))
    return True


def cmd_cp(sh, args):
    o = target(sh, "cp", args, "rRafinuvp")
    if o is None:
        return 1
    o, todo = o
    rec = "r" in o or "R" in o or "a" in o
    st = 0
    made = {}
    for s, sp, dp, dst in todo:
        try:
            if sh.vfs.isdir(sp) and not rec:
                raise VFSError("omitting directory")
            if not wanted(sh, "cp", o, sp, dp, dst, made):
                continue
            t = sh.vfs.get(sp, False)
            if rec and sh.vfs.islink(sp):
                copy_tree(sh.vfs, sp, dp)
            elif sh.vfs.isdir(sp):
                sp = sh.vfs.real(sp)
                if (sh.vfs.real(dp) + "/").startswith(sp.rstrip("/") + "/"):
                    raise VFSError("cannot copy a directory into itself")
                copy_tree(sh.vfs, sp, dp)
            else:
                sh.vfs.copyfile(sp, dp)   # shares the pieces
                if ("p" in o or "a" in o) and sh.vfs.get(dp).t != t.t:
                    sh.vfs.get(dp).t = sh.vfs.get(sp).t
            made[dp] = sp
            if "v" in o:
                sh.out(quoted(s) + " -> " + quoted(dp) + "\n")
        except VFSError as e:
            st = fail(sh, "cp", "cannot copy " + quoted(s), e)
    return st


def cmd_mv(sh, args):
    o = target(sh, "mv", args, "finuv")
    if o is None:
        return 1
    o, todo = o
    st = 0
    made = {}
    for s, sp, dp, dst in todo:
        try:
            if (sh.vfs.real(sh.cwd) + "/").startswith(sh.vfs.real(sp, False) + "/"):
                raise VFSError("is the current directory")
            if s.rstrip("/").split("/")[-1] in (".", ".."):
                raise VFSError("Device or resource busy")
            if not wanted(sh, "mv", o, sp, dp, dst, made):
                continue
            sh.vfs.rename(sp, dp)
            made[dp] = sp
            if "v" in o:
                sh.out("renamed " + quoted(s) + " -> " + quoted(dp) + "\n")
        except VFSError as e:
            st = fail(sh, "mv", "cannot move " + quoted(s), e)
    return st


COMMANDS.update({"rm": cmd_rm, "rmdir": cmd_rmdir, "cp": cmd_cp, "mv": cmd_mv})
