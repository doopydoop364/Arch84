# A84PO: software, the Store of the desktop (Arch84 module, lazily loaded): every package of the index in a list, to read
# about, install and remove. pacman does the work, after this (and the desktop, which comes back afterwards) left the
# memory: sh.then. (Until 2026-12-27 a package, which one had to install to install packages)
from A84CD import COMMANDS
from A84FS import BUILD, TI, iter_lines

DB = "/var/lib/pacman/local"
INDEX = "/var/lib/pacman/sync/remote.db"
OF = "/var/lib/pacman/sync/build"


def packages(v):
    # -> [(name, version, size, what it is)]
    out = []
    if BUILD and not hasattr(TI, "part") and not (v.isfile(INDEX) and v.isfile(OF) and v.read(OF) == BUILD):
        from A84A1 import pieces            # the list that came with this system
        data = list(pieces("index"))          # (Arch84 in flash has none: + get the newest list)
    else:
        data = v._file(INDEX).data if v.isfile(INDEX) else ""
    if data:
        for ln in iter_lines(data):
            f = ln.split("\t")
            if f[0] == "arch84":
                continue                    # (the system itself: "update everything")
            if len(f) > 9:
                out.append((f[0], f[1], f[3], f[9]))
            elif len(f) == 7:
                out.append((f[0], f[1], f[3], f[6]))
    return out


def wrapped(s, w):
    out = [""]
    for x in s.split():
        if len(out[-1]) + len(x) >= w:
            out.append("")
        out[-1] += (" " if out[-1] else "") + x
    return out


def about(ui, p, there):
    # -> the command to run, or None
    body = [[(p[0] + " " + p[1], "y")], [("installed" if there else "not installed", "g" if there else "d"), (", " + p[2] + " bytes", "d")], ""]
    ui.paint(body + wrapped(p[3], 31)[:6], ("ENTER removes" if there else "ENTER installs") + "  CLEAR back")
    k = ""
    while k not in ("enter", "clear", "left"):
        k = ui.key()
    if k != "enter":
        return None
    if not there:
        return "pacman -S --noconfirm " + p[0]
    return "pacman -R --noconfirm " + p[0] if ui.yes("Remove " + p[0] + "?") else None


def cmd_software(sh, args):
    ui = None
    if not args and hasattr(sh.term, "translate"):
        from A84TK import App
        ui = App(sh, "Store")
    if ui is None or not ui.ok():
        sh.err("usage: software (on the calculator's screen; pacman -Ss lists packages)")
        return 2
    v = sh.vfs
    ui.paint(["", "One moment: the list of packages"])
    all = packages(v)
    i = getattr(sh, "shop", 0)      # (back from pacman: where it was)
    sh.shop = 0
    while True:
        have = v.listdir(DB) if v.isdir(DB) else []
        rows = [(p[0] + (" " * (18 - len(p[0])) + "installed" if p[0] in have else ""), "g" if p[0] in have else "w") for p in all]
        rows += [("+ get the newest list", "b"), ("+ update everything", "b")]
        k, i = ui.choose(rows, i, "ENTER opens  CLEAR quits")
        if k == "clear":
            break
        cmd = about(ui, all[i], all[i][0] in have) if i < len(all) else "pacman -Sy" if i == len(all) else "pacman -Syu"
        if cmd:
            sh.then = ("sudo " if v.uid else "") + cmd      # (installing is for root)
            sh.shop = i if i < len(all) else 0
            break
    ui.close()
    return 0


COMMANDS["software"] = cmd_software
