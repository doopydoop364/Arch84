# A84KN: kernel (Arch84 module 4/11). Re-exports A84PE (parser, line editor).

from A84FS import (DEFAULT_DIRS, HOME, PROFILE, StorageError, VERSION, VFS,
    VFSError, ms_since, now_ms, whole)
from A84CZ import decode_stream


# --------------------------------------------------------------- kernel

HIST_MAX = 40


# systemd-style progress frames: a 3-asterisk window sliding through 6 cells
# (the tag is 8 chars wide, like "[  OK  ]")
SPIN = ("*     ", "**    ", "***   ", " ***  ", "  *** ", "   ***", "    **",
        "     *")
SPIN_MS = 90


def need_bytes(msg):
    # " (needed N B)" from "...allocating N bytes", or ""
    i = msg.find("allocating ")
    if i < 0:
        return ""
    j = msg.find(" bytes", i)
    if j < 0:
        return ""
    return " (needed " + msg[i + 11:j] + " B)"


def together(prog, need, *mods):
    # finding a program takes seconds: with the bundles on the calculator (tools/bundle.py) `prog`
    # holds all of mods. Tried only with `need` bytes free (a failed try scatters the heap);
    # without it, or when it does not fit after all, they are loaded one by one as they are used.
    import sys
    import gc
    if "A84B1" not in sys.modules:
        return
    for m in mods:
        if m in sys.modules:
            return
    gc.collect()
    if hasattr(gc, "mem_free") and gc.mem_free() < need:
        return
    try:
        __import__(prog)
    except (ImportError, MemoryError):
        for m in mods:
            sys.modules.pop(m, None)
        gc.collect()
    sys.modules.pop(prog, None)         # known by the names of its modules only


def codec():
    # the writing half of the codec (A84CY) is only needed while saving: loaded then, not at boot
    return whole("A84CY", "same_tree")


def fs_stream(vfs, stats=None):
    return codec().fs_stream(vfs, stats)


def same_tree(a, b):
    return codec().same_tree(a, b)


def unload_codec():
    # on the calculator the compressor does not stay resident between saves (desktop Python
    # keeps it: reloading would only slow the tests)
    import sys
    if getattr(sys.implementation, "name", "") != "cpython":
        sys.modules.pop("A84CY", None)
        sys.modules.pop("A84SW", None)


SPARE = 3072    # contiguous block held back for sync/df (see hold_spare)


