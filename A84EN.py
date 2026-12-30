# A84EN: saving and the end of a session (Arch84 module). Always in memory: these must work when nothing
# else can be loaded any more. Registers `sync` and `exit` into A84CD.COMMANDS.

from A84FS import StorageError, VFSError
from A84CD import COMMANDS, JOBS, evict


KEEP = ("out", "flush_out", "put", "err", "warn", "trouble", "stopped")      # what may still be called on the way out


def end_shell(self):
    # The save did not fit, twice, and the user wants to leave: take the shell apart (some 20 KB), nothing runs after
    # this but the save and the end of A84SH.run. (Not on a PC: the tests go on using these classes)
    import sys
    import gc
    if getattr(sys.implementation, "name", "") == "cpython":
        return
    evict()
    t = self.term
    t.lines = t.lines[-8:]
    for m in ("A84EX", "A84SH", "A84LE", "A84PW", "A84PE", "A84CD"):
        m = sys.modules.get(m)
        for n in ("Runner", "Shell", "LineEditor"):
            c = getattr(m, n, None)
            for f in list(getattr(c, "__dict__", ())):
                if f[:2] != "__" and f not in KEEP:
                    delattr(c, f)
        for n in ("parse", "split_commands", "cmd_ls", "cmd_cd", "cmd_mkdir", "cmd_touch", "cmd_cat", "cmd_echo"):
            if hasattr(m, n):
                delattr(m, n)
    COMMANDS.clear()
    c = m = None
    gc.collect()
    try:
        from A84NM import save_again, tidy
        self.again = save_again
        tidy(self.vfs.root)         # (what is left of the files' entries must not split the room this made)
    except (ImportError, MemoryError):
        pass
    tidy = save_again = None
    sys.modules.pop("A84NM", None)
    gc.collect()


def shutdown(self, kind):
    # kind: "exit", "poweroff" or "reboot". Shows each real task like
    # the boot does. Returns False from a startup file or script (a bad file must not lock the user out of the
    # shell), and when the files could not be saved: a second `exit` or `poweroff` ends the shell first, and
    # leaves in any case.
    t = self.term
    if self._starting or self._depth:
        self.err("ash: '" + kind + "' not allowed in " + ("startup files" if self._starting else "scripts"))
        return False
    off = hasattr(t, "power") and t.power()
    if not self.first:                  # (another prompt, A84E2: only that one ends)
        if kind == "exit" or off:
            self.running = False
            return True
        self.err(kind + ": only in the first prompt (2nd, mode)")
        return False
    if [j for j in JOBS if j.unit == "session" and j.status is None]:
        from A84PJ import ON, settle
        if ON[1] is not self.k:
            pass                        # (the self-test's own shell)
        elif off:
            settle()
        else:
            self.err(kind + ": other prompts are open (2nd, mode)")
            return False
    ok = "[  OK  ] "
    errs = 0
    if JOBS:
        from A84PJ import ON, live, stop
        if ON[1] is not self.k:
            pass                        # (the self-test's own shell ends, these are not its jobs)
        elif live(True) and kind == "exit" and JOBS != self.seen:
            self.seen = list(JOBS)
            self.err("There are running jobs: `exit` again ends them")
            return False
        elif stop(JOBS) and kind == "reboot":
            # it would go on in the next session and could save its old files over the new ones
            self.err("reboot: a job does not end (`jobs`); `poweroff` ends everything")
            return False
    self.k.spin("Saving command history")
    try:
        self.k.save_history()
        t.post(ok + "Saved command history\n")
    except (StorageError, VFSError, MemoryError) as e:
        errs += 1
        t.post("[FAILED] History: " + str(e) + "\n")
    if self.vfs.dirty:
        if self.k.sync_ok:
            self.k.spin("Syncing filesystem")
            try:
                if getattr(self, "warned", False) and kind != "reboot":
                    end_shell(self)
                self.k.sync()
                self.warned = False
                t.post(ok + "Synced filesystem\n")
            except StorageError as e:
                t.post("[FAILED] Sync: " + str(e) + "\n")
                self.tight = 1          # the prompt makes room before the next try
                if "memory" in str(e) and not getattr(self, "roomed", False):
                    self.roomed = True
                    self.tight = 2      # and that try is made at once (A84NM.make_room)
                    t.post("[ WARN ] Not saved yet. If the prompt comes back, type " + kind + " again\n")
                    return False
                if kind == "reboot":
                    if "full" in str(e):
                        t.post("[ WARN ] `exit` two times leaves without saving\n")
                    t.post("[ WARN ] Reboot aborted\n")
                    return False
                if not getattr(self, "warned", False):
                    self.warned = True
                    t.post("[ WARN ] Not saved! Type " + kind + " again: the shell ends first, to make room\n")
                    return False
                again = getattr(self, "again", None)
                if again and again(self.k):
                    t.post(ok + "Synced filesystem\n")
                else:
                    errs += 1
        else:
            errs += 1
            t.post("[ WARN ] Unsaved changes NOT synced\n")
    else:
        t.post(ok + "Nothing new to sync\n")
    if errs:
        t.post("[ WARN ] Shutdown finished with errors\n")
    elif kind == "reboot":
        t.post(ok + "Reached target Reboot\n")
    elif kind == "poweroff":
        t.post(ok + "Reached target Power-Off\n")
    else:
        t.post(ok + "Reached target Shutdown\n")
    self.running = False
    if kind == "reboot":
        self.reboot = True
    return True


def cmd_sync(sh, args):
    sh.k.spin("Syncing filesystem")
    try:
        raw, stored, blocks, warns = sh.k.sync("-f" in args)
    except StorageError as e:
        sh.k.stop_spin()
        sh.err("sync: " + str(e))
        sh.tight = 1
        return 1
    sh.k.stop_spin()
    sh.warned = False
    sh.out("synced " + str(raw) + " -> " + str(stored) + " bytes, "
           + str(blocks) + " blocks\n")
    for w in warns:
        sh.err("sync: warning: " + w)


def cmd_exit(sh, args):
    st = sh.status
    if args:
        if args[0] == "--help":
            sh.out("usage: exit [STATUS]\n")
            return 0
        if len(args) > 1 or not args[0].isdigit():
            sh.err("exit: bad argument: " + args[-1])
            return 1
        st = int(args[0]) & 255
    if sh._depth or sh._apart:
        sh._jump = "exit"       # in a script: ends that script; in a subshell: that
        return st
    if getattr(sh, "su", None):
        from A84US import leave
        leave(sh, sh.su.pop(), True)            # back to who it was before su
        return st
    if getattr(sh, "desktop", None) is not None:
        return sh.call(["startx"])              # the console of the desktop: back to it
    try:
        if not sh.shutdown("exit"):
            return 1
    except MemoryError:
        # too full to even show progress: drop the lazy command modules and retry
        evict()
        if not sh.shutdown("exit"):
            return 1


COMMANDS["sync"] = cmd_sync
COMMANDS["exit"] = cmd_exit
