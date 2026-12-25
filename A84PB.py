# A84PB: the local repository and what to install (pacman -S) for
# pacman (Arch84 module, lazily loaded). No output here: A84PX prints. The index itself is made by A84PV.
import sys
from A84PM import unesc
import A84FS
from A84FS import VFSError
from A84PM import REPO, SYNCDB, PkgError, dep_ok, slot, split_dep, vkey
from A84PD import PARTS, db_names, db_read, remote_rows


# the parts of the system (A84YS.TABLE): their names are enough here, loading the table took the room that a plan needs
OWN = " arch84 archive bc curl desktop edit findutils gawk grep less makepkg man-db sed selftest vm "


def own(name):
    # an installed part of the system? Noted for A84PI
    name = " " + name + " "
    if name not in OWN or name in A84FS.LEFT:
        return False
    if name[1:-1] not in PARTS:
        PARTS.append(name[1:-1])
    return True


def index(vfs):
    from A84PV import sync
    sync(vfs)
    sync = None
    if getattr(sys.implementation, "name", "") != "cpython" and sys.modules.get("A84PV") is not sys.modules.get("A84PB"):
        sys.modules.pop("A84PV", None)      # its room is needed for the plan (tools/bundle.py makes one program of the two)


def called(file):
    # /dir/NAME-VERSION.ar84 or net:NAME-VERSION.ar84 -> NAME
    file = file[max(file.rfind("/"), file.rfind(":")) + 1:]
    return file[:file.rfind("-")]


def repo(vfs, names=None):
    # yields (name, version, path, depends, desc) for every package of the local repository
    # (NAME-VERSION.ar84 files), of the flash repositories and of the mirror, from the index, made anew
    # when it no longer matches the directory. One row at a time: the list can be long. names: only these packages
    n = 0
    if vfs.isfile(SYNCDB):
        files = [f for f in vfs.listdir(REPO) if f.endswith(".ar84")] if vfs.isdir(REPO) else []
        n = len(files)
        for line in vfs.lines(SYNCDB):
            f = line.split("\t")
            if len(f) == 5 and f[2][:4] != "mod:" and f[2][:4] != "net:":
                n = n - 1 if f[2] in files else -1
                if n < 0:
                    break
    else:
        n = -1
    if n:
        index(vfs)
    have = []
    if vfs.isfile(SYNCDB):
        for line in vfs.lines(SYNCDB):
            f = line.split("\t")
            if names is not None and f[0] not in names:
                continue
            if len(f) == 5 and f[2][:4] != "net:":      # (older versions wrote those here too)
                have.append(f[0] + "-" + f[1])
                yield f[0], f[1], f[2] if f[2][:4] == "mod:" else REPO + "/" + f[2], f[3].split(), unesc(f[4])
    for r in remote_rows(vfs, names):       # what only the mirror has
        if r[0] + "-" + r[1] not in have:
            yield r[0], r[1], "net:" + r[2], r[5], r[6]


def members(vfs, group):
    # the packages of the mirror in a group
    return [r[0] for r in remote_rows(vfs) if group in r[7].split(" ")]


FOUND = {}          # name: what `newest` says, while one command is planned


def look(vfs, names):
    # one reading of the index for all of them: one for each took the calculator minutes
    for n in names:
        FOUND[n] = None
    for n, v, p, d, ds in repo(vfs, names):
        if FOUND[n] is None or vkey(v) > vkey(FOUND[n][0]):
            FOUND[n] = (v, p, d, ds)


def newest(vfs, name, again=False):
    # (version, path, depends, desc) of the newest repository version, or None; again: what was read before will do
    if not again or name not in FOUND:
        look(vfs, (name,))
    return FOUND[name]


def upgrades(vfs):
    # [(name, installed version, new version, path)] for installed packages
    out = []
    FOUND.clear()
    look(vfs, db_names(vfs))
    for n in db_names(vfs):
        m = db_read(vfs, n, False)
        b = newest(vfs, n, True)
        if m is not None and b is not None and vkey(b[0]) > vkey(m["version"]):
            out.append((n, m["version"], b[0], b[1]))
    return out


