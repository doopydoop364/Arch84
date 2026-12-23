# A84KN: kernel (Arch84 module 4/11). The boot itself is A84BT.

from A84FS import HOME, StorageError, VFSError, ms_since, now_ms, whole

HISTORY = HOME + "/.ash_history"


# --------------------------------------------------------------- kernel

HIST_MAX = 40


# systemd-style progress frames: a 3-asterisk window sliding through 6 cells
# (the tag is 8 chars wide, like "[  OK  ]")
SPIN = ("*     ", "**    ", "***   ", " ***  ", "  *** ", "   ***", "    **",
        "     *")
SPIN_MS = 90


def boot_part():
    # what only a boot needs: dropped after login (Shell.run)
    import A84BT
    return A84BT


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
    return whole("A84CY", "save")


def unload_codec():
    # on the calculator the compressor does not stay resident between saves (desktop Python
    # keeps it: reloading would only slow the tests)
    import sys
    if getattr(sys.implementation, "name", "") != "cpython":
        sys.modules.pop("A84CY", None)
        sys.modules.pop("A84CM", None)
        sys.modules.pop("A84SW", None)


# contiguous block held back for a save and for commands that do not fit (see hold_spare), and until then for the
# table of names (room_for_names)
SPARE = 5152
NAMES = 14 * 3      # length of the list of programs: the 6 of every boot and 8 more


def hist_name(st, i):
    return st.prefix + "HIS" + str(i)       # (a list name has 5 characters at most)


def store_lines(st, lines):
    # the newest lines, whole ones in each list: [8485, number of this save, bytes, text 5 bytes per number], + 0.5.
    # The first list with another number (or without one) ends the text.
    from A84ST import pack5         # (in a later boot bundle than this)
    parts = []
    size = 0
    for k in range(len(lines) - 1, -1, -1):
        b = (lines[k] + "\n").encode()
        if len(b) > 480:
            continue                # (does not fit into a list)
        if not parts or size + len(b) > 480:
            if len(parts) == 9:
                break
            parts.append([])
            size = 0
        parts[-1].insert(0, b)
        size += len(b)
    old = st._recall(hist_name(st, 0))
    n = (int(old[1]) + 1) % 100000 if old is not None and len(old) > 2 else 1
    for i in range(len(parts) + 1):
        b = b"".join(parts[len(parts) - 1 - i]) if i < len(parts) else b""
        st._put(hist_name(st, i), pack5(b + bytes(-len(b) % 5), (8485.5, n + 0.5, len(b) + 0.5)))


class Kernel:
    def __init__(self, storage, log=None):
        self.spare = None
        self.grown = False
        self.tried = 0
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
        self.hist_new = False       # different from what is stored?
        self.sync_ok = True
        self.t0 = now_ms()
        self.boot_msgs = []
        boot_part().boot(self)

    def hold_spare(self):
        # The calculator heap fragments: after file work there can be 30 KB
        # free but no hole over ~1 KB, and the writer needs contiguous
        # buffers. One block is reserved at boot and handed back right
        # before a save so those buffers land in it.
        if self.spare is None:
            try:
                self.spare = bytearray(3072 if self.grown else SPARE)
            except MemoryError:
                self.spare = None

    def room_for_names(self):
        # MicroPython 1.13 keeps every name it has met. At 1,260 its table doubles: 5,136 bytes in one piece, or no
        # program loads any more, with 40 KB free. So once a session has used some different programs, the table is
        # made to grow here, at the prompt, where everything else can go first. (The next time is at 2,500 names)
        import gc
        try:
            seen = _seen                    # (ARCH84 keeps it, among the built-in names)
        except NameError:
            return
        if self.grown or not hasattr(gc, "mem_free") or len(seen[0]) < NAMES or len(seen[0]) == self.tried:
            return
        self.tried = len(seen[0])           # (when it fails: again after the next new program)
        if self.reclaim is not None:
            self.reclaim()
        self.release_spare()
        free = gc.mem_free()
        try:
            for i in range(600):
                getattr(self, "~" + chr(33 + i % 90) + chr(33 + i // 90), None)
                if i % 16 == 15:
                    gc.collect()
                    if gc.mem_free() < free - 5000:
                        self.grown = True
                        break
        except MemoryError:
            pass
        self.hold_spare()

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

    def fix_system_files(self):
        return boot_part().fix_system_files(self)

    def procfs(self, path):
        # the generated /proc and /dev files (A84PF, loaded on demand); None if unavailable
        try:
            import A84PF
        except (ImportError, MemoryError):
            import sys
            sys.modules.pop("A84PF", None)
            return None
        return A84PF.node(self, path)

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

    def add_history(self, line):
        if line.strip() == "":
            return
        if self.history and self.history[-1] == line:
            return
        self.history.append(line)
        self.hist_new = True
        m = self.hist_max()
        if len(self.history) > m:
            self.history = self.history[-m:]

    def save_history(self):
        # Into calculator lists of its own (hist_name), so that a session which changed no file has nothing to save
        # but these. Another $HISTFILE or $HOME: a file, as in bash
        hf = self.hist_file()
        vfs = self.vfs
        if hf != HISTORY or not hasattr(self.storage, "_put"):
            if vfs.isdir(hf[:hf.rfind("/")] or "/"):
                data = "\n".join(self.history) + "\n"
                if not vfs.isfile(hf) or vfs.read(hf) != data:
                    vfs.write(hf, data)
            return
        if self.hist_new:
            store_lines(self.storage, self.history)
            self.hist_new = False
        if vfs.isfile(hf):
            vfs.remove(hf)          # where older versions keep it (load_history has read it)

    def sync(self, force=False):
        if not self.sync_ok and not force:
            raise StorageError("sync disabled: storage did not load cleanly "
                               "(sync -f to overwrite)")
        try:
            self.save_history()
        except (StorageError, MemoryError):
            pass                    # the files matter more; hist_new stays set
        stats = [0, 0]
        self.release_spare()
        import gc
        if self.reclaim is not None and hasattr(gc, "mem_free") and gc.mem_free() < 30000:
            self.reclaim()          # loading the saving part into the crumbs beside other commands fails or scatters it
        try:
            try:
                return self.sync_run(stats)
            except StorageError as e:
                if not str(e).startswith("out of memory"):
                    raise
            # A first attempt can fail only because the heap was full of
            # garbage / fragmented at that moment (the same save then works a
            # moment later). The inactive slot is simply rewritten.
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
                together("A84B5", 22000, "A84CM", "A84CY", "A84SW")
                return codec().save(self, stats)
            return codec().save(self, stats, 512)   # smaller buffers find a place between what is scattered
        except MemoryError:
            raise StorageError("out of memory (nothing was changed)")


def boot_once(term):
    # everything the session holds (kernel, filesystem tree, shell) is local
    # to this call, so a reboot really releases it before the next load
    from A84SH import Shell
    from A84ST import make_storage
    sh = Shell(Kernel(make_storage(), term.post), term)
    sh.run()
    return sh.reboot


def session(t):
    # the launcher's last call. t: (terminal, first line for a reboot)
    import gc
    from A84CD import evict, scrub, unload
    unload("", "A84BO")
    while boot_once(t[0]):
        scrub()
        evict()             # the loaded commands
        t[0].clear()
        gc.collect()
        t[0].post(t[1])
