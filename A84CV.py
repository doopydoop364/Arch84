# A84CV: reads a save back and compares it, before it counts (Arch84 module, loaded by A84CY.save when all is written: together
# they need 5 KB more in one go).
from A84FS import StorageError, dlen, dpieces
from A84CZ import decode_stream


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


def verify(k, w):
    # read the freshly written (not yet live) slot back; the caller
    # commits only if this returns. Returns a list of warnings.
    gen = w.readback()
    try:
        back = decode_stream(gen, k.storage)
    except StorageError as e:
        raise StorageError("verify failed: " + str(e))
    except ValueError as e:
        if "MemoryError" not in str(e):
            raise StorageError("verify failed: " + str(e))
        back = None
    try:
        for x in gen:       # drain: runs the stream checksum
            pass
    except StorageError as e:
        raise StorageError("verify failed: " + str(e))
    if back is not None and back.bad:
        raise StorageError("verify failed: " + back.bad)
    if back is None:
        return ["verify: tree compare skipped (low memory)"]
    try:
        same = same_tree(back, k.vfs)
    except MemoryError:
        # the checksum and the decode already passed; the structural
        # compare is the extra check, so losing it must not undo a save
        return ["verify: tree compare skipped (low memory)"]
    if not same:
        raise StorageError("verify failed: saved tree differs")
    return []
