# A84PB: the local repository and what to install (pacman -S) for
# pacman (Arch84 module, lazily loaded). No output here: A84PX prints.
from A84PM import unesc
from A84FS import VFSError
from A84PM import REPO, SYNCDB, PkgError, esc, dep_ok, split_dep, vkey
from A84PD import db_names, db_read, mkdirs, remote_rows


def repo(vfs):
    # [(name, version, path, depends, desc)] for every package of the local repository
    # (NAME-VERSION.ar84 files) and of the flash repositories, from the index when it
    # still matches the directory
    if not vfs.isfile(SYNCDB):
        return sync(vfs)[0]
    files = []
    if vfs.isdir(REPO):
        for f in vfs.listdir(REPO):
            if f.endswith(".ar84"):
                files.append(f)
    rows = []
    nloc = 0
    for line in vfs.lines(SYNCDB):
        f = line.split("\t")
        if len(f) == 5:
            if f[2][:4] == "mod:" or f[2][:4] == "net:":
                rows.append((f[0], f[1], f[2], f[3].split(), unesc(f[4])))
            else:
                if f[2] not in files:
                    return sync(vfs)[0]
                nloc += 1
                rows.append((f[0], f[1], REPO + "/" + f[2], f[3].split(), unesc(f[4])))
    if nloc != len(files):
        return sync(vfs)[0]
    return rows


def flash_used(vfs):
    if vfs.isfile(SYNCDB):
        for line in vfs.lines(SYNCDB):
            if "\tmod:" in line:
                return True
    return False


def sync(vfs, look=False):
    # rescans the local repository, re-reads the flash repositories and rewrites the
    # index -> (rows, number skipped)
    from A84PS import scan
    rows = []
    bad = 0
    if vfs.isdir(REPO):
        for f in vfs.listdir(REPO):
            if not f.endswith(".ar84"):
                continue
            try:
                m = scan(vfs, REPO + "/" + f)
            except (PkgError, VFSError):
                bad += 1
                continue
            if f != m["name"] + "-" + m["version"] + ".ar84":
                bad += 1
                continue
            rows.append((m["name"], m["version"], REPO + "/" + f, m["depends"], m["desc"]))
    frows = []
    import gc
    gc.collect()                             # importing needs a contiguous read buffer
    try:
        # looking for a program that is not there takes the calculator 18 s: only when flash
        # repositories were in use the last time, or when asked to look (pacman -Syy)
        if not look and not flash_used(vfs):
            raise ImportError
        __import__("R84REG")                 # the registry exists: read the flash repositories
        import sys
        sys.modules.pop("R84REG", None)
        from A84PL import flash_rows
        frows, fbad = flash_rows()
        bad += fbad
    except ImportError:
        pass
    have = {}
    for r in rows + frows:
        have[r[0] + "-" + r[1]] = 1
    nrows = []
    for r in remote_rows(vfs):       # packages only the mirror has
        if r[0] + "-" + r[1] not in have:
            nrows.append((r[0], r[1], "net:" + r[2], r[5], r[6]))
    if not rows and not frows and not nrows and not vfs.isfile(SYNCDB):
        return rows, bad
    rows += frows
    rows += nrows
    mkdirs(vfs, SYNCDB[:SYNCDB.rfind("/")], [])
    vfs.write(SYNCDB, "")
    buf = ""
    for n, v, p, d, ds in rows:
        buf += n + "\t" + v + "\t" + (p if p[:4] == "mod:" or p[:4] == "net:" else p[len(REPO) + 1:]) + "\t" + " ".join(d) + "\t" + esc(ds) + "\n"
        if len(buf) > 400:
            vfs.append(SYNCDB, buf)
            buf = ""
    if buf != "":
        vfs.append(SYNCDB, buf)
    return rows, bad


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
        if p[:1] == "/":                    # -U: the file may be anywhere; its header is enough
            from A84PS import records
            h = {}
            for kind, x, y, z in records(vfs, p):
                if kind != "H":
                    break
                h[x] = y
            if "name" in h and "version" in h:
                new[h["name"]] = (h["version"], h.get("depends", "").split())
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
        raise PkgError("target not found: " + name)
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
