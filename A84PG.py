# A84PG: downloading and installing what pacman has chosen (Arch84 module, lazily loaded by A84PX). A part of its
# own: when it runs, the planner (A84PB) has left, and most of the memory goes to the network code, then to the installer.
import gc
import sys
from A84KN import together
from A84PX import drop_net, mod, net


def show(sh, meta, old):
    for n in meta["notes"]:
        sh.err("warning: " + n)
    if old is None:
        sh.out("installed " + meta["name"] + " " + meta["version"] + " ("
               + str(len(meta["files"])) + " files)\n")
    elif old == meta["version"]:
        sh.out("reinstalled " + meta["name"] + " " + old + "\n")
    else:
        sh.out("upgraded " + meta["name"] + " " + old + " -> " + meta["version"] + "\n")


def installer():
    if getattr(gc, "mem_free", int)() > 40000:
        sys.modules.pop("A84PS", None)      # (the planner's copy: the merged program has it too)
    together("A84B6", 22000, "A84PS", "A84PI")


def keep_in_lists(vfs, meta):
    # the package's files go into calculator lists (A84BL, its database entry already did): the heap
    # keeps only a reference to each, and the text is read back when something reads the file
    for p, size, s in meta["files"]:
        vfs.externalize(p)


def shipped(sh, file):
    # the package file from the program that came with this build, checked against the index -> its path, or None
    from A84PM import REPO, Sum, slot
    from A84PD import mkdirs, remote_rows
    vfs = sh.vfs
    name = "A84K" + slot(file)
    if len(name) == 4:
        return None
    gc.collect()
    try:
        m = __import__(name)
        text = m.P[file]
    except (ImportError, KeyError, AttributeError, MemoryError):
        return None
    finally:
        sys.modules.pop(name, None)
    m = None
    s = Sum()
    n = 0
    for t in text:
        s.add(t)
        n += len(t)
    for r in remote_rows(vfs):
        if r[2] == file and r[3] == n and r[4] == s.hex():
            break
    else:
        return None
    mkdirs(vfs, REPO, [])
    path = REPO + "/" + file
    w = None
    if vfs.store is not None:
        from A84BM import BlobWriter
        w = BlobWriter(vfs)
    vfs.write(path, "")
    for t in text:
        w.feed(t) if w else vfs.append(path, t)
    if w:
        vfs.put(path, w.finish())
        vfs.ext = True
    return path


def lighten():
    # What is done by now makes room for the installer: pacman loads all of this again the next time (unload_pacman).
    # Desktop Python keeps its modules, and so what is in them
    if getattr(sys.implementation, "name", "") != "cpython":
        for m in ("A84PX", __name__):
            m = sys.modules.get(m)
            for n in ("refresh", "uninstall", "which", "agreed", "net", "drop_net", "take_lock", "shipped"):
                if hasattr(m, n):
                    delattr(m, n)


def install(sh, files, asdep, down):
    vfs = sh.vfs
    try:
        # download first, while the network code is loaded, then drop it: the installer needs the room
        paths = []
        for f in files:
            if f[:4] == "net:":
                gc.collect()
                paths.append(shipped(sh, f[4:]) or (sys.modules.get("A84PN") or net()).fetch(sh, f[4:]))
            else:
                paths.append(f)
        if down:
            drop_net()
        lighten()
        gc.collect()
        # the block is held while the installer compiles, so that one is left to write files with
        sh.k.hold_spare()
        try:
            installer()
            put = mod("A84PI").install
        except MemoryError:
            sh.k.release_spare()
            installer()
            put = mod("A84PI").install
        sh.k.release_spare()
        for k in range(len(files)):
            gc.collect()
            meta, old = put(vfs, paths[k], "dep" if files[k] in asdep else None)
            keep_in_lists(vfs, meta)
            if files[k][:4] == "net:":
                vfs.remove(paths[k])            # the mirror has it again: no cached copy needed
            show(sh, meta, old)
    finally:
        gc.collect()
