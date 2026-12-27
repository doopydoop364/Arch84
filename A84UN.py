# A84UN: uninstall (Arch84 module, lazily loaded): takes Arch84 off this calculator. Python here cannot delete programs, so
# this saves, tells the bridge and leaves; the computer keeps a copy of the files and deletes the rest (tools/a84uninstall.py).
import gc
import A84FS
from A84FS import StorageError, VFSError
from A84CD import COMMANDS


def cmd_uninstall(sh, args):
    if args:
        sh.err("usage: uninstall")
        return 1
    native = hasattr(A84FS.TI, "archive_free")
    sh.out("This deletes Arch84 from this\ncalculator: programs, backups,\npackages and all files.\n"
           "The computer keeps a copy of\nthe files.\n" + ("The calculator restarts: its\nRAM is cleared, EVOKER stays.\n" if native else ""))
    a = sh.ask("Type uninstall to go on: ")
    if a is None or a.strip().lower() != "uninstall":
        sh.out("nothing was deleted\n")
        return 1
    if not sh.k.sync_ok:
        sh.err("error: this session cannot be saved: nothing was deleted")
        return 1
    try:
        sh.k.save_history()
        sh.k.sync()                 # (the copy is made of what is saved)
    except (StorageError, VFSError) as e:
        sh.err("error: cannot save, nothing was deleted: " + str(e))
        return 1
    gc.collect()
    import A84NT
    try:
        st, data = A84NT.call(sh, A84NT.OP_UNINSTALL, b"native" if native else b"all")
    except A84NT.NetError as e:
        sh.err("error: nothing was deleted: " + str(e))
        sh.err("Only a computer can delete programs: connect it, or run tools/a84uninstall.py there")
        return 1
    if st != 0:
        sh.err("error: nothing was deleted: " + A84NT.explain(st, data))
        return 1
    sh.out("Leave the cable in: the computer\ndeletes Arch84 (3 minutes).\n")
    sh.shutdown("exit") or sh.shutdown("exit")      # (it was saved above; the computer is waiting)
    return 0


COMMANDS.update({"uninstall": cmd_uninstall})
