# A84ST: block storage in calculator lists (Arch84 module 3/10)
#
# Stores a byte stream (the frames from A84CZ) in lists. Each element holds
# 5 bytes = 40 bits, stored as v + 0.5: measured on the calculator, plain
# integers above ~2^29 sometimes come back exactly 1 too low, while half
# values were exact in ~18,000 samples up to 46 bits. 99 data elements per
# list (a list holds at most 100; element 0 is the magic).
#
# Two slots (S0xxx / S1xxx). A save writes the INACTIVE slot, reads it back
# and verifies it, and only then writes the meta list `A84`, so any failure
# leaves the previous save live. Lists whose first element is not our magic
# are never overwritten. Only this module touches store_list/recall_list.
#
# meta list (all v+0.5): [magic, version, slot, nblocks, nbytes, checksum]
# version 2 = this format; version 1 = the old 2-chars-per-element text
# format, still READ here so existing saves migrate (the first sync after
# loading one writes version 2).
from A84FS import TI, StorageError, whole

STORE_MAGIC = 8484
STORE_VER = 2
BLOCK_ELEMS = 100        # TI lists hold at most 100 elements
DATA_ELEMS = BLOCK_ELEMS - 1
META_NAME = "A84"
ELEM_BYTES = 5
MAXNBLOCKS = 999


def adler(a, b, data):
    for c in data:
        a = (a + c) % 65521
        b = (b + a) % 65521
    return a, b


BLOCK = "block" if hasattr(TI, "archive_free") else "list"      # what files are kept in: records in the Archive, or lists of TI

if hasattr(TI, "adler"):        # Arch84 in flash has the same in C
    adler = TI.adler


def pack5(bs, head=(), size=0):
    # bytes (length a multiple of 5; only the first `size` of them, if given) -> list of 40-bit values + 0.5.
    # Built from two 20-bit halves with float arithmetic (exact below 2^46):
    # a 40-bit int is a big integer on a 32-bit MicroPython, and the old
    # shift/multiply loop allocated dozens of them per element.
    # head: numbers that go in front (one list of the right size: growing one needs a second block)
    n = len(head)
    size = size or len(bs)
    out = [0.5] * (n + size // ELEM_BYTES)
    out[:n] = head
    for i in range(0, size, ELEM_BYTES):
        hi = (bs[i] << 12) | (bs[i + 1] << 4) | (bs[i + 2] >> 4)
        lo = ((bs[i + 2] & 15) << 16) | (bs[i + 3] << 8) | bs[i + 4]
        out[n] = hi * 1048576.0 + lo + 0.5
        n += 1
    return out


def unpack5(nums, start=0, out=None):
    # presized output; the 40-bit value is split with float arithmetic into
    # two 20-bit small ints (no big-integer temporaries, see pack5)
    # start: the first element to read; out: a buffer to use again (large enough), instead of a new one
    if out is None:
        out = bytearray((len(nums) - start) * ELEM_BYTES)
    i = 0
    for k in range(start, len(nums)):
        x = nums[k]
        if x < 0 or x >= 1099511627776.0:
            raise StorageError("element out of range")
        hi = int(x * 9.5367431640625e-07)       # x / 2^20, exact
        lo = int(x - hi * 1048576.0)
        out[i] = hi >> 12
        out[i + 1] = (hi >> 4) & 255
        out[i + 2] = ((hi & 15) << 4) | (lo >> 16)
        out[i + 3] = (lo >> 8) & 255
        out[i + 4] = lo & 255
        i += ELEM_BYTES
    return out


def block_name(slot, idx, prefix="S"):
    return prefix + str(slot) + ("000" + str(idx))[-3:]


# ---- version 1 (old) helpers, read only

class ListStore:
    # put(name, list) / get(name) -> list are the only calculator calls
    def __init__(self, put, get, kind, meta=META_NAME, prefix="S"):
        # meta/prefix name the lists: other values give a scratch store that
        # cannot touch the real filesystem (used by the on-device checks)
        self.put = put
        self.get = get
        self.kind = kind
        self.meta = meta
        self.prefix = prefix
        self.progress = None     # set by the kernel: called after each list read/written

    def bname(self, slot, idx):
        return block_name(slot, idx, self.prefix)

    def _put(self, name, elems):
        try:
            self.put(name, elems)
        except StorageError:
            raise
        except Exception as e:
            if "archive full" in str(e):        # (Arch84 in flash: its loader can free the space of old saves)
                raise StorageError("archive full: exit and start Arch84 again to free old saves")
            raise StorageError("store_list failed: " + repr(e))

    def _recall(self, name):
        try:
            v = self.get(name)
        except MemoryError:
            raise         # not "no such list": callers report out of memory, never damage
        except Exception as e:
            if str(e) in ("locked", "damaged"):     # (encrypted, and not to be opened: it is there)
                raise StorageError(BLOCK + " " + name + " is " + str(e))
            return None   # a missing list raises on some firmwares
        if v is None:
            return None
        if type(v) is not list:
            v = list(v)
        if len(v) == 0:
            return None
        return v

    def _meta(self):
        m = self._recall(self.meta)
        if m is None:
            return None
        if len(m) != 6 or int(m[0]) != STORE_MAGIC:
            raise StorageError(BLOCK + " " + self.meta + " is not ours")
        return [int(x) for x in m]

    def writer(self):
        return whole("A84SW", "Writer").Writer(self)    # only saving needs it: not kept at idle

    def _stream(self, slot, nblocks, nbytes, cs):
        a = 1
        b = 0
        got = 0
        for i in range(nblocks):
            blk = self._recall(self.bname(slot, i))
            if blk is None or int(blk[0]) != STORE_MAGIC:
                raise StorageError("block " + str(i) + " missing/bad")
            data = unpack5(blk, 1)
            if len(data) > nbytes - got:
                data = data[:nbytes - got]
            got += len(data)
            a, b = adler(a, b, data)
            if self.progress is not None:
                self.progress()
            yield data
        if got != nbytes:
            raise StorageError("length mismatch")
        if ((b << 16) | a) != cs:
            raise StorageError("checksum mismatch")

    def read(self):
        # None (nothing saved) or (version, iterable of bytes)
        m = self._meta()
        if m is None:
            return None
        if m[1] == 1:
            from A84V1 import read1
            return 1, read1(self, m)
        if m[1] != STORE_VER:
            raise StorageError("store version " + str(m[1]))
        if m[3] < 1 or m[3] > MAXNBLOCKS:
            raise StorageError("bad block count")
        return 2, self._stream(m[2], m[3], m[4], m[5])


def make_storage():
    if TI is not None and hasattr(TI, "store_list") and hasattr(TI, "recall_list"):
        return ListStore(TI.store_list, TI.recall_list, "ti-lists")
    from A84MS import MemStorage
    return MemStorage()
