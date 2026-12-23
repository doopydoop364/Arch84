# A84EN: saving and the end of a session (Arch84 module). Always in memory: these must work when nothing
# else can be loaded any more. Registers `sync` and `exit` into A84CD.COMMANDS.

from A84FS import StorageError, VFSError
from A84CD import COMMANDS, evict


def shutdown(self, kind):
    # kind: "exit", "poweroff" or "reboot". Shows each real task like
    # the boot does. Returns False from a startup file or script (a bad file must not lock the user out of the
    # shell), and when the files could not be saved: only a second `exit` or `poweroff` leaves without them.
    t = self.term
    if self._starting or self._depth:
        self.err("ash: '" + kind + "' not allowed in " + ("startup files" if self._starting else "scripts"))
        return False
    ok = "[  OK  ] "
    errs = 0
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
                self.k.sync()
                self.warned = False
                t.post(ok + "Synced filesystem\n")
            except StorageError as e:
                t.post("[FAILED] Sync: " + str(e) + "\n")
                if kind == "reboot":
                    t.post("[ WARN ] Reboot aborted\n")
                    return False
                if not getattr(self, "warned", False):
                    self.warned = True
                    t.post("[ WARN ] Not saved, so still here. '" + kind + "' again: leave without saving\n")
                    return False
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
    if sh._depth:
        sh._jump = "exit"       # in a script: ends that script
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
