# A84FS: paths, VFS, old v1 text codec (Arch84 module 1/10)

VERSION = "0.0.9"
BUILD = ""          # the launcher fills it in
LEFT = ""           # and this: the parts that are not installed, each followed by its modules (A84YS, A84BO.leave)
FS_VERSION = 1
HOME = "/home/evo"
ERR = "\x01"   # prefix of error lines sent to the terminal (drawn red)
CLR = "\x03"   # inside a line: CLR + a colour letter (w g r y b d) colours the text that follows
BLK = "\x04"   # inside a line: one solid cell in the current colour (a "#" on text terminals)

# The calculator's keys, lists and drawing. ti_system and ti_draw are Python code on top of two built-in modules, and
# loading them takes 5 and 20 s (measured 2026-12-23); the built-in ones are there at once.
TI = TD = None
try:
    import ti_sys as _s

    class TI:
        get_key = _s.getKey
        store_list = _s.store_list
        recall_list = _s.recall_list
        disp_at = _s.disp_at
        disp_clr = _s.disp_clr
except (ImportError, AttributeError):
    try:
        import ti_system as TI
    except ImportError:
        TI = None
try:
    import ti_graphics as _g

    class TD:
        # as ti_draw: y counts from below the status bar, and a text's y is 13 above its top
        def set_color(r, g, b):
            _g.setColor((r, g, b))

        def fill_rect(x, y, w, h):
            _g.fillRect(x, y + 30, w, h)

        def draw_text(x, y, text):
            _g.drawString(text, x, y + 13)

        def draw_line(x, y, x2, y2):
            _g.drawLine(x, y + 30, x2, y2 + 30)
except ImportError:
    try:
        import ti_draw as TD
    except ImportError:
        TD = None
try:
    import time as _time
except ImportError:
    _time = None


def whole(name, last):
    # import a module that is only loaded now and then. MicroPython leaves one that ran out of memory
    # half-way in sys.modules, without its later names: load it again if `last` (its last name) is missing
    import sys
    m = sys.modules.get(name)
    if m is not None and not hasattr(m, last):
        del sys.modules[name]
    try:
        return __import__(name)
    except MemoryError:
        sys.modules.pop(name, None)
        raise


def mono_s():
    # whole seconds from a monotonic counter (calculator start), or None
    if _time is None:
        return None
    if hasattr(_time, "monotonic"):
        return int(_time.monotonic())
    n = now_ms()
    if n is None:
        return None
    return n // 1000


def same_start(m, put=False):
    # is the counter still the one that was at m when the date was set (put)? A restart begins it at 0 and clears the mark
    n = mono_s()
    if n is None:
        return False
    if hasattr(_time, "mark"):
        if put:
            _time.mark(m & 32767)
        if _time.mark() != m & 32767:
            return False
    return n >= m


def ms_since(t0):
    n = now_ms()
    if n is None or t0 is None:
        return None
    if hasattr(_time, "ticks_diff"):
        return _time.ticks_diff(n, t0)
    return n - t0


def now_ms():
    # milliseconds from the best clock available, or None if there is none
    if _time is None:
        return None
    if hasattr(_time, "ticks_ms"):
        return _time.ticks_ms()
    if hasattr(_time, "time"):
        return int(_time.time() * 1000)
    return None


# ---------------------------------------------------------------- paths

def normalize(path, cwd="/", home=HOME):
    if path == "":
        return cwd
    if path == "~" or path.startswith("~/"):
        path = home + path[1:]
    if not path.startswith("/"):
        if cwd == "/":
            path = "/" + path
        else:
            path = cwd + "/" + path
    parts = []
    for part in path.split("/"):
        if part == "" or part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    return "/" + "/".join(parts)


def basename(path):
    i = path.rfind("/")
    return path[i + 1:]


# ------------------------------------------------------------------ VFS

class VFSError(Exception):
    pass


