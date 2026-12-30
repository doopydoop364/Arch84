# A84FK: fsck - check the saved filesystem, the archive lists and the packages
# (Arch84 module, lazily loaded). Registers itself into COMMANDS.
#   fsck       report problems (exit status 1 if there are any): the saved copy, files kept in
#              lists, archives, packages
#   fsck -r    also repair what is safe: leftover archive and file lists, missing system files
from A84FS import DEFAULT_DIRS, StorageError, VFSError
from A84ST import BLOCK
from A84CD import COMMANDS, unload
from A84AI import read_index, store_for

DBDIR = "/var/lib/pacman/local"        # as in A84PM, which fsck must not load (memory)


def check_main(sh, out):
    st = sh.k.storage
    try:
        got = st.read()
        if got is None:
            out.append("filesystem: nothing saved yet")
            return 0
        n = 0
        for chunk in got[1]:
            n += len(chunk)
        out.append("filesystem: saved copy ok (" + str(n) + " bytes)")
        return 0
    except StorageError as e:
        out.append("filesystem: SAVED COPY DAMAGED: " + str(e))
        return 1
    except MemoryError:
        out.append("filesystem: not enough memory to verify the saved copy")
        return 0


def check_blobs(sh, out):
    # files whose text is kept in lists (A84BL): every list must be there and ours
    vfs = sh.vfs
    if not vfs.ext:
        return 0
    from A84BL import MAGIC, lname
    st = sh.k.storage
    nfiles = 0
    nlists = 0
    bad = 0
    stack = [("", vfs.root)]
    while stack:
        path, n = stack.pop()
        if n.is_dir:
            for name in n.children:
                stack.append((path + "/" + name, n.children[name]))
        elif not isinstance(n.data, str) and not isinstance(n.data, list):
            nfiles += 1
            for i in n.data.ids:
                nlists += 1
                try:
                    e = st._recall(lname(i))
                except StorageError:
                    e = None
                if e is None or len(e) < 3 or int(e[0]) != MAGIC or int(e[1]) != i or int(e[2]) > (len(e) - 3) * 5:
                    bad += 1
                    out.append("file " + path + ": DAMAGED (" + BLOCK + " " + lname(i) + " missing or changed)")
                    break
    if bad == 0:
        out.append("files in " + BLOCK + "s: ok (" + str(nfiles) + " files, " + str(nlists) + " " + BLOCK + "s)")
    return bad


def check_archives(sh, out, repair):
    from A84BL import kept
    bad = 0
    st = store_for(sh)
    ents = read_index(sh.vfs)
    known = {}
    for e in ents:
        known[e["id"]] = e
    for aid in range(10):
        first = st._recall(st.bname(aid, 0))
        e = known.get(aid)
        if e is not None:
            try:
                n = 0
                for chunk in st._stream(e["id"], e["blocks"], e["bytes"], e["sum"]):
                    n += len(chunk)
                out.append("archive " + e["name"] + ": ok (" + str(e["files"]) + " files)")
            except (StorageError, ValueError) as x:
                bad += 1
                out.append("archive " + e["name"] + ": DAMAGED: " + str(x))
        elif first is not None and len(first) > 1 and 10000 + aid not in kept(sh.vfs.store):
            bad += 1
            out.append(BLOCK + "s Q" + str(aid) + "xxx: leftover data of no archive")
            if repair:
                i = 0
                while st._recall(st.bname(aid, i)) is not None and i < 999:
                    st._put(st.bname(aid, i), [8484.5])
                    i += 1
                out.append("  cleared " + str(i) + " " + BLOCK + "s")
    return bad


def check_snapshots(sh, out, repair):
    st = sh.vfs.store
    if st is None or sh.vfs._tx is not None or not sh.k.sync_ok:
        return 0
    from A84D2 import tidy
    n = tidy(st, repair)
    if n:
        out.append("leftovers of snapshots: " + str(len(n)) + (" removed" if repair else ""))
    return 0 if repair else len(n)


