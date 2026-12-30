# A84PU: pacman -Su for the system itself (Arch84 module, lazily loaded). Python here cannot write
# programs: the computer sends them (tools/a84update.py, docs/UPDATES.md). This part looks up what the mirror
# has, asks, saves, tells the bridge, and leaves so that the computer can take over. It runs after pacman has
# ended (follow()): pacman itself takes 18 KB, and saving and the network need that.
import gc
import A84FS
from A84FS import StorageError, VFSError

REMOTEDB = "/var/lib/pacman/sync/remote.db"     # (as in A84PM, which is not loaded for this alone)


def native():
    # Arch84 in flash: other releases than those made of programs, which it could not even start
    return hasattr(A84FS.TI, "archive_free")


def channel(vfs):
    ch = _channel(vfs)
    if native():
        return "native" if ch == "stable" else "native-" + ch
    return ch


def _channel(vfs):
    try:
        for line in vfs.lines("/etc/pacman.conf"):
            w = line.replace("=", " ").split()
            if len(w) == 2 and w[0] == "channel":
                return w[1]
    except VFSError:
        pass
    return "stable"


def newer(build):
    # builds are "TIME.COMMIT"
    try:
        return int(build.split(".")[0]) > int((A84FS.BUILD or "0").split(".")[0])
    except ValueError:
        return False


def offer(vfs, ch):
    # the mirror's row for this channel, (version, build, size): a line of the index (see A84PM) whose name is
    # arch84. () when it only has other channels, None when it has no releases at all
    out = None
    if vfs.isfile(REMOTEDB):
        for line in vfs.lines(REMOTEDB):
            if line[:7] == "arch84\t":
                f = line.split("\t")
                if len(f) >= 10 and f[4] == ch:
                    return f[1], f[2], int(f[3])
                out = ()
    return out


def update(sh, sure, idle, left=None):
    # after pacman -Su has finished and left the memory. sure: --noconfirm; idle: it found nothing to do. left: the parts
    # of the system that are not wanted, when that is what changes (A84YS.change). -> exit status
    ch = channel(sh.vfs)
    o = offer(sh.vfs, ch)
    if left is not None and native():
        from A84SF import OPT, change
        return change(sh, A84FS.BUILD, [n for n, c in OPT if n not in left])
    if left is not None and not (o and newer(o[1])):
        o = A84FS.VERSION, A84FS.BUILD, 0           # the same version again, with other parts
        if not A84FS.BUILD:
            sh.err("error: this Arch84 was not made from a release: pacman -Syu first")
            return 1
    elif not o or not newer(o[1]):
        if o and native() and A84FS.BUILD:
            from A84SF import OPT, absent, change, there
            more = absent(sh.vfs)
            if more:                    # (after the update from a version that had them inside)
                sh.out("Packages: " + " ".join(more) + "\n")
                return change(sh, A84FS.BUILD, more + [n for n, c in OPT if there(n)])
        if o is not None:
            sh.out("Arch84 " + A84FS.VERSION + (" is up to date\n" if o else ": the " + ch + " channel has no release yet\n"))
        elif idle:
            sh.out("nothing to do\n")
        return 0
    if native():
        return in_flash(sh, sure, o)
    if not sure:
        a = sh.ask(":: Arch84 " + o[0] + ": save, close and " + ("update (" + str(o[2] // 1024) + " KB from the computer)" if o[2] else "let the computer change it") + "? [Y/n] ")
        if a is None or a.strip().lower() not in ("", "y", "yes"):
            return 1
    if not sh.k.sync_ok:
        sh.err("error: this session cannot be saved: not updated")
        return 1
    try:
        sh.k.save_history()
        sh.k.sync()
    except (StorageError, VFSError) as e:
        sh.err("error: cannot save, not updated: " + str(e))
        return 1
    if left is None:
        left = [w for w in A84FS.LEFT.split() if w[0] >= "a"]
    sh.term.lines = []          # (kept lines split the free memory; the system closes anyway)
    gc.collect()
    import A84NT
    try:
        # the computer downloads and checks everything before it answers
        st, data = A84NT.call(sh, A84NT.OP_UPDATE, (ch + " " + o[1] + (" " + ",".join(left) if left else "")).encode(), 90.0)
    except A84NT.NetError as e:
        sh.err("error: not updated: " + str(e))
        return 1
    if st != 0:
        sh.err("error: not updated: " + A84NT.explain(st, data))
        return 1
    sh.out(data.decode() + "\nLeave the cable in: the computer updates and starts Arch84.\n")
    sh.shutdown("exit") or sh.shutdown("exit")      # (it was saved above; the computer is waiting)
    return 0


def in_flash(sh, sure, o):
    # Arch84 in flash loads the new version itself, while this one goes on (A84SF)
    from A84SF import install, waiting
    if waiting():
        sh.out("Arch84 is updated already: reboot starts the new version\n")
        return restart(sh, sure)
    if not sure:
        a = sh.ask(":: Arch84 " + o[0] + ": download and install (" + str(o[2] // 1024) + " KB)? [Y/n] ")
        if a is None or a.strip().lower() not in ("", "y", "yes"):
            return 1
    sh.term.lines = sh.term.lines[-9:]
    gc.collect()
    return install(sh, o[1]) or restart(sh, sure)


def restart(sh, sure):
    # only Arch84 starts again, not the calculator
    if not sure:
        a = sh.ask(":: Restart Arch84 now? [Y/n] ")
        if a is not None and a.strip().lower() in ("", "y", "yes"):
            sh.shutdown("reboot")
    return 0


def follow(sh, sure, idle, left=None):
    # Runs update() at the next prompt, when pacman has left the memory: for that one time the shell's prompt() is
    # this one (a line for it in the shell itself would cost every session memory).
    def once():
        del sh.prompt
        try:
            sh.status = update(sh, sure, idle, left)
        except MemoryError:
            gc.collect()
            sh.err("error: not enough memory: not updated")
            sh.status = 1
        sh.flush_out()
        if not sh.running:
            raise MemoryError           # closed: the shell's loop goes on to look at `running`, without reading a line
        return sh.prompt()
    sh.prompt = once
