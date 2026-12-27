# A84PQ: pacman queries -Q[ilkopedt], -Sl -Ss -Si, cleaning the cache (library for pacman, lazily loaded).
import gc
import sys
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


def stay():
    # After a question the core of pacman stays while there is room, as other commands do (A84CD.evict): the next one is
    # 20 s faster. Here and not in A84PX, where it would cost every installation memory
    px = sys.modules.get("A84PX")
    if px is None or getattr(sys.implementation, "name", "") == "cpython":
        return
    leave = px.unload_pacman

    def unload():
        px.unload_pacman = leave
        for m in ("A84PB", "A84PV", "A84PQ", "A84YS"):
            sys.modules.pop(m, None)
        gc.collect()
        if getattr(gc, "mem_free", int)() < 26000:
            leave()
    px.unload_pacman = unload


def query(sh, mods, args):
    stay()
    vfs = sh.vfs
    if "o" in mods:
        if not args:
            sh.err("pacman: no path given")
            return 1
        st = 0
        for a in args:
            p = sh.resolve(a)
            o = owner(vfs, p)
            own = None
            if o is None and p[:9] == "/usr/bin/":
                import A84YS
                own = A84YS.having(p[9:])
            if own and A84YS.here(own):
                sh.out(p + " is owned by " + own + " " + A84YS.VERSION + "\n")
            elif o is None:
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
    if "s" in mods:
        import A84YS
        w = args[0].lower() if args else ""
        ms = [db_read(vfs, n) for n in db_names(vfs)]
        found = [m["name"] + " " + m["version"] + "\n    " + m["desc"] + "\n" for m in ms if w in m["name"] or w in m["desc"].lower()]
        found += [r[0] + " " + A84YS.VERSION + "\n    " + r[3] + "\n" for r in A84YS.rows() if A84YS.here(r[0]) and (w in r[0] or w in r[3].lower())]
        found.sort()
        for r in found:
            sh.out(r)
        return 0 if found else 1
    names = args
    if not names:
        names = db_names(vfs)
        if not mods:
            # everything, like the real one; -Qe -Qd -Qt -Qk are about what was installed on top of the system
            import A84YS
            names = sorted(names + [r[0] for r in A84YS.rows() if A84YS.here(r[0])])
        elif not names:
            return 0
    st = 0
    for n in names:
        m = db_read(vfs, n)
        if m is not None and (("e" in mods and m["reason"] == "dep") or ("d" in mods and m["reason"] != "dep")
                              or ("t" in mods and requirers(vfs, n))):
            continue
        if m is None or n == "arch84":
            import A84YS
            m = A84YS.find(n)
            if m is not None and A84YS.here(n):
                A84YS.show(sh, m, mods)
                continue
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
    ys = mod("A84YS")
    st = 0
    if "i" in mods:
        for t in rest:
            b = newest(sh.vfs, t)
            m = ys.find(t) if b is None else None
            if m:
                ys.show(sh, m, "i")
            elif b is None:
                sh.err("error: package '" + t + "' was not found")
                st = 1
            else:
                sh.out("Name        : " + t + "\nVersion     : " + b[0] + "\nDescription : " + b[3]
                       + "\nDepends On  : " + (" ".join(b[2]) or "None") + "\nRepository  : "
                       + (b[1].split(":")[1] if b[1][:4] == "mod:" else ("net" if b[1][:4] == "net:" else "local")) + "\n")
        return st
    w = rest[0].lower()
    st = 1          # nothing found
    for r in sorted([r[0] + " " + r[1] + "\n    " + r[4] + "\n" for r in pb.repo(sh.vfs) if w in r[0] or w in r[4].lower()]
                    + [r[0] + " " + ys.VERSION + (" [installed]" if ys.here(r[0]) else "") + "\n    " + r[3] + "\n" for r in ys.rows() if w in r[0] or w in r[3].lower()]):
        sh.out(r)
        st = 0
    return st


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
        pv = mod("A84PV")
        flash = pv.flash_used(vfs)
        vfs.remove(SYNCDB)
        if flash:
            pv.sync(vfs, True)              # (the index is what remembers that there are flash repositories)
    sh.out("cache cleaned: " + str(n) + " packages, " + str(chars) + " chars\n")
    return 0
