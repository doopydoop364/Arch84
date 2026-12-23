# A84UA: who may do what (Arch84 module). Loaded when there are users (/etc/passwd, see A84US) and the one at the
# keyboard is not root: A84FS asks here before it reads or changes something.
from A84FS import VFSError, usual


def allow(vfs, path, node, bit):
    # bit: 4 read, 2 write, 1 pass through. The folders on the way must let through
    at = vfs.root
    p = ""
    for part in [""] + path.split("/")[1:-1]:
        if part:
            p += "/" + part
            at = at.children.get(part)
            if at is None or not at.is_dir:
                break
        if not one(vfs, p or "/", at, 1):
            return False
    return one(vfs, path, node, bit)


def one(vfs, path, node, bit):
    m = usual(path, node.is_dir) if node.m is None else node.m
    return (m >> 6 if m // 4096 == vfs.uid else m) & bit


def owner(path, node):
    return (usual(path, node.is_dir) if node.m is None else node.m) // 4096


def may(vfs, path, node, name, last):
    # before `name` in the folder `node` is created, removed or (last) written to
    vfs.own = None
    child = node.children.get(name)
    if last and child is not None:
        if not allow(vfs, path, child, 2):
            raise VFSError("Permission denied")
        return
    d = path.rstrip("/")
    d = d[:d.rfind("/")] or "/"
    if not allow(vfs, d, node, 2):
        raise VFSError("Permission denied")
    if child is None:
        if usual(path, False) // 4096 != vfs.uid:
            vfs.own = vfs.uid * 4096            # (A84FS.stamp) what somebody makes belongs to them
    elif usual(d, True) & 512 and vfs.uid not in (owner(path, child), owner(d, node)):
        raise VFSError("Operation not permitted")


def look(vfs, path, node):          # (last: A84FS.whole looks for it)
    if not allow(vfs, path, node, 4):
        raise VFSError("Permission denied")
