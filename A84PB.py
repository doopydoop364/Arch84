# A84PB: the local repository and what to install (pacman -S) for
# pacman (Arch84 module, lazily loaded). No output here: A84PX prints.
from A84PM import unesc
from A84FS import VFSError
from A84PM import REPO, SYNCDB, PkgError, esc, dep_ok, slot, split_dep, vkey
from A84PD import PARTS, db_names, db_read, mkdirs, remote_rows


def repo(vfs):
    # yields (name, version, path, depends, desc) for every package of the local repository
    # (NAME-VERSION.ar84 files), of the flash repositories and of the mirror, from the index, made anew
    # when it no longer matches the directory. One row at a time: the list can be long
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
        sync(vfs)
    have = []
    if vfs.isfile(SYNCDB):
        for line in vfs.lines(SYNCDB):
            f = line.split("\t")
            if len(f) == 5 and f[2][:4] != "net:":      # (older versions wrote those here too)
                have.append(f[0] + "-" + f[1])
                yield f[0], f[1], f[2] if f[2][:4] == "mod:" else REPO + "/" + f[2], f[3].split(), unesc(f[4])
    for r in remote_rows(vfs):              # what only the mirror has
        if r[0] + "-" + r[1] not in have:
            yield r[0], r[1], "net:" + r[2], r[5], r[6]


def flash_used(vfs):
    if vfs.isfile(SYNCDB):
        for line in vfs.lines(SYNCDB):
            if "\tmod:" in line:
                return True
    return False


def sync(vfs, look=False):
    # rescans the local repository, re-reads the flash repositories and rewrites the
    # index -> (number of packages, number skipped)
    import sys
    rows = []
    bad = 0
    if vfs.isdir(REPO):
        for f in vfs.listdir(REPO):
            if not f.endswith(".ar84"):
                continue
            from A84PS import scan           # (3.7 KB: only when there is a package file to read)
            try:
                m = scan(vfs, REPO + "/" + f)
            except (PkgError, VFSError):
                bad += 1
                continue
            if f != m["name"] + "-" + m["version"] + ".ar84":
                bad += 1
                continue
            rows.append((m["name"], m["version"], REPO + "/" + f, m["depends"], m["desc"]))
    if getattr(sys.implementation, "name", "") != "cpython":
        m = scan = None
        sys.modules.pop("A84PS", None)
    frows = []
    import gc
    gc.collect()                             # importing needs a contiguous read buffer
    try:
        # looking for a program that is not there takes the calculator 18 s: only when flash
        # repositories were in use the last time, or when asked to look (pacman -Syy)
        if not look and not flash_used(vfs):
            raise ImportError
        __import__("R84REG")                 # the registry exists: read the flash repositories
        sys.modules.pop("R84REG", None)
        from A84PL import flash_rows
        frows, fbad = flash_rows()
        bad += fbad
    except ImportError:
        pass
    rows += frows
    n = len(rows)
    have = [r[0] + "-" + r[1] for r in rows]
    for r in remote_rows(vfs):
        if r[0] + "-" + r[1] not in have:
            n += 1
    if n or vfs.isfile(SYNCDB):
        mkdirs(vfs, SYNCDB[:SYNCDB.rfind("/")], [])
        vfs.write(SYNCDB, "")
        for r in rows:
            p = r[2]
            vfs.append(SYNCDB, r[0] + "\t" + r[1] + "\t" + (p if p[:4] == "mod:" else p[len(REPO) + 1:]) + "\t" + " ".join(r[3]) + "\t" + esc(r[4]) + "\n")
        vfs.externalize(SYNCDB, 300)
    return n, bad


def members(vfs, group):
    # the packages of the mirror in a group
    return [r[0] for r in remote_rows(vfs) if group in r[7].split(" ")]


def newest(vfs, name):
    # (version, path, depends, desc) of the newest repository version, or None
    best = None
    for n, v, p, d, ds in repo(vfs):
        if n == name and (best is None or vkey(v) > vkey(best[0])):
            best = (v, p, d, ds)
    return best


def upgrades(vfs):
    # [(name, installed version, new version, path)] for installed packages
    out = []
    for n in db_names(vfs):
        m = db_read(vfs, n)
        b = newest(vfs, n)
        if m is not None and b is not None and vkey(b[0]) > vkey(m["version"]):
            out.append((n, m["version"], b[0], b[1]))
    return out


def safe(vfs, files):
    # raises when installing `files` would leave an installed package with a dependency that no
    # longer fits (lib 2.0 while something still wants lib<2.0); nothing has changed yet then
    new = {}
    for n, v, p, d, ds in repo(vfs):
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
            if n not in new and n not in PARTS and db_read(vfs, n, False) is None:
                from A84YS import part
                if part(n):
                    PARTS.append(n)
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
    if have is not None and dep_ok(token, have["version"]):
        return
    best = newest(vfs, name) if name != "arch84" else None
    if best is None and have is not None:
        raise PkgError("needs " + token + ", this is " + have["version"] + " (update the system)")
    if best is None:
        import A84YS
        if A84YS.part(name):
            PARTS.append(name)
            return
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


def choose(sh, op, mods, rest):
    # what `pacman -S / -U` has to install -> (paths in order, those that are only dependencies, the packages named,
    # characters to download, files to download)
    vfs = sh.vfs
    files = []
    del PARTS[:]
    named = []
    asdep = []
    if op == "U":
        for a in rest:
            files.append(sh.resolve(a))
    else:
        if "y" in mods:
            n, bad = sync(vfs, "yy" in mods)
            sh.out("synchronized " + str(n) + " packages" + (" (" + str(bad) + " skipped)" if bad else "") + "\n")
        if "u" in mods:
            for n, o, v, p in upgrades(vfs):
                plan(vfs, n + "=" + v, files, [], 0, asdep)
        for n in rest:
            if n == "arch84":
                raise PkgError("arch84 is the system: pacman -Syu")
            group = ()
            if newest(vfs, split_dep(n)[0]) is None:
                group = members(vfs, n)
                if not group and db_read(vfs, n, False) is None:
                    from A84YS import change
                    if change(sh, op, rest):
                        return None, (), (), 0, 0       # (done, or about to be)
            for x in group or (n,):
                plan(vfs, x, files, [], 0, asdep)
            named += group or (n,)
    size = down = 0
    if files:
        safe(vfs, files)
        import sys
        if getattr(sys.implementation, "name", "") != "cpython":
            sys.modules.pop("A84YS", None)          # the installer needs its room
        for f in files:
            if f[:4] == "net:" and not slot(f[4:]):
                down += 1
                for r in remote_rows(vfs):
                    if r[2] == f[4:]:
                        size += int(r[3])
    return files, asdep, named, size, down
