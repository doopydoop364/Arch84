# A84PR: removing packages, and the files an upgrade leaves behind, for pacman (Arch84 module,
# lazily loaded). No output here: A84PX prints.
import A84TR        # (remove() needs it: loaded here, before the lists of files are in memory)
from A84FS import dpieces
from A84PM import PkgError, Sum, split_dep
from A84PD import db_read, db_remove, requirers


def edited(vfs, p, was):
    # the user's own version of a settings file: its sum, or None when p is not one (programs
    # are always replaced), is gone, or is still what the package installed (sum `was`)
    if p[:5] != "/etc/" and p[:6] != "/home/" or not vfs.isfile(p):
        return None
    s = Sum()
    for piece in dpieces(vfs._file(p).data):
        s.add(piece)
    s = s.hex()
    return None if s == was else s


def retire(vfs, p, was, notes):
    # a package's file goes away; an edited settings file stays as p.pacsave
    if notes is not None and edited(vfs, p, was) is not None:
        vfs.put(p + ".pacsave", vfs._file(p).data)      # (the text itself is shared, not copied)
        notes.append(p + " saved as " + p + ".pacsave")
    vfs.remove(p)


def deepest_first(dirs):
    out = list(dirs)
    out.sort(key=len)
    out.reverse()
    return out


def removal_set(sh, names, mods):
    # {name: meta} of everything `pacman -R[s]` would remove; raises if something
    # that stays still needs one of them (c: that goes too, dd: never mind)
    vfs = sh.vfs
    out = {}
    for n in names:
        m = db_read(vfs, n)
        if m is None:
            from A84YS import change
            if change(sh, "R", names):
                return {}
            raise PkgError("target not found: " + n)
        out[n] = m
    if "c" in mods:
        todo = list(out)
        while todo:
            for n in requirers(vfs, todo.pop(), out):
                out[n] = db_read(vfs, n)
                todo.append(n)
    if "s" in mods:
        more = True
        while more:
            more = False
            for n in list(out.keys()):
                for d in out[n]["depends"]:
                    dn = split_dep(d)[0]
                    if dn in out:
                        continue
                    m = db_read(vfs, dn)
                    if m is not None and m["reason"] == "dep" and not requirers(vfs, dn, out):
                        out[dn] = m
                        more = True
    for n in () if "dd" in mods else out:
        need = requirers(vfs, n, out)
        if need:
            raise PkgError(n + " is required by " + " ".join(need))
    return out


def remove_order(metas):
    # dependents first
    left = list(metas.keys())
    left.sort()
    order = []
    while left:
        for n in left:
            blocked = False
            for o in left:
                if o != n:
                    for d in metas[o]["depends"]:
                        if split_dep(d)[0] == n:
                            blocked = True
            if not blocked:
                order.append(n)
                left.remove(n)
                break
        else:
            order += left           # a dependency cycle: any order will do
            break
    return order


def remove(vfs, name, save=True, meta=None):
    # meta: its database entry, if the caller has it (two of them take 4 KB when a package has many files)
    if meta is None:
        meta = db_read(vfs, name)
    if meta is None:
        raise PkgError("target not found: " + name)
    meta["notes"] = []
    tx = vfs.begin_transaction()
    try:
        for p, size, s in meta["files"]:
            if vfs.isfile(p):
                retire(vfs, p, s, meta["notes"] if save else None)
        for d in deepest_first(meta["dirs"]):
            if vfs.isdir(d) and vfs.listdir(d) == []:
                vfs.remove(d)
        db_remove(vfs, name)
        tx.commit()
    except Exception as e:
        tx.rollback()
        raise PkgError(str(e) + " (rolled back)")
    return meta
