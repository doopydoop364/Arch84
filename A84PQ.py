# A84PQ: pacman queries -Q[ilkopedt], -Sl -Ss -Si, cleaning the cache (library for pacman, lazily loaded).
from A84FS import dpieces
from A84PM import REPO, SYNCDB, Sum, ok_name, split_dep
from A84PD import db_names, db_read, owner, requirers


def info(sh, m):
    sh.out("Name        : " + m["name"] + "\nVersion     : " + m["version"] + "\n")
    sh.out("Description : " + m["desc"] + "\n")
    sh.out("Depends On  : " + (" ".join(m["depends"]) or "None") + "\n")
    if "reason" in m:
        sh.out("Reason      : " + ("Installed as a dependency" if m["reason"] == "dep" else "Explicitly installed") + "\n")
        sh.out("Required By : " + (" ".join(requirers(sh.vfs, m["name"])) or "None") + "\n")
    n = 0
    for p, size, s in m["files"]:
        n += size
    sh.out("Size        : " + str(n) + " chars in " + str(len(m["files"])) + " files\n")


def altered(sh, m):
    bad = 0
    for p, size, s in m["files"]:
        node = sh.vfs.get(p)
        why = None
        if node is None or node.is_dir:
            why = "missing"
        else:
            t = Sum()
            n = 0
            for piece in dpieces(node.data):
                t.add(piece)
                n += len(piece)
            if n != size:
                why = "size changed"
            elif t.hex() != s:
                why = "modified"
        if why:
            bad += 1
            sh.out(m["name"] + ": " + p + " (" + why + ")\n")
    return bad


def query(sh, mods, args):
    vfs = sh.vfs
    if "o" in mods:
        if not args:
            sh.err("pacman: no path given")
            return 1
        st = 0
        for a in args:
            p = sh.resolve(a)
            o = owner(vfs, p)
            if o is None:
                sh.err("error: No package owns " + a)
                st = 1
            else:
                sh.out(p + " is owned by " + o + " " + db_read(vfs, o)["version"] + "\n")
        return st
    if "p" in mods:
        if not args:
            sh.err("pacman: no file given")
            return 1
        from A84PS import scan          # (only -Qp reads a package file)
        meta = scan(vfs, sh.resolve(args[0]))
        info(sh, meta)
        for p, size, s in meta["files"]:
            sh.out(p + "\n")
        return 0
    names = args
    if not names:
        names = db_names(vfs)
        if not names and ("i" in mods or "l" in mods or "k" in mods):
            return 0
    st = 0
    for n in names:
        m = db_read(vfs, n)
        if m is not None and (("e" in mods and m["reason"] == "dep") or ("d" in mods and m["reason"] != "dep")
                              or ("t" in mods and requirers(vfs, n))):
            continue
        if m is None:
            sh.err("error: package '" + n + "' was not found")
            st = 1
        elif "i" in mods:
            info(sh, m)
        elif "l" in mods:
            for p, size, s in m["files"]:
                sh.out(n + " " + p + "\n")
        elif "k" in mods:
            bad = altered(sh, m)
            sh.out(n + ": " + str(len(m["files"])) + " total files, " + str(bad) + " altered files\n")
            if bad:
                st = 1
        else:
            sh.out(n + " " + m["version"] + "\n")
    return st


def search(sh, mod, mods, rest):
    pb = mod("A84PB")
    newest = pb.newest
    if "l" in mods:
        for r in sorted([r[0] + " " + r[1] for r in pb.repo(sh.vfs)]):
            sh.out(r + "\n")
        return 0
    if not rest:
        sh.err("error: no targets specified")
        return 1
    st = 0
    if "i" in mods:
        for t in rest:
            b = newest(sh.vfs, t)
            if b is None:
                sh.err("error: package '" + t + "' was not found")
                st = 1
            else:
                sh.out("Name        : " + t + "\nVersion     : " + b[0] + "\nDescription : " + b[3]
                       + "\nDepends On  : " + (" ".join(b[2]) or "None") + "\nRepository  : "
                       + (b[1].split(":")[1] if b[1][:4] == "mod:" else ("net" if b[1][:4] == "net:" else "local")) + "\n")
        return st
    w = rest[0].lower()
    for r in sorted([r[0] + " " + r[1] + "\n    " + r[4] + "\n" for r in pb.repo(sh.vfs) if w in r[0] or w in r[4].lower()]):
        sh.out(r)
    return 0


def clean(sh, mod, everything):
    # the cache is the repository: -Sc drops every package file except the installed
    # versions, -Scc drops them all
    vfs = sh.vfs
    n = 0
    chars = 0
    if vfs.isdir(REPO):
        for f in list(vfs.listdir(REPO)):
            if not f.endswith(".ar84"):
                continue
            k = f.rfind("-")
            if not everything and k > 0 and ok_name(f[:k]):
                m = db_read(vfs, f[:k], False)
                if m is not None and m["version"] == f[k + 1:-5]:
                    continue
            p = REPO + "/" + f
            chars += sh.fsize(p)
            vfs.remove(p)
            n += 1
            sh.out("removed " + f + "\n")
    if vfs.isfile(SYNCDB):
        pb = mod("A84PB")
        flash = pb.flash_used(vfs)
        vfs.remove(SYNCDB)
        if flash:
            pb.sync(vfs, True)              # (the index is what remembers that there are flash repositories)
    sh.out("cache cleaned: " + str(n) + " packages, " + str(chars) + " chars\n")
    return 0