# ---- file data
# A file's `data` is a str when it has <= BIGMIN chars, otherwise a list of
# str pieces of exactly SPLIT chars (the last one 1..SPLIT). The shape is
# canonical (equal text -> equal representation, so == works on data) and
# nothing on the load/save/copy/append/stream paths ever joins a big file into
# one string: the calculator heap fragments, and a single 5 KB string failed.
MAXNAME = 255   # bytes of UTF-8 per path component (the saved format's limit)
SPLIT = 512     # small, uniform pieces: they fit the holes a fragmented heap has
BIGMIN = 1024
HOLD = 4096 if hasattr(TI, "archive_free") else 0     # Arch84 in flash: larger files go to the Archive as they are written


def dnew(s):
    # canonical data for the text s
    if len(s) <= BIGMIN:
        return s
    out = []
    for i in range(0, len(s), SPLIT):
        out.append(s[i:i + SPLIT])
    return out


def dlen(d):
    if isinstance(d, str):
        return len(d)
    if not isinstance(d, list):
        return d.n                  # external data (A84BL.Ext): the characters kept in lists
    n = 0
    for p in d:
        n += len(p)
    return n


def dtext(d):
    # the whole text as one str (needs one contiguous block: avoid for big files)
    if isinstance(d, str):
        return d
    if not isinstance(d, list):
        return "".join(d.pieces())
    return "".join(d)


def dpieces(d):
    # the pieces, safe to iterate while the file is being appended to; for external data a
    # re-iterable that reads one list at a time
    if isinstance(d, str):
        if d == "":
            return []
        return [d]
    if not isinstance(d, list):
        return d.pieces()
    return list(d)


def dappend(d, s):
    if s == "":
        return d
    if not isinstance(d, str) and not isinstance(d, list):
        d = dchunks(d.pieces())     # external data being appended to: back into the heap
    if isinstance(d, str):
        if len(d) + len(s) <= BIGMIN:
            return d + s
        return dnew(d + s)
    last = d[-1]
    room = SPLIT - len(last)
    if room > 0:
        d[-1] = last + s[:room]
        s = s[room:]
    while s != "":
        d.append(s[:SPLIT])
        s = s[SPLIT:]
    return d


def dchunks(text_iter):
    # canonical data from an iterable of str pieces (any sizes), never
    # holding more than about one SPLIT plus the finished pieces
    out = []
    buf = ""
    total = 0
    for p in text_iter:
        total += len(p)
        buf += p
        while len(buf) >= SPLIT:
            out.append(buf[:SPLIT])
            buf = buf[SPLIT:]
    if total <= BIGMIN:
        return "".join(out) + buf
    if buf != "":
        out.append(buf)
    return out


def iter_lines(d):
    # lines without their newline; a missing final newline still gives a line
    # and a trailing newline gives no empty extra line. Works piece by piece.
    carry = ""
    for ch in dpieces(d):
        parts = (carry + ch).split("\n")
        carry = parts.pop()
        for p in parts:
            yield p
    if carry != "":
        yield carry


class Node:
    # Class-level defaults: an instance only stores what differs, so a file keeps one
    # attribute and a directory two (every node costs RAM on the calculator).
    is_dir = False
    data = ""
    children = None
    t = 0           # when it was last changed: minutes since 2020, 0: not known (the clock was not set)
    m = None        # mode + 4096 * user number, None: what is usual for its path (usual() below)

    def __init__(self, is_dir, data=""):
        if is_dir:
            self.is_dir = True
            self.children = {}
        if data != "":
            self.data = data


LINK = 4096 * 65535 + 0o777     # the mode of a link: a file whose text is the path it points to


def usual(path, is_dir):
    # mode and owner of what never got a chmod or chown
    if is_dir:
        m = 0o1777 if path == "/tmp" else 0o700 if path == "/root" else 0o755
    else:
        m = 0o755 if "/bin/" in path else 0o644
    return m + 4096 * (1000 if (path + "/").startswith(HOME + "/") or path[:5] == "/tmp/" else 0)


DEFAULT_DIRS = ["/bin", "/boot", "/dev", "/etc", "/home", "/home/evo",
                "/proc", "/root", "/run", "/tmp", "/usr", "/usr/bin",
                "/usr/lib", "/usr/share", "/var", "/var/cache",
                "/var/lib", "/var/log"]
