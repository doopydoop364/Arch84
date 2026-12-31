# A84IN: archinstall, pacstrap (Arch84 module, lazily loaded): choose what Arch84 consists of, once and as a whole.
# pacman -S and -R change single parts; the way there is the same (A84YS.setup, A84PU).
from A84CD import COMMANDS
from A84FS import VFSError
from A84PD import db_names
from A84PM import PkgError
from A84YS import closed, here, rows, setup

STANDARD = "curl edit findutils grep less man-db sed"


# the packages that come with the system (repo/src), with the parts of it that they need
EXTRA = "ascii bricks calc calendar cards:edit cc chem clock cmatrix convert coreutils-extra cowfortune cowsay crun diffutils doom files:edit:less formulas:edit fortune fzf gameboy git git-http hashsums hello htop lynx mines notes:edit:less plot " \
        "pwgen qr quest:edit:findutils:gawk:grep:man-db:sed school:edit settings snake solve stats timer tldr tree units util-linux-extra write"


def then(sh, names):
    # pacman, when this program has left the memory: at the next prompt
    def once():
        del sh.prompt
        sh.execute("pacman -S --noconfirm " + names)
        sh.flush_out()
        return sh.prompt()
    sh.prompt = once


def parts():
    return [r[0] for r in rows() if r[0] != "arch84"]


def source(sh):
    # the starter was made from a release of the channel "testing" (tools/a84update.py, small): stay there
    if not here("testing") and not sh.vfs.exists("/etc/pacman.conf"):
        sh.vfs.write("/etc/pacman.conf", "channel = testing\n")


def good_host(name):
    # letters, digits and - (not at the ends), as hostnamectl wants it
    for c in name:
        if not (c == "-" or "0" <= c <= "9" or "a" <= c <= "z" or "A" <= c <= "Z"):
            return False
    return 0 < len(name) < 25 and name[0] != "-" and name[-1] != "-"


def pick(ui, want, names):
    # a list to tick; None: CLEAR
    i = 0
    while True:
        k, i = ui.choose([("[x] " if n in want else "[ ] ") + n for n in names] + ["Done"], i, "ENTER ticks  CLEAR back")
        if k != "enter":
            return None
        if i == len(names):
            return want
        want = [n for n in want if n != names[i]] if names[i] in want else want + [names[i]]


def cmd_archinstall(sh, args):
    if args or sh._sink is not None or not hasattr(sh.term, "translate"):
        sh.err("usage: archinstall (on the calculator's screen)")
        return 2
    from A84PU import native
    if native():
        from A84IA import archinstall
        return archinstall(sh)
    from A84TK import App
    ui = App(sh, "archinstall")
    host = was = sh.k.hostname()
    want = [n for n in parts() if here(n)]
    kind = "As it is"
    if not here("archiso"):         # the starter
        want = STANDARD.split()
        kind = "Standard"
    extra = []
    there = db_names(sh.vfs)
    needs = {}
    for x in EXTRA.split():
        x = x.split(":")
        if x[0] not in there:
            needs[x[0]] = x[1:]
    i = 0
    while True:
        k, i = ui.choose(["Host name: " + host, "Packages: " + kind, "Extras: " + (" ".join(extra) or "none"), "Install", "Abort"], i,
                         "Your files are kept")
        if k != "enter" or i == 4:
            ui.close()
            return 1
        if i == 0:
            a = ui.ask("Host name: ", host)
            if a is not None and good_host(a.strip()):
                host = a.strip()
            elif a is not None:
                ui.msg = "Letters, digits and - only"
        elif i == 1:
            k, j = ui.choose(["Minimal: only the core", "Standard: + usual tools", "Full: everything", "Pick"], 0, "CLEAR back")
            if k == "enter":
                new = [], STANDARD.split(), parts(), pick(ui, want, parts()) if j == 3 else None
                if new[j] is not None:
                    want = new[j]
                    kind = ("Minimal", "Standard", "Full", str(len(want)) + " picked")[j]
        elif i == 2:
            new = pick(ui, extra, sorted(needs))
            if new is not None:
                extra = new
        else:
            for x in extra:
                want = want + needs[x]
            all = closed(sh.vfs, want)
            off = [n for n in parts() if n not in all]
            body = ["Host name: " + host, "", "With: arch84 " + " ".join(all)]
            if extra:
                body.append("Then: " + " ".join(extra))
            body.append("Without: " + (" ".join(off) or "nothing"))
            ui.close()
            sh.out("\n".join(body) + "\n")
            a = sh.ask("Install? [y/N] ")
            if a is None or a.strip().lower() not in ("y", "yes"):
                return 1
            break
    try:
        if host != was:
            sh.vfs.write("/etc/hostname", host + "\n")
        source(sh)
        if extra:
            sh.vfs.write("/etc/archinstall", "rm /etc/archinstall\npacman -S --noconfirm " + " ".join(extra) + "\n")      # (A84BT.login)
        if not setup(sh, want, True):
            if extra:
                sh.vfs.remove("/etc/archinstall")
                then(sh, " ".join(extra))
            else:
                sh.out("The packages are as you want them.\n")
    except (PkgError, VFSError) as e:
        sh.err("error: " + str(e))
        return 1
    return 0


def cmd_pacstrap(sh, args):
    # pacstrap [/mnt] base [PART...]: exactly these. There is one system, so /mnt means nothing here
    from A84PU import native
    if native():
        from A84IA import pacstrap
        return pacstrap(sh, args)
    names = [a for a in args if a != "/mnt"]
    if names[:1] != ["base"]:
        sh.err("usage: pacstrap [/mnt] base [PART...]")
        return 2
    known = parts()
    for n in names[1:]:
        if n not in known:
            sh.err("error: target not found: " + n)
            return 1
    try:
        source(sh)
        if not setup(sh, names[1:], False):
            sh.out("there is nothing to do\n")
    except (PkgError, VFSError) as e:
        sh.err("error: " + str(e))
        return 1
    return 0


def cmd_genfstab(sh, args):
    from A84IA import genfstab
    return genfstab(sh, args)


def cmd_chroot(sh, args):
    from A84IA import chroot
    return chroot(sh, args)


COMMANDS.update({"archinstall": cmd_archinstall, "pacstrap": cmd_pacstrap, "genfstab": cmd_genfstab, "arch-chroot": cmd_chroot})
