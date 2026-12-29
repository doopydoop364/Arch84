# A84D2: snapshots, time travel for files (Arch84 module, lazily loaded; docs/BIG_PLAN.md, B10). A save writes the whole tree anew, and the text of
# larger files lies in lists that never change (A84BL). So a snapshot is a copy of the saved tree, and its lists are not used again (A84BL.kept).
#   VIX        [8487, number, minutes since 2020, automatic?, ...] of all, written last: what is not in it is not there
#   VMnn, Vnn0iii   the tree, as A84 and S0iii (A84ST)      VDnn  [8487, characters, text]      VUnnkk  [8487, numbers of the lists it needs]
# (swap, A84VM, has V and four digits: other names)
from A84FS import HOME, StorageError, TI, VFSError, dpieces, mono_s
from A84CD import BUSY, COMMANDS
from A84ST import ListStore, pack5, unpack5
from A84BL import Ids, kept, shrink, used_ids

MAGIC = 8487
INDEX = "VIX"
MOST = 32
AUTO = 5                # so many of those that pacman makes stay
SPARE = 40000           # bytes of the Archive that must stay free, for the next saves (as A84BM.LEAVE)


def two(n):
    return ("0" + str(n))[-2:]


def entries(st):
    # [(number, minutes, automatic?)], in the order they were made
    e = st._recall(INDEX)
    if e is None:
        return []
    e = [int(x) for x in e]
    if e[0] != MAGIC or len(e) % 3 != 1:
        raise StorageError("the list of snapshots is damaged: fsck -r")
    return [tuple(e[i:i + 3]) for i in range(1, len(e), 3)]


def write_index(st, es):
    out = [MAGIC + 0.5]
    for e in es:
        out.extend([x + 0.5 for x in e])
    st._put(INDEX, out)
    st.kept = None


def needs(st, n):
    # the numbers of the lists that snapshot n needs (10000 and more: archives), None: damaged
    out = Ids()
    for k in range(100):
        u = st._recall("VU" + two(n) + two(k))
        if u is None or int(u[0]) != MAGIC:
            return None
        for x in u[1:]:
            out.add(int(x))
        if len(u) < 100:
            break
    return out


def ids(st):
    # those of all snapshots (A84BL.kept). A damaged one counts as gone, and load() refuses it: else nobody could save
    out = Ids()
    try:
        for e in entries(st):
            for i in needs(st, e[0]) or ():
                out.add(i)
    except StorageError:
        pass
    return out


def used(vfs):
    from A84AI import read_index
    out = used_ids(vfs)
    try:
        for e in read_index(vfs):
            out.add(10000 + e["id"])
    except (ValueError, VFSError):
        pass
    return out


def place(st, n):
    return ListStore(st.put, st.get, st.kind, "VM" + two(n), "V" + two(n))


def text_of(st, n):
    e = st._recall("VD" + two(n))
    if e is None or int(e[0]) != MAGIC:
        return ""
    return str(bytes(unpack5(e, 2)[:int(e[1])]), "utf8")


def busy(sh):
    if sh.k.vfs._tx is not None:
        raise StorageError("packages are being changed")