def safe(vfs, files):
    # raises when installing `files` would leave an installed package with a dependency that no
    # longer fits (lib 2.0 while something still wants lib<2.0); nothing has changed yet then
    new = {}
    rest = []
    for p in files:
        n = called(p)
        if FOUND.get(n) and FOUND[n][1] == p:
            new[n] = FOUND[n][0], FOUND[n][2]
        else:
            rest.append(n)
    if rest:                            # (-U: any version)
        for n, v, p, d, ds in repo(vfs, rest):
            if p in files:
                new[n] = (v, d)
    for p in files:
        if p[:1] == "/" and p[:len(REPO)] != REPO:      # -U: the file may be anywhere; its header is enough
            from A84PS import records
            h = {}
            for kind, x, y, z in records(vfs, p):
                if kind != "H":
                    break
                h[x] = y
            if "name" in h and "version" in h:
                new[h["name"]] = (h["version"], h.get("depends", "").split())
    for o in new:                       # (-U: plan() has not looked at these)
        for d in new[o][1]:
            n = split_dep(d)[0]
            if n not in new and db_read(vfs, n, False) is None:
                own(n)
    for o in db_names(vfs):
        if o in new:
            deps = new[o][1]
        else:
            m = db_read(vfs, o, False)
            deps = m["depends"] if m is not None else ()
        for d in deps:
            n = split_dep(d)[0]
            if n in new and not dep_ok(d, new[n][0]):
                raise PkgError("installing " + n + " " + new[n][0] + " breaks dependency '" + d + "' required by " + o)


def plan(vfs, token, order, seen, depth=0, deps=None):
    # package files to install for `token` (name or name>=ver), dependencies first;
    # paths added only as dependencies are also appended to `deps`
    if deps is None:
        deps = []
    name = split_dep(token)[0]
    if depth > 8 or name in seen:
        raise PkgError("dependency loop at " + name)
    have = db_read(vfs, name, False)
    if have is not None and dep_ok(token, have["version"]) or have is None and own(name):
        return
    best = newest(vfs, name, True) if name != "arch84" else None
    if best is None and have is not None:
        raise PkgError("needs " + token + ", this is " + have["version"] + " (update the system)")
    if best is None:
        import A84YS
        raise PkgError(A84YS.missing(name))
    if not dep_ok(token, best[0]):
        raise PkgError("cannot satisfy " + token + " (repository has " + best[0] + ")")
    seen.append(name)
    for dep in best[2]:
        plan(vfs, dep, order, seen, depth + 1, deps)
    seen.pop()
    if best[1] not in order:
        order.append(best[1])
        if depth > 0 and have is None:
            deps.append(best[1])


def batch(vfs, files, named, limit):
    # the packages that came with Arch84 are unpacked before the installer is loaded: eight at once did not fit into the
    # lists of the calculator -> (the files for now, the names for later or None)
    names = [called(f) for f in files]
    size = {}
    for r in remote_rows(vfs, names):
        size["net:" + r[2]] = int(r[3])
    n = 0
    for k in range(len(files)):
        n += size.get(files[k], 0)
        if k and n > limit:
            return files[:k], [x for x in named if split_dep(x)[0] in names[k:]]
    return files, None


def choose(sh, op, mods, rest):
    # what `pacman -S / -U` has to install -> (paths in order, those that are only dependencies, the packages named,
    # characters to download, files to download)
    vfs = sh.vfs
    files = []
    del PARTS[:]
    FOUND.clear()
    named = []
    asdep = []
    if op == "U":
        for a in rest:
            files.append(sh.resolve(a))
    else:
        if "u" in mods:
            for n, o, v, p in upgrades(vfs):
                plan(vfs, n + "=" + v, files, [], 0, asdep)
        look(vfs, [split_dep(n)[0] for n in rest if split_dep(n)[0] not in FOUND])
        for n in rest:
            if n == "arch84":
                raise PkgError("arch84 is the system: pacman -Syu")
            group = ()
            b = newest(vfs, split_dep(n)[0], True)
            if b is None:
                group = members(vfs, n)
                if not group and db_read(vfs, n, False) is None:
                    from A84YS import change
                    if change(sh, op, rest):
                        return None, (), (), 0, 0       # (done, or about to be)
            for x in group or (n,):
                if group:
                    b = newest(vfs, x, True)
                m = db_read(vfs, x, False)
                if m and b and vkey(b[0]) > vkey(m["version"]):
                    plan(vfs, x + "=" + b[0], files, [], 0, asdep)      # one that is here: the newer version
                else:
                    plan(vfs, x, files, [], 0, asdep)
            named += group or (n,)
    size = down = 0
    if files:
        safe(vfs, files)
        if getattr(sys.implementation, "name", "") != "cpython":
            sys.modules.pop("A84YS", None)          # the installer needs its room
        for f in files:
            if f[:4] == "net:" and not slot(f[4:]):
                down += 1
                for r in remote_rows(vfs, (called(f),)):
                    if r[2] == f[4:]:
                        size += int(r[3])
    return files, asdep, named, size, down
