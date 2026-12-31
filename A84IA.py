# A84IA: archinstall of Arch84 in flash (Arch84 module, lazily loaded by A84IN). From the starter (a small Arch84 with little
# more than this, native/mpflash/tools/build_flash.sh): asks, downloads the whole system beside it as pacman -Syu does
# (A84SF), writes the answers, and starts it. In a whole system it changes the same settings and adds packages.
import gc
from A84FS import TI, VFSError
from A84IN import EXTRA, good_host, pick, then
from A84PD import db_names
from A84YS import here


def good_user(name):
    # as useradd wants it
    for c in name:
        if not (c in "-_" or "0" <= c <= "9" or "a" <= c <= "z"):
            return False
    return 0 < len(name) < 16 and "a" <= name[0] <= "z" and name != "root"


def set_user(sh, name):
    # the one user of this system gets another name: /etc/environment says it at the start. (useradd would add a second
    # one, and from then on modes and owners count)
    v = sh.vfs
    env = sh.k.env
    old = env.get("HOME", "/home/evo") if here("archiso") else "/home/evo"         # (the starter itself runs as root)
    home = "/home/" + name
    if not v.exists(home):
        v.mkdir(home)
    for f in (".profile", ".ashrc"):
        if v.isfile(old + "/" + f) and not v.exists(home + "/" + f):
            v.write(home + "/" + f, "".join([ln + "\n" for ln in v.lines(old + "/" + f)]))
    keep = []
    if v.isfile("/etc/environment"):
        keep = [ln for ln in v.lines("/etc/environment") if ln.strip()[:5] not in ("USER=", "HOME=")]
    v.write("/etc/environment", "".join([ln + "\n" for ln in keep + ["USER=" + name, "HOME=" + home]]))
    if here("archiso"):
        if sh.cwd == old:
            sh.cwd = home
        env["USER"] = sh.k.who = name
        env["HOME"] = home


def set_desktop(sh, on, home):
    rc = home + "/.ashrc"
    v = sh.vfs
    have = [ln for ln in v.lines(rc)] if v.isfile(rc) else []
    if on != ("startx" in have):
        v.write(rc, "".join([ln + "\n" for ln in have if ln != "startx"] + (["startx\n"] if on else [])))


PARTS = ["cas", "man-db", "network", "selftest"]        # (OPT in A84SF)


def needed(want, extra):
    # these parts, those that the extras need, and always the network: in this order
    for x in EXTRA.split():
        x = x.split(":")
        if x[0] in extra:
            want = want + x[1:]
    return [n for n in PARTS if n in want or n == "network" or n == "man-db" and "selftest" in want]


def release(sh):
    # -> the build to install, from the index of the mirror; None: said why not
    from A84PU import channel, newer, offer
    sh.execute("pacman -Sy")
    sh.flush_out()
    o = offer(sh.vfs, channel(sh.vfs))
    if not o or not newer(o[1]):
        sh.err("error: no release to install. Is the cable plugged in, and does the bridge run on the computer?")
        return None
    return o


def first_start(sh, extra, crypt=False):
    # what A84BT.login runs when the whole system starts for the first time. It asks for the passphrase there: here it would have to be
    # kept until then, where all can read it. First of all, and the script goes only afterwards: without power the next start asks again
    sh.vfs.write("/etc/archinstall", ("""test "$(cryptsetup status)" = "The files are not encrypted." && { sudo cryptsetup encrypt || sudo cryptsetup encrypt || echo "NOT encrypted. Later: sudo cryptsetup encrypt"; }
""" if crypt else "") + "sudo rm -f /etc/archinstall /mnt\n" + ("sudo pacman -S --noconfirm " + " ".join(extra) + "\n" if extra else ""))


def pacstrap(sh, args):
    # pacstrap /mnt base [PACKAGE...], by hand as in the installation guide of Arch
    names = [a for a in args if a not in ("-K", "/mnt")]
    if names[:1] != ["base"]:
        sh.err("usage: pacstrap /mnt base [PACKAGE...]")
        return 2
    known = [x.split(":")[0] for x in EXTRA.split()] + PARTS
    for n in names[1:]:
        if n not in known:
            sh.err("error: target not found: " + n)
            return 1
    if here("archiso"):
        sh.err("error: Arch84 is installed: pacman -S PACKAGE adds one")
        return 1
    o = release(sh)
    if o is None:
        return 1
    from A84SF import install, want
    gc.collect()
    try:
        want(sh.vfs, needed(names[1:], names[1:]))
        if install(sh, o[1]):
            return 1
        first_start(sh, [n for n in names[1:] if n not in PARTS])
        if not sh.vfs.exists("/mnt"):
            sh.execute("ln -s / /mnt")         # both systems have the same files: what is set in /mnt/etc is set in the new one
    except VFSError as e:
        sh.err("error: " + str(e))
        return 1
    return 0