def create(sh, text, auto=0):
    # -> its number
    k = sh.k
    v = k.vfs
    st = v.store
    busy(sh)
    if st is None or not able(st):
        raise StorageError("snapshots need the flash build of Arch84")
    if not k.sync_ok:
        raise StorageError("this session cannot be saved")
    if v.dirty or st._meta() is None:
        k.sync()
    m = st._meta()
    if m[1] != 2:
        raise StorageError("old save: sync -f first")
    u = used(v)                         # (now: a job can change files while the rest is written)
    es = entries(st)
    if auto:
        old = [e[0] for e in es if e[2]]
        while old and (len(old) >= AUTO or len(es) >= MOST):
            delete(sh, old.pop(0))
            es = entries(st)
    if len(es) >= MOST:
        raise StorageError("too many snapshots, delete some")
    size = 1200 * m[3] + SPARE
    for i in u:
        size += 7
    if st.kind != "memory" and TI.archive_free() < size:
        raise StorageError("not enough room in the Archive (a restart can free some)")
    has = [e[0] for e in es]
    n = 1 + max([0] + has)
    if n > 99:
        n = min([i for i in range(1, 100) if i not in has])
    try:
        write(k, st, n, m, u, text)
        write_index(st, es + [(n, 0 if v.clk is None else (v.clk + mono_s()) // 60, auto)])
    except (StorageError, MemoryError):
        wipe(st, n)
        raise
    return n


def write(k, st, n, m, u, text):
    to = place(st, n)
    for i in range(m[3]):
        b = st._recall(st.bname(m[2], i))
        if b is None:
            raise StorageError("block " + str(i) + " missing")
        to._put(to.bname(0, i), b)
        k.tick()
    to._put(to.meta, [x + 0.5 for x in m[:2] + [0] + m[3:]])
    for b in to.read()[1]:              # (its sum is compared at the end)
        pass
    i = 0
    e = [MAGIC + 0.5]
    for x in u:
        e.append(x + 0.5)
        if len(e) == 100:               # (a full one says that another follows)
            to._put("VU" + two(n) + two(i), e)
            e = [MAGIC + 0.5]
            i += 1
    to._put("VU" + two(n) + two(i), e)
    b = " ".join(text.split()).encode()
    if len(b) > 400:
        from A84CZ import utf8_cut      # (no character cut in two)
        b = b[:400]
        b = b[:utf8_cut(b) or 400]
    size = len(b)
    to._put("VD" + two(n), pack5(b + bytes(-size % 5), (MAGIC + 0.5, size + 0.5)))


def able(st):
    return st.kind == "memory" or hasattr(TI, "archive_free")


def wipe(st, n):
    # its own lists; -> were there any?
    any = False
    for name in ("VM", "VD"):
        any = away(st, name + two(n)) or any
    for p, d in (("VU" + two(n), 2), ("V" + two(n) + "0", 3)):
        i = 0
        while away(st, p + ("00" + str(i))[-d:]):
            any = True
            i += 1
    return any


def delete(sh, n):
    st = sh.k.vfs.store
    busy(sh)
    was = needs(st, n) or ()
    try:
        write_index(st, [e for e in entries(st) if e[0] != n])      # (first: from now on it is not there)
    except StorageError as e:
        if "full" in str(e):
            wipe(st, n)                 # (this needs no room, and the next start cleans up)
            raise StorageError("archive full: exit, start Arch84 again, and delete it once more")
        raise
    wipe(st, n)
    now = used(sh.k.vfs)
    keep = kept(st)
    written = getattr(sh.k.vfs, "blob_busy", None)
    saved = getattr(st, "blob_saved", None) or ()
    for i in was:
        if i in now or i in saved or i in keep:
            continue
        if i < 10000:
            if shrink(st, i) and written:
                written.discard(i)
        else:
            q = ListStore(st.put, st.get, st.kind, "A84Q", "Q")
            j = 0
            while away(st, q.bname(i - 10000, j)):
                j += 1


def away(st, name):
    # -> was it there?
    if st._recall(name) is None:
        return False
    if st.kind == "memory":
        st.d.pop(name)
    else:
        TI.del_list(name)
    return True


def tidy(st, repair):
    # for fsck: what a cut in create or delete left behind -> the numbers
    has = []
    out = []
    try:
        has = [e[0] for e in entries(st)]
    except StorageError:
        out.append(0)
        if repair:
            away(st, INDEX)
            st.kept = None
    for n in range(1, 100):
        if n in has:
            continue
        if repair:
            if wipe(st, n):
                out.append(n)
        else:
            for name in ("V" + two(n) + "0000", "VM" + two(n), "VD" + two(n), "VU" + two(n) + "00"):
                if st._recall(name) is not None:
                    out.append(n)
                    break
    return out


def auto(sh, text):
    # before pacman changes something; without one it goes on all the same
    k = sh.k
    st = k.vfs.store
    if not k.sync_ok or not (getattr(st, "auto_snap", False) or getattr(st, "kind", "memory") != "memory" and able(st)):
        return                          # (auto_snap: a test wants them)
    k.spin("Making a snapshot")
    try:
        n = create(sh, text, 1)
        k.stop_spin()
        sh.out("snapshot " + str(n) + " made: snapshot restore " + str(n) + " undoes this\n")
    except (StorageError, VFSError, MemoryError) as e:
        k.stop_spin()
        sh.err("warning: no snapshot: " + (str(e) or "out of memory"))


def load(sh, n):
    # the tree of snapshot n
    st = sh.k.vfs.store
    if n not in [e[0] for e in entries(st)]:
        raise StorageError("no snapshot " + str(n))
    from A84CZ import decode_stream
    bad = "snapshot " + str(n) + " is damaged"
    has = needs(st, n)
    got = place(st, n).read()
    if got is None or has is None:
        raise StorageError(bad)
    try:
        v = decode_stream(got[1], st)
    except ValueError as e:
        raise StorageError(bad + ": " + str(e))
    for i in used_ids(v):
        if i not in has:
            raise StorageError(bad)
    return v


def same(a, b):
    # two files
    if a.m != b.m or a.is_dir != b.is_dir:
        return False
    x = getattr(a.data, "ids", None)
    if x is not None and x == getattr(b.data, "ids", None):
        return True
    return "".join(dpieces(a.data)) == "".join(dpieces(b.data))


def compare(sh, old, new, path=""):
    # yields (sign, path) of what is different in the directory `new`
    for n in sorted(set(old.children) | set(new.children)):
        p = path + "/" + n
        if p in ("/tmp", "/run", "/proc", "/dev"):
            continue
        a = old.children.get(n)
        b = new.children.get(n)
        if a is None or b is None or a.is_dir != b.is_dir:
            if a is not None:
                yield "-", p + ("/" if a.is_dir else "")
            if b is not None:
                yield "+", p + ("/" if b.is_dir else "")
        elif a.is_dir:
            for x in compare(sh, a, b, p):
                yield x
        elif not same(a, b):
            yield "c", p
        sh.poll()


def mine(v, old):
    # the lists of `old` are in use from now on (blob_busy also knows those that the next save empties: it must stay)
    b = getattr(v, "blob_busy", None)
    if b is not None:
        for i in used_ids(old):
            b.add(i)


def restore(sh, n, names):
    v = sh.k.vfs
    busy(sh)
    if "pacman" in BUSY:
        raise StorageError("pacman is working")
    old = load(sh, n)
    if not names:
        if old.bad is not None:
            raise StorageError("damaged: " + old.bad)
        m = create(sh, "before going back to " + str(n))
        for d in ("/tmp", "/run"):
            d = old.get(d)
            if d is not None and d.is_dir:
                d.children.clear()
        v.root = old.root
        v.ext = v.ext or old.ext
        mine(v, old)
        v.dirty = True
        sh.k.sync()
        if not v.isdir(sh.cwd):
            sh.cwd = HOME if v.isdir(HOME) else "/"
        sh.out("Back at snapshot " + str(n) + ". What was there before is snapshot " + str(m) + ".\n")
        return
    for name in names:
        p = sh.resolve(name)
        node = old.get(p)
        if node is None or p == "/":
            raise StorageError(name + ": not in snapshot " + str(n))
        parent, last = v._parent(p)
        v._record(parent, last)
        parent.children[last] = node
        v.ext = v.ext or old.ext
        mine(v, old)
        v.dirty = True
        sh.out("restored " + p + "\n")


USAGE = "usage: snapshot [list | create [TEXT] | diff N | show N FILE | restore N [FILE...] | delete N...]"


def cmd_snapshot(sh, args):
    op = args[0] if args else "list"
    st = sh.k.vfs.store
    if sh.vfs.uid:
        sh.err("snapshot: you must be root")
        return 1
    try:
        if op == "list" and len(args) < 2:
            JR = sh.helper("A84JR")
            es = entries(st)
            for n, t, auto in es:
                sh.out(("  " + str(n))[-3:] + "  " + (JR.stamp(sh, t * 60) if t else "-") + "  " + text_of(st, n) + "\n")
            if not es:
                sh.out("no snapshots yet: snapshot create\n")
            return
        if op == "create":
            sh.out("snapshot " + str(create(sh, " ".join(args[1:]))) + "\n")
            return
        ns = [int(a) for a in (args[1:] if op == "delete" else args[1:2])]
        if not ns:
            raise ValueError
        if op == "delete":
            for n in ns:
                if n not in [e[0] for e in entries(st)]:
                    raise StorageError("no snapshot " + str(n))
                delete(sh, n)
        elif op == "diff" and len(args) == 2:
            for c, p in compare(sh, load(sh, ns[0]).root, sh.vfs.root):
                sh.out(c + " " + p + "\n")
        elif op == "show" and len(args) == 3:
            node = load(sh, ns[0]).get(sh.resolve(args[2]))
            if node is None or node.is_dir:
                raise StorageError(args[2] + ": no such file in snapshot " + str(ns[0]))
            for t in dpieces(node.data):
                sh.out(t)
        elif op == "restore":
            if hasattr(sh.term, "job") and len(args) < 3:
                raise StorageError("not in the background")
            restore(sh, ns[0], args[2:])
        else:
            raise ValueError
    except ValueError:
        sh.err(USAGE)
        return 2
    except (StorageError, VFSError) as e:
        sh.err("snapshot: " + str(e))
        return 1


COMMANDS["snapshot"] = cmd_snapshot
