# A84PV: makes the index of the local repository (Arch84 module, lazily loaded): all that a plain `pacman -Sy`
# needs after the download. A part of its own: with the planner (A84PB) it was the largest program of pacman.
import gc
import sys
import A84FS
from A84FS import VFSError
from A84PM import INDEXOF, REMOTEDB, REPO, SYNCDB, PkgError, esc, slot
from A84PD import mkdirs, remote_rows


def flash_used(vfs):
    if vfs.isfile(SYNCDB):
        for line in vfs.lines(SYNCDB):
            if "\tmod:" in line:
                return True
    return False


def first(vfs):
    # no index was ever downloaded, or the system is a newer one than then: the one that came with this build, whose
    # packages are here, too (no cable needed)
    name = "A84K" + slot("index2")
    try:
        if len(name) == 4:
            raise ImportError
        text = __import__(name).P["index2"]
        mkdirs(vfs, REMOTEDB[:REMOTEDB.rfind("/")], [])
        if vfs.store is None:
            vfs.write(REMOTEDB, "".join(text))
        else:                       # piece by piece: a second copy of it in one text was where the memory ran out
            from A84BM import BlobWriter
            w = BlobWriter(vfs)
            for t in text:
                w.feed(t)
            vfs.put(REMOTEDB, w.finish())
    except MemoryError:
        name = ""                   # (the next pacman tries again)
    except (ImportError, KeyError):
        pass
    finally:
        w = text = t = None
        sys.modules.pop("A84K" + slot("index2"), None)
        gc.collect()
    if name and vfs.isfile(REMOTEDB):
        vfs.write(INDEXOF, A84FS.BUILD)


def sync(vfs, look=False):
    # rescans the local repository, re-reads the flash repositories and rewrites the
    # index -> (number of packages, number skipped)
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