def check_leftovers(sh, out, repair):
    # file lists neither the tree nor the last save uses (a session that ended without saving leaves them full)
    st = sh.vfs.store
    if st is None or sh.vfs._tx is not None or not sh.k.sync_ok:
        return 0                    # (a save that did not load may need any of them)
    from A84BL import Ids, MAGIC, kept, lname, shrink, used_ids
    keep = Ids(used_ids(sh.vfs), kept(st), getattr(st, "blob_saved", None), getattr(sh.vfs, "blob_busy", None))     # (busy: the next save empties them)
    n = miss = i = 0
    while miss < 16 and i < 9999:
        e = None
        if i not in keep:
            e = st._recall(lname(i))
            miss = miss + 1 if e is None else 0
        if e is not None and len(e) > 3 and int(e[0]) == MAGIC and int(e[1]) == i:
            e = None
            if not repair or shrink(st, i):
                n += 1
        i += 1
    if n:
        out.append("leftover file " + BLOCK + "s: " + str(n) + (" emptied, " if repair else ", ") + str(n * 6 // 5) + " KB"
                   + (" (free after the next start)" if repair else ""))
    return 0 if repair else n


def check_packages(sh, out, repair):
    bad = 0
    vfs = sh.vfs
    lock = "/var/lib/pacman/pacman.lock"
    if vfs.isfile(lock):
        # nothing else runs while fsck does, so a lock file is left over
        bad += 1
        out.append("stale pacman lock" + (" removed" if repair else ""))
        if repair:
            vfs.remove(lock)
            bad -= 1
    if not vfs.isdir(DBDIR):
        return 0
    names = vfs.listdir(DBDIR)
    missing = 0
    for n in names:
        base = DBDIR + "/" + n
        listing = False                 # inside the file list yet? (an older entry is a directory with a files file)
        if vfs.isdir(base):
            if not vfs.isfile(base + "/files"):
                bad += 1
                out.append("package " + n + ": database entry incomplete")
                continue
            lines = vfs.lines(base + "/files")
            listing = True
        elif vfs.isfile(base):
            lines = vfs.lines(base)
        else:
            continue
        seen = listing
        for line in lines:
            if line == "%files":
                listing = True
                seen = True
                continue
            if not listing:
                continue
            f = line.split("\t")
            if f[0] == "f" and len(f) == 4 and not vfs.isfile(f[1]):
                missing += 1
                out.append("package " + n + ": missing " + f[1])
        if not seen:
            bad += 1
            out.append("package " + n + ": database entry incomplete")
    out.append("packages: " + str(len(names)) + " installed, " + str(missing) + " files missing")
    return bad + missing


def check_system(sh, out, repair):
    vfs = sh.vfs
    miss = [d for d in DEFAULT_DIRS if not vfs.isdir(d)]
    for f in ("/etc/hostname", "/etc/profile"):
        if not vfs.isfile(f):
            miss.append(f)
    if not miss:
        out.append("system files: ok")
        return 0
    out.append("system files missing: " + " ".join(miss))
    if repair:
        from A84KN import boot_part
        out.append("  repaired " + str(boot_part().fix_system_files(sh.k)))
    return 1


def cmd_fsck(sh, args):
    try:
        return run(sh, args)
    finally:
        unload("fsck", "A84FK", "A84PD", "A84AI")


def run(sh, args):
    repair = "-r" in args
    for a in args:
        if a != "-r":
            sh.err("usage: fsck [-r]")
            return 2
    out = []
    bad = check_system(sh, out, repair)
    try:
        bad += check_main(sh, out)
        try:
            bad += check_blobs(sh, out)
        except MemoryError:
            out.append("files in " + BLOCK + "s: not enough memory to check them")
        bad += check_snapshots(sh, out, repair)     # (first: it may give lists free)
        bad += check_leftovers(sh, out, repair)
        bad += check_archives(sh, out, repair)
        bad += check_packages(sh, out, repair)
    except (VFSError, StorageError) as e:
        out.append("error: " + str(e))
        bad += 1
    try:
        import gc
        gc.collect()
        out.append("memory: " + str(gc.mem_free()) + " bytes free")
    except (ImportError, AttributeError):
        pass
    for line in out:
        sh.out(line + "\n")
    if bad:
        sh.out(str(bad) + " problem" + ("s" if bad != 1 else "") + (" remain\n" if repair else " found (fsck -r repairs what is safe)\n"))
        return 1
    sh.out("no problems found\n")
    return 0


COMMANDS["fsck"] = cmd_fsck
