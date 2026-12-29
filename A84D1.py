# A84D1: what the built-in services run (Arch84 module, lazily loaded; the units are in A84SY.BUILT): autosave.
from A84FS import StorageError, ms_since, now_ms
from A84CD import COMMANDS

QUIET = 5               # seconds without a key before it saves: a save stops everything for a moment


def cmd_autosave(sh, args):
    # for ever: SECONDS after something changed, save. Nothing is said about a save that worked: the journal is a file too,
    # so each save would be the reason for the next one
    import time
    if len(args) > 1 or args and not (args[0].isdigit() and int(args[0])):
        sh.err("usage: autosave [SECONDS]")
        return 2
    wait = (int(args[0]) if args else 120) * 1000
    since = None
    said = ""
    while True:
        sh.poll(True)
        time.sleep(1)
        if not sh.vfs.dirty:
            since = None
            continue
        if since is None:
            since = now_ms()
        d = ms_since(since)
        if d is None or d < wait:
            continue
        q = getattr(sh.helper("A84PJ").ON[2], "at", None)
        q = None if q is None else ms_since(q)
        if q is not None and q < QUIET * 1000 and d < wait * 5:
            continue
        try:
            sh.k.sync()
            said = ""
        except StorageError as e:
            if not sh.k.sync_ok:
                sh.err("autosave: " + str(e))
                return 1                # (what is stored did not load: only a person may write over it)
            if str(e) != said:
                said = str(e)
                sh.helper("A84JR").note(sh, "autosave", "not saved: " + said)
            since = now_ms()


COMMANDS["autosave"] = cmd_autosave
