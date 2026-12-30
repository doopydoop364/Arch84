# A84BL: file data kept in calculator lists instead of the heap (Arch84 module, loaded on demand).
# This is the READING half (the Ext class, which stays resident once the filesystem holds such files);
# the code that allocates and writes lists is A84BM, loaded only while something is being stored.
#
# The filesystem tree lives in the Python heap, a few tens of KB. A file's text can instead sit in
# lists (user RAM, hundreds of KB, not the heap): the tree node then holds an Ext, a small object
# with the list numbers, and the text is read back one list at a time when the file is read.
#   list X<nnnn>: [8486, id, nbytes, data packed 5 bytes per element]   (all stored as v + 0.5)
# VFS.externalize(path) moves a file; writing to a file brings its text back into the heap (the old
# lists are simply no longer referenced). The saved filesystem records the list numbers (record
# type "B" in A84CY/A84CZ), not the text.
#
# A list number is only reused when the current tree does not use it AND the last SAVED tree
# did not either (mark_saved after every sync): a crash before the next sync reloads the old
# save, whose files must still find their text.
from A84FS import TI, StorageError, VFSError
from A84ST import unpack5

MAGIC = 8486
PER = 485               # bytes of text per list: 97 elements of 5 bytes after a 3 element header
MAXID = 9999
_buf = bytearray(PER)   # every block is unpacked here: new buffers for each left a full heap without a piece of 485 bytes


def lname(i):
    return "X" + ("0000" + str(i))[-4:]


class Pieces:
    # re-iterable view of an Ext's text pieces (a generator could only be read once)
    def __init__(self, ext):
        self.ext = ext

    def __iter__(self):
        return self.ext.read()


class Ext:
    tail = ""               # the end of a growing file, not in a list yet (A84BM.grow; settled before each save)

    def __init__(self, store, ids, n):
        self.store = store
        self.ids = ids          # list numbers, in order
        self.n = n              # characters in all

    def pieces(self):
        return Pieces(self)

    def read(self):
        st = self.store
        for i in self.ids:
            try:
                e = st._recall(lname(i))    # (a MemoryError is not swallowed: it must not look like a damaged file)
            except StorageError:
                e = None
            if e is None or len(e) < 3 or int(e[0]) != MAGIC or int(e[1]) != i:
                raise VFSError("Input/output error")
            try:
                n = int(e[2])
                raw = unpack5(e, 3, _buf if (len(e) - 3) * 5 <= PER else None)
                e = None
                raw = str(raw if n == len(raw) else raw[:n], "utf8")
            except (StorageError, ValueError):
                raise VFSError("Input/output error")
            yield raw
        if self.tail:
            yield self.tail


class Ids:
    # a set of list numbers, one bit for each: 1.3 KB. A set of 5000 takes 29 KB in one piece, and a save has several
    def __init__(self, *more):
        self.b = bytearray(1256)        # up to MAXID, and the archives of A84D2
        for m in more:
            for i in m or ():
                self.add(i)

    def add(self, i):
        self.b[i >> 3] |= 1 << (i & 7)

    def discard(self, i):
        self.b[i >> 3] &= 255 - (1 << (i & 7))

    def __contains__(self, i):
        return self.b[i >> 3] >> (i & 7) & 1 == 1

    def after(self, i):
        # the first number from i on that is not in it: eight at a time, else 260 files took minutes to save
        b = self.b
        n = len(b) * 8
        while i < n:
            c = b[i >> 3]
            if c == 255:
                i = (i | 7) + 1
            elif c >> (i & 7) & 1:
                i += 1
            else:
                break
        return i

    def __iter__(self):
        for k in range(len(self.b)):
            c = self.b[k]
            if c:
                for j in range(8):
                    if c >> j & 1:
                        yield k * 8 + j


def used_ids(vfs):
    # the list numbers the tree refers to
    out = Ids()
    stack = [vfs.root]
    while stack:
        n = stack.pop()
        if n.is_dir:
            stack.extend(n.children.values())
        elif not isinstance(n.data, str) and not isinstance(n.data, list):
            for i in n.data.ids:        # (duck typed: an Ext of an older copy of this module counts too)
                out.add(i)
    return out


def mark_saved(vfs):
    # the tree that was just saved (or loaded) is the one a restart will come back to
    st = vfs.store
    now = used_ids(vfs)
    if vfs._tx is None:             # (a rollback could still want the old ones)
        for s in (getattr(st, "blob_saved", None), getattr(vfs, "blob_busy", None)):
            for i in s or ():
                if i not in now:
                    shrink(st, i)
    st.blob_saved = now
    vfs.blob_busy = None            # recomputed by the next make(): numbers freed since are usable again


def kept(st):
    # the numbers of the lists that snapshots need (A84D2)
    k = getattr(st, "kept", None)
    if k is None:
        k = Ids()
        if st is None:
            return k
        if st._recall("VIX") is not None:
            from A84D2 import ids
            k = ids(st)
        st.kept = k
    return k


def shrink(st, i):
    # empties list i when it is ours. A full one takes 1.2 KB of the RAM the next start sizes the Python heap from.
    try:
        if i in kept(st):
            return False
        e = st._recall(lname(i))
        if e is None or len(e) < 4 or int(e[0]) != MAGIC or int(e[1]) != i:
            return False
        e = None
        try:
            st._put(lname(i), [MAGIC + 0.5, i + 0.5, 0.5])
        except StorageError:
            if st.kind != "ti-lists" or not hasattr(TI, "del_list"):
                raise
            TI.del_list(lname(i))       # (a full Archive: this needs no room, and the next cleaning frees it)
        return True
    except (StorageError, MemoryError):
        return False                # best effort: it stays reusable