class Kernel:
    def __init__(self, storage, log=None):
        self.spare = None
        self.reclaim = None   # called to free loaded command modules when a save runs out of memory
        self.hold_spare()       # first thing: the heap is still unfragmented
        self.storage = storage
        self.log = log      # called with each boot line as its step finishes
        self.spin_msg = None
        self.spin_i = 0
        self.spin_t = None
        storage.progress = self.tick     # the storage reports each list it reads/writes
        self.vfs = None     # built by boot(): loading must not hold a spare default tree
        self.env = {"USER": "evo", "HOME": HOME, "PATH": "/usr/local/bin:/usr/bin:/bin",
                    "SHELL": "/bin/ash"}
        self.aliases = {}
        self.history = []
        self.sync_ok = True
        self.t0 = now_ms()
        self.boot_msgs = []
        self.boot()

    def hold_spare(self):
        # The calculator heap fragments: after file work there can be 30 KB
        # free but no hole over ~1 KB, and the writer needs contiguous
        # buffers. One block is reserved at boot and handed back right
        # before a save so those buffers land in it.
        if self.spare is None:
            try:
                self.spare = bytearray(SPARE)
            except MemoryError:
                self.spare = None

    def release_spare(self):
        self.spare = None
        import gc
        gc.collect()

    def spin(self, msg):
        # a task is running: "[*     ] msg", the asterisks slide as work is
        # reported through tick(), until say() (or stop_spin) ends it
        self.spin_msg = msg
        self.spin_i = 0
        self.spin_t = now_ms()
        self.show_spin()

    def pend(self, msg):
        self.spin(msg)

    def show_spin(self):
        if self.log is not None and self.spin_msg is not None:
            self.log("[" + SPIN[self.spin_i] + "] " + self.spin_msg + "\n", True)

    def tick(self):
        # called after every unit of real work (a list read/written, a frame
        # compressed); advances the animation at most every SPIN_MS
        if self.spin_msg is None:
            return
        d = ms_since(self.spin_t)
        if d is not None and d < SPIN_MS:
            return
        self.spin_t = now_ms()
        self.spin_i = (self.spin_i + 1) % len(SPIN)
        self.show_spin()

    def stop_spin(self):
        self.spin_msg = None

    def say(self, msg):
        self.spin_msg = None
        self.boot_msgs.append(msg)
        if self.log is not None:
            self.log(msg + "\n")

    def boot(self):
        ok = "[  OK  ] "
        bad = "[FAILED] "
        got = None
        migrated = False
        self.pend("Loading filesystem")
        got, err = self.load_fs()
        if err is not None and "out of memory" in err:
            # a load can fail only because of garbage / fragmentation at this
            # moment: collect and try once more before turning saving off
            import gc
            self.vfs = None
            gc.collect()
            got, err = self.load_fs()
        if err is not None:
            self.sync_ok = False
            self.say(bad + err)
            self.say("[ WARN ] Saving off (sync -f)")
        elif got is None:
            self.say(ok + "Created new filesystem")
        else:
            self.say(ok + "Restored fs (" + str(self.vfs.count()) + " nodes)")
            migrated = got == 1
        if self.vfs is None:
            self.vfs = VFS()
            self.vfs.reset_default()
        self.vfs.proc = self.procfs
        self.vfs.store = self.storage       # where files kept in lists (A84BL) live
        if self.vfs.ext:
            from A84BL import mark_saved
            mark_saved(self.vfs)            # the loaded tree is the saved one
        if migrated and self.sync_ok:
            self.say("[ FIX  ] Upgrading filesystem to v2")
        self.pend("Checking system files")
        n = self.fix_system_files()
        if n:
            self.say("[ FIX  ] Repaired " + str(n) + " system files")
        else:
            self.say(ok + "Checked system files")
        self.pend("Mounting VFS root")
        if self.vfs.isdir("/") and self.vfs.isdir(HOME):
            self.say(ok + "Mounted VFS root")
        else:
            self.say(bad + "Mounted VFS root: no /home/evo")
        self.pend("Loading history")
        self.load_history()
        self.say(ok + "Loaded history (" + str(len(self.history)) + ")")
        if migrated and self.sync_ok:
            self.vfs.dirty = True       # the next sync (or exit) writes v2

    def load_fs(self):
        # -> (storage version or None, error text or None); sets self.vfs
        try:
            got = self.storage.read()
        except StorageError as e:
            return None, "Load fs: " + str(e)
        except MemoryError:
            return None, "Load fs: out of memory"
        if got is None:
            return None, None
        try:
            if got[0] == 1:
                try:
                    from A84V1 import decode_fs     # old text format: rare, so not resident
                except MemoryError:
                    import sys
                    sys.modules.pop("A84V1", None)
                    raise
                self.vfs = decode_fs(b"".join(got[1]).decode())
            else:
                self.vfs = decode_stream(got[1], self.storage)
        except (ValueError, StorageError, MemoryError) as e:
            if "MemoryError" in repr(e) or isinstance(e, MemoryError):
                return None, "Load fs: out of memory" + need_bytes(repr(e))
            return None, "Corrupt fs: " + str(e)
        return got[0], None

    def procfs(self, path):
        # the generated /proc and /dev files (A84PF, loaded on demand); None if unavailable
        try:
            import A84PF
        except (ImportError, MemoryError):
            import sys
            sys.modules.pop("A84PF", None)
            return None
        return A84PF.node(self, path)

    def fix_system_files(self):
        # recreate missing system dirs/files; returns how many were repaired
        v = self.vfs
        n = 0
        for d in DEFAULT_DIRS:
            if not v.exists(d):
                v.mkdir(d)
                n += 1
        if not v.isfile("/etc/hostname"):
            v.write("/etc/hostname", "arch84\n")
            n += 1
        if not v.isfile("/etc/profile"):
            v.write("/etc/profile", PROFILE)
            n += 1
        if not v.isfile("/etc/version") or v.read("/etc/version") != VERSION + "\n":
            v.write("/etc/version", VERSION + "\n")
        return n

    def hostname(self):
        try:
            h = self.vfs.read("/etc/hostname").strip()
        except VFSError:
            h = ""
        if h == "":
            h = self.env.get("HOSTNAME", "arch84")
        return h

    def hist_file(self):
        return self.env.get("HISTFILE", self.env.get("HOME", HOME) + "/.ash_history")

    def hist_max(self):
        # $HISTSIZE (1..500), else the built-in default
        try:
            n = int(self.env.get("HISTSIZE", ""))
        except ValueError:
            return HIST_MAX
        if n < 1 or n > 500:
            return HIST_MAX
        return n

    def load_history(self):
        hf = self.hist_file()
        if self.vfs.isfile(hf):
            for line in self.vfs.read(hf).split("\n"):
                if line != "":
                    self.history.append(line)
            self.history = self.history[-self.hist_max():]

    def add_history(self, line):
        if line.strip() == "":
            return
        if self.history and self.history[-1] == line:
            return
        self.history.append(line)
        m = self.hist_max()
        if len(self.history) > m:
            self.history = self.history[-m:]

    def save_history(self):
        # writes ~/.ash_history only if it changed (so it does not dirty the fs)
        hf = self.hist_file()
        if not self.vfs.isdir(hf[:hf.rfind("/")] or "/"):
            return
        data = "\n".join(self.history) + "\n"
        if not self.vfs.isfile(hf) or self.vfs.read(hf) != data:
            self.vfs.write(hf, data)

    def verify(self, w):
        # read the freshly written (not yet live) slot back; the caller
        # commits only if this returns. Returns a list of warnings.
        gen = w.readback()
        try:
            back = decode_stream(gen, self.storage)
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
        if back is None:
            return ["verify: tree compare skipped (low memory)"]
        try:
            same = same_tree(back, self.vfs)
        except MemoryError:
            # the checksum and the decode already passed; the structural
            # compare is the extra check, so losing it must not undo a save
            return ["verify: tree compare skipped (low memory)"]
        if not same:
            raise StorageError("verify failed: saved tree differs")
        return []

    def sync(self, force=False):
        if not self.sync_ok and not force:
            raise StorageError("sync disabled: storage did not load cleanly "
                               "(sync -f to overwrite)")
        self.save_history()
        stats = [0, 0]
        self.release_spare()
        try:
            try:
                return self.sync_run(stats)
            except StorageError as e:
                if not str(e).startswith("out of memory"):
                    raise
            # A first attempt can fail only because the heap was full of
            # garbage / fragmented at that moment (the same save then works a
            # moment later). The inactive slot is simply rewritten.
            import gc
            if self.reclaim is not None:
                self.reclaim()
            gc.collect()
            stats[0] = 0
            stats[1] = 0
            unload_codec()
            return self.sync_run(stats, False)
        finally:
            self.hold_spare()
            unload_codec()

    def sync_run(self, stats, first=True):
        try:
            if first:
                together("A84B5", 40000, "A84CY", "A84SW")
            w = self.storage.writer()
            for fr in fs_stream(self.vfs, stats):
                w.feed(fr)
                self.tick()
            w.finish()
            self.tick()
            warnings = self.verify(w)
            nblocks, more = w.commit()
        except MemoryError:
            raise StorageError("out of memory (nothing was changed)")
        self.vfs.dirty = False
        self.sync_ok = True
        if self.vfs.ext:
            from A84BL import mark_saved
            mark_saved(self.vfs)            # numbers the new save uses may not be reused before the next one
        return stats[0], stats[1], nblocks, warnings + more