def new_system(sh, args, usage):
    # the new system is there, and /mnt was named
    if args[:1] != ["/mnt"]:
        sh.err("usage: " + usage)
        return False
    from A84SF import waiting
    if here("archiso") or not waiting():
        sh.err("error: nothing is installed in /mnt: pacstrap /mnt base")
        return False
    return True


def genfstab(sh, args):
    if not new_system(sh, [a for a in args if a not in ("-U", "-L", "-p")], "genfstab [-U] /mnt"):
        return 1
    sh.out("# <file system> <dir> <type> <options> <dump> <pass>\nrootfs / vfs rw 0 1\n")
    return 0


def chroot(sh, args):
    if not new_system(sh, args, "arch-chroot /mnt [COMMAND]"):
        return 1
    iso = sh.k.env.pop("HOSTNAME", None)            # (the name is that of the new system in there)
    if args[1:]:
        sh.execute(" ".join(args[1:]))
        if iso:
            sh.k.env["HOSTNAME"] = iso
        return sh.status
    if "shutdown" in sh.__dict__:
        return 0
    before = sh.__dict__.get("prompt")
    was = sh.cwd

    def prompt():
        return "[root@archiso " + sh.cwd + "]# "

    def leave(kind):
        # `exit` goes back to the starter, reboot leaves for good
        del sh.shutdown
        if before is None:
            del sh.prompt
        else:
            sh.prompt = before
        if kind != "exit":
            return sh.shutdown(kind)
        sh.cwd = was
        if iso:
            sh.k.env["HOSTNAME"] = iso
        return True
    sh.prompt = prompt
    sh.shutdown = leave
    sh.cwd = "/"
    return 0


def new_password(ui, old):
    # -> the password typed twice; "": none; old: CLEAR
    from A84LO import Hidden
    a = Hidden([], None)
    b = Hidden([], None)
    if ui.ask("Password (nothing: none): ", "", a) is None or a.word and ui.ask("Again: ", "", b) is None:
        return old
    if a.word != b.word or len(a.word.encode()) > 64:
        ui.msg = "Not the same twice" if a.word != b.word else "At most 64 characters"
        return old
    return a.word


