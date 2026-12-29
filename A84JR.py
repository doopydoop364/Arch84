# A84JR: the journal: journalctl, logger, and what services write to it (Arch84 module, lazily loaded)
from A84FS import VFSError, mono_s
from A84CD import COMMANDS, fail

JOURNAL = "/var/log/journal"
KEEP = 4000             # characters of the journal that stay


def stamp(sh, t=None):
    # "Dec 23 06:12", of t (seconds since 2020) or now (A84MD has this too, but is large)
    v = sh.vfs
    if v.clk is None:
        return "-"
    t = (v.clk + mono_s() if t is None else t) // 60
    d = t // 1440 % 1461                # four years from 2020, a leap year
    leap = d < 366
    if not leap:
        d = (d - 366) % 365
    for m in range(12):
        n = 28 + leap if m == 1 else 30 if m in (3, 5, 8, 10) else 31
        if d < n:
            break
        d -= n
    return "JanFebMarAprMayJunJulAugSepOctNovDec"[3 * m:3 * m + 3] + " " + ("0" + str(d + 1))[-2:] + " " + ("0" + str(t // 60 % 24))[-2:] + ":" + ("0" + str(t % 60))[-2:]


def note(sh, who, text):
    # lines for the journal; its oldest ones go. Everybody may write there
    v = sh.vfs
    uid = v.uid
    v.uid = 0
    try:
        add(sh, v, who, text)
    finally:
        v.uid = uid


def add(sh, v, who, text):
    old = v.read(JOURNAL) if v.isfile(JOURNAL) else ""
    at = stamp(sh) + " " + who + ": "
    for ln in text.split("\n"):
        if ln:
            old += at + ln + "\n"
    if len(old) > KEEP:
        old = old[old.find("\n", len(old) - KEEP * 3 // 4) + 1:]
    v.write(JOURNAL, old)


def show(sh, who, last, back=False):
    lines = []
    if sh.vfs.isfile(JOURNAL):
        for ln in sh.vfs.lines(JOURNAL):
            if not who or " " + who + ": " in ln:
                lines.append(ln)
                if last and len(lines) > last:
                    lines.pop(0)
    if back:
        lines.reverse()
    for ln in lines:
        sh.out(ln + "\n")
    return len(lines)


def cmd_journalctl(sh, args):
    who = ""
    last = 0
    back = boot_only = False
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-u", "-n", "-t") and i < len(args):
            v = args[i]
            i += 1
            if a == "-n":
                if not v.isdigit():
                    sh.err("journalctl: Failed to parse lines '" + v + "'")
                    return 1
                last = int(v)
            else:
                who = v[:-8] if v[-8:] == ".service" else v
        elif a == "-r":
            back = True
        elif a == "-b":
            boot_only = True
        elif a == "-e" or a == "-x" or a == "-xe" or a == "--no-pager":
            last = last or 20
        elif a == "--rotate" or a[:9] == "--vacuum-":
            if sh.vfs.isfile(JOURNAL):
                sh.vfs.remove(JOURNAL)
            return 0
        else:
            sh.err("usage: journalctl [-b] [-r] [-n N] [-u UNIT] [--vacuum-size=0]")
            return 1
    if boot_only:
        for m in sh.k.boot_msgs:
            sh.out(m + "\n")
        return 0
    if not show(sh, who, last, back):
        sh.out("-- No entries --\n")
    return 0


def cmd_logger(sh, args):
    who = sh.k.env.get("USER", "evo")
    if args[:1] == ["-t"] and len(args) > 1:
        who = args[1]
        args = args[2:]
    try:
        note(sh, who, " ".join(args) if args else "\n".join(sh.lines("-")))
    except VFSError as e:
        return fail(sh, "logger", JOURNAL, e)
    return 0


COMMANDS.update({"journalctl": cmd_journalctl, "logger": cmd_logger})
