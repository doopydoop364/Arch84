# A84LN: ln, readlink, realpath (Arch84 module, lazily loaded). A link is a small file whose text is the place it
# points to, marked by its mode (LINK in A84FS); versions from before 2026-12-23 see that file.
from A84FS import LINK, VFSError, basename
from A84CD import COMMANDS, fail


def cmd_ln(sh, args):
    on = ""
    rest = []
    for a in args:
        if a[:1] == "-" and len(a) > 1 and a.strip("-sfnv") == "":
            on += a
        else:
            rest.append(a)
    if not rest:
        sh.err("usage: ln -s [-fn] TARGET... [LINK | DIR]")
        return 1
    if "s" not in on:
        sh.err("ln: only links with -s: here a file has one name")
        return 1
    v = sh.vfs
    dst = rest.pop() if len(rest) > 1 else "."
    d = sh.resolve(dst)
    into = v.isdir(d) and not ("n" in on and v.islink(d))
    if len(rest) > 1 and not into:
        sh.err("ln: target '" + dst + "' is not a directory")
        return 1
    st = 0
    for t in rest:
        p = d.rstrip("/") + "/" + (basename(t.rstrip("/")) or "/") if into else d
        try:
            if t == "":
                raise VFSError("No such file or directory")
            if p.endswith("/.") or p.endswith("/.."):
                raise VFSError("File exists")
            p = v.real(p, False)
            if v.get(p, False) is not None:
                if "f" not in on or v.isdir(p) and not v.islink(p):
                    raise VFSError("File exists")
                if v.get(sh.resolve(t)) is v.get(p, False):
                    raise VFSError("it would point to itself")
                v.remove(p)
            v.write(p, t)
            v.get(p, False).m = LINK
        except VFSError as e:
            st = fail(sh, "ln", "failed to create symbolic link '" + p + "'", e)
            continue
        if "v" in on:
            sh.out("'" + p + "' -> '" + t + "'\n")
    return st


def cmd_readlink(sh, args):
    full = args[:1] == ["-f"]
    st = 0 if args else 1
    for a in args[1:] if full else args:
        p = sh.resolve(a)
        if a == "":
            st = 1
        elif full:
            try:
                sh.out(sh.vfs.real(p) + "\n")
            except VFSError:
                st = 1
        elif sh.vfs.islink(p):
            sh.out(sh.vfs.get(p, False).data + "\n")
        else:
            st = 1
    return st


COMMANDS.update({"ln": cmd_ln, "readlink": cmd_readlink})
