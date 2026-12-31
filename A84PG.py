# A84PG: downloading and installing what pacman has chosen (Arch84 module, lazily loaded by A84PX). A part of its
# own: when it runs, the planner (A84PB) has left, and most of the memory goes to the network code, then to the installer.
import gc
import sys
from A84KN import together


KEPT = 0o444        # the mode of a downloaded package file whose installation failed (one that the user put there stays)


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
    # the package file from the program that came with this build, -> its path, or None (its own checksum is
    # looked at when it is installed)
    from A84PM import REPO, slot
    from A84PD import mkdirs
    vfs = sh.vfs
    name = "A84K" + slot(file)
    if len(name) == 4:
        return None
    w = None
    if vfs.store is not None:
        from A84BM import BlobWriter    # (before the text is in memory: together they were the tightest moment)
        w = BlobWriter(vfs)
    gc.collect()
    try:
        m = __import__(name)
        text = m.P[file]
    except (ImportError, KeyError, AttributeError):
        return None
    finally:
        sys.modules.pop(name, None)
    m = None
    mkdirs(vfs, REPO, [])
    path = REPO + "/" + file
    try:
        vfs.write(path, "")
        for t in text:
            w.feed(t) if w else vfs.append(path, t)
        if w:
            vfs.put(path, w.finish())
            vfs.ext = True
    except BaseException:
        drop(vfs, path)             # (half a file would be taken for the package the next time)
        raise
    return path


def full(e):
    # what to add to the message when the Archive is full; a download is not kept then: it takes the room that the next try needs
    return "\nMake room (rm, pacman -Sc), then reboot: only a restart frees it" if "No space left" in str(e) else ""


def drop(vfs, path):
    if vfs.isfile(path):
        vfs.remove(path)


def install(sh, files, asdep, down):
    from A84PX import drop_net, lighten, mod, net
    vfs = sh.vfs
    paths = []
    came = []           # copies of what came with Arch84: they cost 1.2 KB of memory for 485 characters, so they never stay
    try:
        # download first, while the network code is loaded, then drop it: the installer needs the room
        held = None
        try:
            for f in files:
                if f[:4] == "net:":
                    gc.collect()
                    p = shipped(sh, f[4:])
                    if p:
                        came.append(p)
                    else:
                        n = sys.modules.get("A84PN") or net()
                        if not held and n.A84NT.hold(sh):
                            held = n.A84NT
                        p = n.fetch(sh, f[4:])
                    paths.append(p)
                else:
                    paths.append(f)
        finally:
            if held:
                held.release()
        if down:
            drop_net()
        lighten("refresh agreed net drop_net take_lock shipped remote_rows index_data shipped_index", __name__)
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
            sh.k.spin("Installing " + files[k].split("/")[-1].split(":")[-1].replace(".ar84", ""))
            why = "dep" if files[k] in asdep else None
            try:
                meta, old = put(vfs, paths[k], why, paths[k] in came)
            except Exception as e:
                # undone, and everything is loaded: once more, without what the first try left on the stack
                if "alloc" not in str(e):
                    raise
                e = None
                gc.collect()
                meta, old = put(vfs, paths[k], why, paths[k] in came)
            keep_in_lists(vfs, meta)
            if files[k][:4] == "net:" or vfs.isfile(paths[k]) and vfs._file(paths[k]).m == KEPT:
                vfs.remove(paths[k])            # the mirror has it again: no cached copy needed
            sh.k.stop_spin()
            show(sh, meta, old)
            sh.flush_out()
    except Exception as e:
        if not full(e):
            raise
        for k in range(len(paths)):
            if files[k][:4] == "net:":
                drop(vfs, paths[k])
        raise type(e)(str(e) + full(e))
    finally:
        for k in range(len(paths)):
            if paths[k] in came:
                drop(vfs, paths[k])
            elif files[k][:4] == "net:" and vfs.isfile(paths[k]):
                vfs._file(paths[k]).m = KEPT        # it took minutes: kept for the next try, which removes it
        gc.collect()