def archinstall(sh):
    from A84TK import App
    import A84SI
    import A84TH
    live = not here("archiso")
    if live:
        o = release(sh)
        if o is None:
            return 1
        sh.execute("ntpdate > /dev/null")
    ui = App(sh, "archinstall")
    v = sh.vfs
    k = sh.k
    host, user, theme = was = "" if live else k.hostname(), "evo" if live else k.env.get("USER", "evo"), A84TH.current(v)
    if live:
        host = v.read("/etc/hostname").strip() if v.isfile("/etc/hostname") else "arch84"
    zone = zone0 = A84SI.zone(v)
    rc = ("/home/evo" if live else k.env.get("HOME", "/home/evo")) + "/.ashrc"
    desk = v.isfile(rc) and "startx" in v.lines(rc)
    there = db_names(v)
    can = sorted([x.split(":")[0] for x in EXTRA.split() if x.split(":")[0] not in there])
    extra = []
    parts0 = parts = PARTS if live else [n for n in PARTS if here(n)]
    i = 0
    pw = None               # (not changed)
    have = False
    if hasattr(TI, "crypt") and k.storage.kind != "memory":
        from A84QD import on
        have = on(k.storage)
    crypt = have
    while True:
        key, i = ui.choose(["Host name: " + host, "User name: " + user, "Password: " + ("as it is" if pw is None and v.isfile("/etc/shadow") else "set" if pw else "none"), "Time zone: " + (zone or "the computer's"), "Theme: " + theme, "Start with: " + ("the desktop" if desk else "the shell"),
                            "Packages: " + (["Minimal", "Standard"][len(parts) // 3] if len(parts) in (0, 3) else " ".join(parts)), "Extras: " + (" ".join(extra) or "none"), "Encryption: " + ("yes" if crypt else "no"), "Install", "Abort"], i, "ENTER change  CLEAR quit")
        if key != "enter" or i == 10:
            ui.close()
            return 1
        if i == 0:
            a = ui.ask("Host name: ", host)
            if a is not None and good_host(a.strip()):
                host = a.strip()
            elif a is not None:
                ui.msg = "Letters, digits and - only"
        elif i == 1:
            a = ui.ask("User name: ", user)
            if a is not None and v.isfile("/etc/passwd"):
                ui.msg = "There are more users: useradd"
            elif a is not None and good_user(a.strip()):
                user = a.strip()
            elif a is not None:
                ui.msg = "Small letters and digits only"
        elif i == 2:
            import time
            if v.uid or not hasattr(time, "kdf"):
                ui.msg = "Use passwd" if v.uid else "Not without the flash build"
            else:
                pw = new_password(ui, pw)
        elif i == 3:
            a = ui.ask("Like UTC-5, UTC+5:30, or nothing\nfor the computer's: ", zone)
            if a is not None and (not a.strip() or A84SI.minutes(a.strip()) is not None):
                zone = a.strip()
            elif a is not None:
                ui.msg = "Like UTC-5 or UTC+5:30"
        elif i == 4:
            names = A84TH.names()
            key, j = ui.choose(names, names.index(theme), "CLEAR back")
            if key == "enter":
                theme = names[j]
                A84TH.use(theme)
        elif i == 5:
            desk = not desk
        elif i == 6:
            key, j = ui.choose(["Standard: cas, man, selftest", "Minimal: only the core", "Pick"], 0, "CLEAR back")
            if key == "enter":
                a = [PARTS, [], pick(ui, parts, [n for n in PARTS if n != "network"]) if j == 2 else None][j]
                if a is not None:
                    parts = needed(a, [])
        elif i == 7:
            a = pick(ui, extra, can)
            if a is not None:
                extra = a
        elif i == 8:
            if not hasattr(TI, "crypt"):
                ui.msg = "Not without the flash build"
            elif have or not live:
                ui.msg = "sudo cryptsetup " + ("decrypt" if have else "encrypt")
            else:
                crypt = not crypt
        else:
            break
    ui.close()
    parts = [n for n in needed(parts, extra) if live or n != "network" or n in parts0]     # (only settings: nothing comes that nobody asked for)
    sh.out("Host name: " + host + "\nUser name: " + user + "\nPassword: " + ("as it is" if pw is None and v.isfile("/etc/shadow") else "yes" if pw else "none") + "\nTime zone: " + (zone or "the computer's") + "\nTheme: " + theme + "\nStart with: " + ("the desktop" if desk else "the shell")
           + "\nPackages: " + (" ".join(["core"] + parts)) + "\nExtras: " + (" ".join(extra) or "none") + "\nEncryption: " + ("yes, the first start asks for a passphrase" if crypt != have else "yes" if crypt else "no") + ("\nArch84 " + o[0] + (", " if parts == PARTS else ", up to ") + str(o[2] // 1024) + " KB\n" if live else "\n"))
    a = sh.ask("Install? [y/N] ")
    if a is None or a.strip().lower() not in ("y", "yes"):
        A84TH.use(was[2])
        return 1
    if live:
        from A84SF import install, want
        gc.collect()
        try:
            want(v, parts)
        except VFSError as e:
            sh.err("error: " + str(e))
            return 1
        if install(sh, o[1]):
            return 1
    elif parts != parts0:
        import A84FS
        from A84SF import change
        if change(sh, A84FS.BUILD, parts):
            return 1
    try:
        if host != was[0]:
            v.write("/etc/hostname", host + "\n")
        if zone != zone0:
            A84SI.set_zone(v, zone)
        if user != was[1]:
            set_user(sh, user)
        if theme != was[2]:
            A84TH.choose(sh, theme)
        set_desktop(sh, desk, "/home/" + user if live else k.env.get("HOME", "/home/evo"))
        if pw is not None:
            from A84LO import keep, new, shadow
            have = shadow(sh)
            have.pop(user, None)
            if pw:
                have[user] = new(pw)
            keep(sh, have)
            v.uid = 0           # (from the next start on: the rest of this is still for root)
        if live:
            first_start(sh, extra, crypt != have)
    except VFSError as e:
        sh.err("error: " + str(e))
        return 1
    if live:
        sh.execute("reboot")
    elif extra:
        then(sh, " ".join(extra))
    else:
        sh.out("Done.\n")
    return 0
