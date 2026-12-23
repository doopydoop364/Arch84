# A84CY: the writing half of the filesystem codec (Arch84 module, lazily loaded).
# A84CZ keeps what boot needs (decoding); only `sync`, `df` and the archive packer compress,
# so this module is imported then and not kept resident while idle.
# See A84CZ for the record stream format.
from A84FS import SPLIT, dlen, dpieces, whole
from A84CZ import CHUNK, FACTORY1_DIRS, VERSION_FILE, factory_vfs, walk
whole("A84CM", "make_frame")    # apart from this module: each half needs less memory to load
from A84CM import LZ_HASH, lz_compress, make_frame

FACTORY_VER = 1


def put_varint(buf, n):
    while n >= 128:
        buf.append((n & 127) | 128)
        n >>= 7
    buf.append(n)


class Out:
    def __init__(self, stats):
        self.buf = bytearray()
        self.stats = stats
        self.count = 0
        self.chunk = CHUNK      # raw bytes per frame (the archive packer uses smaller ones)

    def frames(self, final):
        buf = self.buf
        n = len(buf)
        off = 0
        out = []
        ch = self.chunk
        while n - off >= ch or (final and n - off > 0):
            take = n - off
            if take > ch:
                take = ch
            out.append(make_frame(bytes(buf[off:off + take]), self.stats))
            off += take
        if off:
            self.buf = buf[off:]
        return out


def rec_head(out, t, parent, name):
    nb = name.encode()
    out.buf.append(t)
    put_varint(out.buf, parent)
    put_varint(out.buf, len(nb))
    out.buf.extend(nb)
    out.count += 1


def slices(pieces):
    # <= SPLIT-char slices (never splits a UTF-8 character)
    for p in pieces:
        if len(p) <= SPLIT:
            yield p
        else:
            for i in range(0, len(p), SPLIT):
                yield p[i:i + SPLIT]


def rec_file(out, parent, name, data):
    # data is a str or a list of pieces (A84FS); it is encoded slice by slice,
    # never joined. The byte length precedes the data, so it is summed first.
    rec_head(out, 70, parent, name)
    pieces = dpieces(data)
    total = 0
    for sl in slices(pieces):
        total += len(sl.encode())
    put_varint(out.buf, total)
    for sl in slices(pieces):
        out.buf.extend(sl.encode())
        if len(out.buf) >= CHUNK:
            for fr in out.frames(False):
                yield fr


def fs_stream(vfs, stats=None):
    # generator of frames (bytes). stats, if given, becomes [raw, stored].
    fac = factory_vfs(FACTORY_VER)
    fidx = {"/": 0}
    for k in range(len(FACTORY1_DIRS)):
        fidx[FACTORY1_DIRS[k]] = k + 1
    nxt = len(FACTORY1_DIRS) + 1
    out = Out(stats)
    out.buf.extend(b"R2")
    out.buf.append(FACTORY_VER)
    stack = [("/", vfs.root, 0)]
    while stack:
        path, node, ix = stack.pop()
        fnode = fac.get(path)
        if fnode is not None and not fnode.is_dir:
            fnode = None
        if fnode is not None:
            fnames = list(fnode.children.keys())
            fnames.sort()
            for name in fnames:
                ac = node.children.get(name)
                if ac is None or ac.is_dir != fnode.children[name].is_dir:
                    rec_head(out, 88, ix, name)
        names = list(node.children.keys())
        names.sort()
        subs = []
        for name in names:
            ch = node.children[name]
            if path == "/":
                cpath = "/" + name
            else:
                cpath = path + "/" + name
            fc = None
            if fnode is not None:
                fc = fnode.children.get(name)
            if ch.is_dir:
                if fc is not None and fc.is_dir:
                    cix = fidx[cpath]
                else:
                    rec_head(out, 68, ix, name)
                    cix = nxt
                    nxt += 1
                subs.append((cpath, ch, cix))
            elif cpath == VERSION_FILE:
                pass
            elif fc is not None and not fc.is_dir and fc.data == ch.data:
                pass
            elif not isinstance(ch.data, str) and not isinstance(ch.data, list):
                # external data (A84BL): the list numbers, not the text
                rec_head(out, 66, ix, name)
                put_varint(out.buf, ch.data.n)
                put_varint(out.buf, len(ch.data.ids))
                for i in ch.data.ids:
                    put_varint(out.buf, i)
            elif isinstance(ch.data, str) and len(ch.data) <= 256:
                # small file (the common case): no generators, one encode
                rec_head(out, 70, ix, name)
                b = ch.data.encode()
                put_varint(out.buf, len(b))
                out.buf.extend(b)
            else:
                for fr in rec_file(out, ix, name, ch.data):
                    yield fr
            if len(out.buf) >= CHUNK:
                for fr in out.frames(False):
                    yield fr
        for k in range(len(subs) - 1, -1, -1):
            stack.append(subs[k])
    out.buf.append(69)
    put_varint(out.buf, out.count)
    write_meta(out.buf, vfs)
    for fr in out.frames(True):
        yield fr


def write_meta(buf, vfs):
    # see A84CZ.read_meta
    t = skip = 0
    first = True
    for n in walk(vfs):
        flags = (1 if n.t else 0) | (0 if n.m is None else 2)
        if not flags:
            skip += 1
            continue
        if first:
            buf.extend(b"M\x01")
            first = False
        put_varint(buf, skip)
        buf.append(flags)
        if flags & 1:
            d = n.t - t
            put_varint(buf, -2 * d - 1 if d < 0 else 2 * d)
            t = n.t
        if flags & 2:
            put_varint(buf, n.m)
        skip = 0
    if not first:
        buf.extend(b"\0\0")


def fs_measure(vfs):
    # (raw bytes, stored bytes) of what a sync would write
    stats = [0, 0]
    for fr in fs_stream(vfs, stats):
        pass
    return stats[0], stats[1]


def same_data(x, y):
    if isinstance(x, str) or isinstance(x, list):
        if not isinstance(y, str) and not isinstance(y, list):
            return False
        # the same text cut into other pieces is no difference (`sed -i` once left a short file as a list, and no
        # save was possible any more)
        return x == y or dlen(x) == dlen(y) and "".join(dpieces(x)) == "".join(dpieces(y))
    if isinstance(y, str) or isinstance(y, list):
        return False
    return x.ids == y.ids and x.n == y.n      # external data (A84BL)


def same_tree(a, b):
    # iterative structural equality of two VFS trees. Files are compared in
    # place; only directories are queued (a wide directory used to queue one
    # tuple per file, which is what ran out of memory at the end of a save).
    stack = [(a.root, b.root)]
    while stack:
        x, y = stack.pop()
        if not x.is_dir or not y.is_dir or x.t != y.t or x.m != y.m:
            return False
        xc = x.children
        yc = y.children
        if len(xc) != len(yc):
            return False
        for name in xc:
            if name not in yc:
                return False
            cx = xc[name]
            cy = yc[name]
            if cx.is_dir != cy.is_dir:
                return False
            if cx.is_dir:
                stack.append((cx, cy))
            elif cx.t != cy.t or cx.m != cy.m or not same_data(cx.data, cy.data):
                return False
    return True
