# A84SI: lsblk, timedatectl (Arch84 module, lazily loaded)
from A84CD import COMMANDS, fail
from A84FS import TI, VFSError


def cmd_lsblk(sh, args):
    # the storage there is: the Archive (flash) with the sets of parts of Arch84 in it, and what the files take
    if args:
        sh.err("usage: lsblk")
        return 2
    sh.out("NAME       SIZE TYPE MOUNTPOINT\n")
    if hasattr(TI, "part"):
        run = TI.part()
        sh.out("archive   " + ("    " + str(TI.archive_free() // 1024))[-4:] + "K disk (free)\n")
        for s in "PQ":
            n = 0
            for c in "MXPQRSTUVWYZCHK":
                p = TI.part("M" + s + "I" + c)
                n += 0 if p is None else len(p)
            if n:
                sh.out("|-arch84" + s.lower() + " " + ("    " + str(n // 1024))[-4:] + "K part " + ("(running)" if s == run else "") + "\n")
    sh.out("`-rootfs          part /\n")
    return 0


def minutes(name):
    # "UTC-5", "UTC+5:30" -> minutes east of Greenwich; None: not a time zone
    w = name[4:].split(":")
    if name == "UTC":
        return 0
    if name[:4] not in ("UTC+", "UTC-") or len(w) > 2:
        return None
    for x in w:
        if not x.isdigit() or len(x) > 2:
            return None
    n = int(w[0]) * 60 + (int(w[1]) if len(w) > 1 else 0)
    if n > 840 or len(w) > 1 and int(w[1]) > 59:
        return None
    return -n if name[3] == "-" else n


def zone(vfs):
    # the time zone of /etc/timezone; "": the computer's
    if vfs.isfile("/etc/timezone"):
        for ln in vfs.lines("/etc/timezone"):
            if minutes(ln.strip()) is not None:
                return ln.strip()
    return ""


def set_zone(vfs, name):
    if name:
        vfs.write("/etc/timezone", name + "\n")
    elif vfs.exists("/etc/timezone"):
        vfs.remove("/etc/timezone")


def cmd_timedatectl(sh, args):
    # the clock is the computer's (the calculator has none for Python), in its time zone or that of /etc/timezone
    if args == ["set-ntp", "true"]:
        return sh.call(["ntpdate"])
    if args[:1] == ["set-time"] and len(args) > 1:
        return sh.call(["date", "-s", " ".join(args[1:])])
    if args[:1] == ["set-timezone"] and len(args) == 2:
        if args[1] != "local" and minutes(args[1]) is None:
            sh.err("timedatectl: not a time zone: " + args[1] + " (UTC-5, UTC+5:30, or local: the computer's)")
            return 1
        try:
            set_zone(sh.vfs, "" if args[1] == "local" else args[1])
        except VFSError as e:
            return fail(sh, "timedatectl", "/etc/timezone", e)
        return sh.call(["ntpdate"])
    if args and args != ["status"]:
        sh.err("usage: timedatectl [status | set-ntp true | set-timezone ZONE | set-time 'YYYY-MM-DD HH:MM']")
        return 2
    if sh.vfs.clk is None:
        sh.out("Local time: not set\n(timedatectl set-ntp true takes it from the computer)\n")
        return 0
    sh.out("Local time: ")
    sh.call(["date"])
    sh.out("Time zone: " + (zone(sh.vfs) or "the computer's") + "\n")
    return 0


COMMANDS.update({"lsblk": cmd_lsblk, "timedatectl": cmd_timedatectl})