# /dev and /proc stay empty until they become generated (never persisted
# content); the startup files below are seeded only on a brand-new filesystem
class VFS:
    store = None        # the list store that holds external file data (set by the kernel)
    ext = False         # some file's data is external (A84BL): saves must record it
    _tx = None
    bad = None          # what was wrong with the save, when it could be read all the same
    clk = None          # seconds since 2020 when the counter of mono_s was 0
    uid = 0             # who asks (A84US). Not 0: A84UA says what they may do
    own = None          # owner (* 4096) of what is being made, when it is not the usual one

    def __init__(self):
        self.root = Node(True)
        self.dirty = False
        self.proc = None        # provider of the generated /proc and /dev files (set by the kernel)

    def stamp(self, node):
        t = 0 if self.clk is None else (self.clk + mono_s()) // 60
        if t != node.t:
            node.t = t
        if self.own is not None:
            if node.m is None:
                node.m = self.own + (0o755 if node.is_dir else 0o644)
            self.own = None
        self.dirty = True

    # paths passed in must already be normalized and absolute

    def get(self, path, last=True):
        # the node, or None. last False: when it is a link the link itself (one on the way there is always followed)
        node = self.root
        for part in path.split("/"):
            if part == "":
                continue
            if node.m == LINK or not node.is_dir or part not in node.children:
                if node.m == LINK:
                    break
                if self.proc is not None and (path[:6] == "/proc/" or path[:5] == "/dev/"):
                    return self.proc(path)
                return None
            node = node.children[part]
        else:
            if node.m != LINK or not last:
                return node
        try:
            return self.get(self.real(path, last), last)
        except VFSError:
            return None                 # links in a circle

    def islink(self, path):
        node = self.get(path, False)
        return node is not None and node.m == LINK

    def real(self, path, last=True):
        from A84CG import real              # cold code (links), lives with cp, mv and rm
        return real(self, path, last)

    def exists(self, path):
        return self.get(path) is not None

    def isdir(self, path):
        node = self.get(path)
        return node is not None and node.is_dir

    def isfile(self, path):
        node = self.get(path)
        return node is not None and not node.is_dir

    def _parent(self, path, last=False):
        # (directory node, name). last: a link of that name stands for what it points to
        parts = [p for p in path.split("/") if p != ""]
        if not parts:
            raise VFSError("Invalid argument")
        if len(parts) > 1 and (parts[0] == "proc" or parts[0] == "dev"):
            raise VFSError("Read-only file system")      # generated, never stored
        node = self.root
        for part in parts[:-1]:
            if part not in node.children:
                raise VFSError("No such file or directory")
            node = node.children[part]
            if not node.is_dir:
                if node.m == LINK:
                    return self._parent(self.real(path, last), last)
                raise VFSError("Not a directory")
        name = parts[-1]
        if last and name in node.children and node.children[name].m == LINK:
            return self._parent(self.real(path))
        if len(name) > 63 and len(name.encode()) > MAXNAME:
            # the saved format limits a name to 255 UTF-8 bytes; accepting a
            # longer one made every later sync fail
            raise VFSError("File name too long")
        if self.uid:
            whole("A84UA", "look").may(self, path, node, name, last)
        return node, name

    def begin_transaction(self, limit=600):
        from A84TR import Transaction
        return Transaction(self, limit)

    def _record(self, parent, name):
        if self._tx is not None:
            self._tx.record(parent, name)

    def mkdir(self, path):
        if path == "/":
            raise VFSError("File exists")
        parent, name = self._parent(path)
        if name in parent.children:
            raise VFSError("File exists")
        self._record(parent, name)
        parent.children[name] = Node(True)
        self.stamp(parent.children[name])

    def touch(self, path):
        if path == "/dev/null":
            return
        parent, name = self._parent(path, True)
        self._record(parent, name)
        if name not in parent.children:
            parent.children[name] = Node(False)
        self.stamp(parent.children[name])

    def write(self, path, data):
        if path == "/dev/null":
            return                      # the bit bucket
        parent, name = self._parent(path, True)
        node = parent.children.get(name)
        self._record(parent, name)
        old = node and node.data
        if node is None:
            node = parent.children[name] = Node(False, dnew(data))
        elif node.is_dir:
            raise VFSError("Is a directory")
        else:
            node.data = dnew(data)
        if HOLD and len(data) > HOLD and self._tx is None:
            if not self.externalize(path) and self.store is not None:
                from A84BM import HELD, held
                if held(self) > HELD:           # (the Archive is full: see append)
                    if old is None:
                        del parent.children[name]
                    else:
                        node.data = old
                    raise VFSError("No space left on device")
        self.stamp(node)

    def put(self, path, data):
        # replace a file's contents with data that is already canonical (dnew/dchunks)
        parent, name = self._parent(path, True)
        node = parent.children.get(name)
        self._record(parent, name)
        if node is None:
            node = parent.children[name] = Node(False, data)
        elif node.is_dir:
            raise VFSError("Is a directory")
        else:
            node.data = data
        self.stamp(node)

    def append(self, path, data):
        if path == "/dev/null":
            return
        if path[:6] == "/proc/" or path[:5] == "/dev/":
            raise VFSError("Read-only file system")
        node = self.get(path)
        if node is None:
            self.write(path, data)
        elif node.is_dir:
            raise VFSError("Is a directory")
        else:
            parent, name = self._parent(path, True)
            self._record(parent, name)
            d = node.data
            if HOLD and self._tx is None and self.store is not None and dlen(d) + len(data) > HOLD:
                from A84BM import HELD, grow, held, turn
                d = grow(self, d, data)
                if d is not None:
                    turn(self, node)
                    node.data = d
                    return self.stamp(node)
                d = node.data                                   # the Archive is full, and in memory they would take all of it
                if held(self) + (0 if getattr(d, "ids", None) is None else d.n) + len(data) > HELD:
                    raise VFSError("No space left on device")
            node.data = dappend(node.data, data)
            self.stamp(node)

    def _file(self, path):
        node = self.get(path)
        if node is None:
            raise VFSError("No such file or directory")
        if node.is_dir:
            raise VFSError("Is a directory")
        if self.uid:
            whole("A84UA", "look").look(self, path, node)
        return node

    def read(self, path):
        return dtext(self._file(path).data)

    def size(self, path):
        return dlen(self._file(path).data)

    def lines(self, path):
        # generator of lines; errors are raised now, not at the first next()
        return iter_lines(self._file(path).data)

    def externalize(self, path, minlen=200):
        # Moves the file's text into calculator lists (A84BL): the heap keeps a small reference and
        # reads the lists back piece by piece when the file is read. Small files stay (the tree
        # entry costs more than their text). False when nothing was moved.
        node = self.get(path)
        if node is None or node.is_dir or self.store is None:
            return False
        d = node.data
        if not isinstance(d, str) and not isinstance(d, list):
            return False
        if dlen(d) < minlen:
            return False
        from A84BM import externalize   # the writing half: only loaded while storing
        return externalize(self, path, node)

    def copyfile(self, src, dst):
        from A84CG import vfs_copyfile      # cold code (cp), lives with its command
        vfs_copyfile(self, src, dst)

    def listdir(self, path):
        node = self.get(path)
        if node is None:
            raise VFSError("No such file or directory")
        if not node.is_dir:
            raise VFSError("Not a directory")
        if self.uid:
            whole("A84UA", "look").look(self, path, node)
        names = list(node.children.keys())
        if self.proc is not None and (path == "/proc" or path == "/dev"):
            names = self.proc(path)
        names.sort()
        return names

    def remove(self, path):
        if path == "/":
            raise VFSError("Device or resource busy")
        parent, name = self._parent(path)
        node = parent.children.get(name)
        if node is None:
            raise VFSError("No such file or directory")
        if node.is_dir and node.children:
            raise VFSError("Directory not empty")
        self._record(parent, name)
        del parent.children[name]
        self.dirty = True

    def rename(self, src, dst):
        from A84CG import vfs_rename        # cold code (mv), lives with its command
        vfs_rename(self, src, dst)

    def reset_default(self):
        from A84BT import reset_default     # a new filesystem: only a first boot
        reset_default(self)

    def count(self):
        n = 0
        stack = [self.root]
        while stack:
            node = stack.pop()
            n += 1
            if node.is_dir:
                stack.extend(node.children.values())
        return n


# ------------------------------------------------------------- fs codec
# ------------------------------------------------------ storage backends

class StorageError(Exception):
    pass
