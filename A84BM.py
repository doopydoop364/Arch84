# A84BM: the writing half of A84BL (Arch84 module, loaded only while files are moved into lists, then
# dropped again): allocation of list numbers and writing the lists. See A84BL for the layout and rules.
from A84FS import TI, StorageError, VFSError, dchunks, dlen, dpieces
from A84ST import pack5
from A84CZ import utf8_cut
from A84BL import MAGIC, PER, MAXID, Ext, Ids, kept, lname, used_ids

LEAVE = 40000            # bytes of the Archive that the text of files leaves free: a save, and deleting, need room too
HELD = 16000             # when it is full: so much text of all files together stays in memory, which such a save has room for
GROW = 13000             # so many characters of all growing files together wait there
TAIL = 1940              # so many characters at the end of a growing file wait in memory: four lists


def saved_ids(store):
    return Ids(getattr(store, "blob_saved", None), kept(store))


def free_id(st, busy, i):
    # the first usable list number >= i: not in use, and not a foreign list that happens to be called that
    while True:
        i = busy.after(i)
        if i > MAXID:
            break
        try:
            e = st._recall(lname(i))
        except StorageError:
            i += 1
            continue
        if e is None or (len(e) >= 3 and int(e[0]) == MAGIC
                         and int(e[1]) == i and 0 <= int(e[2]) <= PER):
            return i
        i += 1
    raise VFSError("No space left on device")


def write_list(st, busy, ids, buf, n, i, leave):
    # the first n bytes of buf; those up to the next multiple of 5 are set to 0
    if st.kind != "memory" and hasattr(TI, "archive_free") and TI.archive_free() < leave:
        raise VFSError("No space left on device")
    i = free_id(st, busy, i)
    size = n
    while size % 5:
        buf[size] = 0
        size += 1
    st._put(lname(i), pack5(buf, (MAGIC + 0.5, i + 0.5, n + 0.5), size))
    busy.add(i)
    ids.append(i)
    if st.progress is not None:
        st.progress()
    return i + 1


class BlobWriter:
    # Incremental file writer: package extraction can feed each + record without
    # assembling the whole file in the Python heap.
    leave = LEAVE

    def __init__(self, vfs):
        self.st = vfs.store
        if self.st is None:
            raise VFSError("no list storage")
        self.busy = getattr(vfs, "blob_busy", None)
        if self.busy is None:
            self.busy = Ids(used_ids(vfs), saved_ids(self.st))
            vfs.blob_busy = self.busy
        self.ids = []
        self.n = 0
        self.nxt = 0
        self.buf = bytearray(PER)       # one block, filled and written again and again: copies of it cost 2 KB at the
        self.fill = 0                   # moment when an installation has the least memory
        self.ext = Ext(self.st, self.ids, 0)

    def feed(self, text):
        self.n += len(text)
        text = memoryview(text.encode())
        buf = self.buf
        fill = self.fill
        at = 0
        while at < len(text):
            n = min(PER - fill, len(text) - at)
            buf[fill:fill + n] = text[at:at + n]
            fill += n
            at += n
            if fill == PER:
                cut = utf8_cut(buf) or PER
                rest = bytes(buf[cut:])         # (the start of a character, 3 bytes at most)
                self.nxt = write_list(self.st, self.busy, self.ids, buf, cut, self.nxt, self.leave)
                fill = len(rest)
                buf[:fill] = rest
        self.fill = fill

    def finish(self):
        if self.fill:
            self.nxt = write_list(self.st, self.busy, self.ids, self.buf, self.fill, self.nxt, self.leave)
            self.fill = 0
        self.ext.n = self.n
        return self.ext


def grow(vfs, d, text):
    # a file's data d with text added, for Arch84 in flash (A84FS.HOLD): only the end stays in memory, the rest goes to the
    # Archive. A new Ext each time: a copy of the file, or an undo, can still have the old one. None: the Archive is full
    out = Ext(vfs.store, [], 0)
    old = getattr(d, "ids", None)
    if old is None:
        d = dpieces(d)
    else:
        out.ids = list(old)
        out.n = d.n - len(d.tail)
        d = [d.tail]
    try:
        if old is not None and len(d[0]) + len(text) < TAIL:
            out.tail = d[0] + text
        else:
            w = BlobWriter(vfs)
            w.ids = out.ids
            for p in d:
                w.feed(p)
            w.feed(text)
            out.tail = str(bytes(memoryview(w.buf)[:w.fill]), "utf8")
            out.n += w.n - len(out.tail)
    except (StorageError, VFSError):
        return None
    out.n += len(out.tail)
    vfs.ext = True
    return out


def held(vfs):
    # so many characters of files are in memory, and would have to go into a save
    n = 0
    stack = [vfs.root]
    while stack:
        node = stack.pop()
        if node.is_dir:
            stack.extend(node.children.values())
        else:
            d = node.data
            n += dlen(d) if getattr(d, "ids", None) is None else len(getattr(d, "tail", ""))
    return n


def settle(vfs):
    # before a save: it writes down list numbers, so nothing may be left in memory
    at = 0
    vfs.growing = []
    stack = [vfs.root]
    while stack:
        node = stack.pop()
        if node.is_dir:
            stack.extend(node.children.values())
        elif getattr(node.data, "tail", ""):
            try:
                at = finish(vfs, node, at, 8000)    # (it is little, and this is what the room is kept for)
            except (StorageError, VFSError):
                if held(vfs) + node.data.n > HELD:
                    raise StorageError("archive full: delete something, or exit and start Arch84 again to free old saves")
                node.data = dchunks(node.data.pieces())     # (the save may still fit)


def finish(vfs, node, at=0, leave=LEAVE):
    # the end of a growing file goes to the Archive too -> where to look for the next free number
    d = node.data
    if getattr(d, "tail", ""):
        w = BlobWriter(vfs)
        w.nxt = at
        w.leave = leave
        w.ids = ids = list(d.ids)
        w.feed(d.tail)
        w.finish()
        node.data = Ext(d.store, ids, d.n)
        at = w.nxt
    return at


def turn(vfs, node):
    # node grows now. All ends together may take GROW characters (those of 25 files took 50 KB); the longest goes first:
    # one that has just begun would make a list with a few bytes in it
    g = [x for x in getattr(vfs, "growing", ()) if x is not node and getattr(x.data, "tail", "")]
    n = sum([len(x.data.tail) for x in g])
    try:
        while n > GROW:
            x = max(g, key=lambda x: len(x.data.tail))
            size = len(x.data.tail)
            finish(vfs, x)
            g.remove(x)
            n -= size
    except (StorageError, VFSError):
        if held(vfs) > HELD:
            raise VFSError("No space left on device")
    g.append(node)
    vfs.growing = g


def make(vfs, pieces):
    # writes the text (an iterable of str pieces) into lists -> Ext, or None when that is not possible
    # (no store, lists full, memory): the file then simply stays in the heap
    st = vfs.store
    if st is None:
        return None
    try:
        writer = BlobWriter(vfs)
        for p in pieces:
            writer.feed(p)
        return writer.finish()
    except (StorageError, VFSError, MemoryError, ValueError):
        return None


def externalize(vfs, path, node):
    # VFS.externalize, once it is known that the file is worth moving
    parent, name = vfs._parent(path)
    vfs._record(parent, name)
    e = make(vfs, dpieces(node.data))
    if e is None:
        return False
    if vfs._tx is not None:
        vfs._tx.add_blob(e)
    node.data = e
    vfs.ext = True
    vfs.dirty = True
    return True
