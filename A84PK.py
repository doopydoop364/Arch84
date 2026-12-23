# A84PK: the makepkg command (Arch84 module, lazily loaded). Registers itself into COMMANDS.
#   makepkg [-d DEP]... DIR NAME VERSION [DESCRIPTION...]
import gc
import sys
from A84KN import together
together("A84B7", 21000, "A84PM", "A84PD")
from A84FS import VFSError, dlen, dpieces
from A84CD import COMMANDS
from A84PM import CHUNK, MAGIC, REPO, SYNCDB, PkgError, Sum, esc, ok_dep, ok_name, ok_path, ok_ver
from A84PD import mkdirs


def build(vfs, src, name, version, desc, depends, more=()):
    # packs the tree under src (whose layout is the target filesystem) into
    # REPO/<name>-<version>.ar84; -> (path, files, bytes). more: header lines "groups ..", "needs .."
    if not ok_name(name) or not ok_ver(version):
        raise PkgError("bad package name or version")
    for d in depends:
        if not ok_dep(d):
            raise PkgError("bad dependency: " + d)
    dirs = []
    files = []
    stack = [src]
    base = len(src.rstrip("/"))
    while stack:
        p = stack.pop()
        for n in vfs.listdir(p):
            q = p.rstrip("/") + "/" + n
            rel = q[base:]
            top = rel.count("/") == 1 and vfs.isdir(q)     # /usr, /etc ...: system dirs
            if not ok_path(rel + "/x" if top else rel):
                raise PkgError("path not allowed in a package: " + rel[:40])
            if vfs.isdir(q):
                if not top:
                    dirs.append(rel)
                stack.append(q)
            else:
                files.append((rel, q))
    dirs.sort()
    files.sort()
    if len(dirs) + len(files) > 300:
        raise PkgError("too many entries (limit 300)")
    mkdirs(vfs, REPO, [])
    out = REPO + "/" + name + "-" + version + ".ar84"
    vfs.write(out, "")
    tot = Sum()
    buf = ""
    head = [MAGIC, "name " + name, "version " + version]
    if desc != "":
        head.append("desc " + esc(desc))
    if depends:
        head.append("depends " + " ".join(depends))
    head += list(more)
    lines = head + ["D\t" + d for d in dirs]
    nbytes = 0
    for line in lines:
        tot.add(line + "\n")
        buf += line + "\n"
        if len(buf) > 400:
            vfs.append(out, buf)
            buf = ""
    for rel, q in files:
        data = vfs._file(q).data
        fs = Sum()
        for piece in dpieces(data):
            fs.add(piece)
        size = dlen(data)
        if size > 20000:
            raise PkgError("file too large (limit 20000 chars): " + rel)
        nbytes += size
        line = "F\t" + rel + "\t" + str(size) + "\t" + fs.hex()
        tot.add(line + "\n")
        buf += line + "\n"
        for piece in dpieces(data):
            for i in range(0, len(piece), CHUNK):
                line = "+\t" + esc(piece[i:i + CHUNK])
                tot.add(line + "\n")
                buf += line + "\n"
                if len(buf) > 400:
                    vfs.append(out, buf)
                    buf = ""
    buf += "END\t" + str(len(dirs) + len(files)) + "\t" + tot.hex() + "\n"
    vfs.append(out, buf)
    if vfs.isfile(SYNCDB):
        vfs.remove(SYNCDB)
    return out, len(files), nbytes


def run(sh, args):
    deps = []
    rest = []
    i = 0
    while i < len(args):
        if args[i] == "-d" and i + 1 < len(args):
            deps.append(args[i + 1])
            i += 2
        else:
            rest.append(args[i])
            i += 1
    if len(rest) < 3:
        sh.err("usage: makepkg [-d DEP]... DIR NAME VERSION [DESCRIPTION...]")
        return 1
    try:
        out, nf, nb = build(sh.vfs, sh.resolve(rest[0]), rest[1], rest[2], " ".join(rest[3:]), deps)
    except (PkgError, VFSError) as e:
        sh.err("makepkg: " + str(e))
        return 1
    sh.out("built " + out + " (" + str(nf) + " files, " + str(nb) + " chars)\n")
    return 0


def cmd_makepkg(sh, args):
    try:
        return run(sh, args)
    finally:
        if getattr(sys.implementation, "name", "") != "cpython":        # (as pacman does)
            COMMANDS.pop("makepkg", None)
            for m in ("A84PK", "A84PM", "A84PD"):
                sys.modules.pop(m, None)
            gc.collect()


COMMANDS["makepkg"] = cmd_makepkg
