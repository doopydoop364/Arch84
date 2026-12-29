# A84US: su, sudo, id, groups, who, useradd, userdel (Arch84 module, lazily loaded). Without /etc/passwd there is one
# user, who may do everything. The first useradd or passwd writes it, and from then on modes and owners count (A84UA).
# Passwords: A84LO.
from A84FS import VFSError
from A84CD import COMMANDS, fail

PASSWD = "/etc/passwd"
GROUP = "/etc/group"


def first(sh):
    # the name and home of the one user there is at first: archinstall can call them something else than evo
    name, home = "evo", "/home/evo"
    if sh.vfs.isfile("/etc/environment"):
        for ln in sh.vfs.lines("/etc/environment"):
            ln = ln.strip()
            if ln[:5] == "USER=" and ln[5:] != "root":
                name = ln[5:]
            elif ln[:5] == "HOME=":
                home = ln[5:]
    return name, home


def table(sh):
    # {name: (number, home)}
    name, home = first(sh)
    out = {"root": (0, "/root"), name: (1000, home)}
    if not sh.vfs.isfile(PASSWD):
        who = sh.k.env.get("USER", name)
        if who not in out:              # (somebody set $USER by hand)
            out[who] = 1000, sh.k.env.get("HOME", home)
    else:
        for ln in sh.vfs.lines(PASSWD):
            f = ln.split(":")
            if len(f) > 5 and f[2].isdigit():
                out[f[0]] = int(f[2]), f[5]
    return out


def me(sh):
    return getattr(sh.k, "who", None) or sh.k.env.get("USER", "evo")


def apply(sh):
    # who the filesystem thinks is asking
    sh.vfs.uid = table(sh).get(me(sh), (1000,))[0] if sh.vfs.isfile(PASSWD) else 0


def wheel(sh):
    # those who may use sudo
    if sh.vfs.isfile(GROUP):
        for ln in sh.vfs.lines(GROUP):
            if ln[:6] == "wheel:":
                return ln.split(":")[-1].split(",")
    return [first(sh)[0]]


def become(sh, name):
    # -> what leave() needs to go back
    env = sh.k.env
    keep = getattr(sh.k, "who", None), env.get("USER"), env.get("HOME"), sh.vfs.uid, sh.cwd
    sh.k.who = env["USER"] = name
    env["HOME"] = table(sh)[name][1]
    apply(sh)
    return keep


def leave(sh, keep, cwd=False):
    env = sh.k.env
    sh.k.who, user, home = keep[:3]
    for n, v in (("USER", user), ("HOME", home)):
        if v is None:
            env.pop(n, None)
        else:
            env[n] = v
    apply(sh)
    if cwd:
        sh.cwd = keep[4] if sh.vfs.isdir(keep[4]) else "/"


def cmd_su(sh, args, sure=False):
    # sure: sudo asked already
    login = False
    cmd = None
    name = "root"
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-", "-l"):
            login = True
        elif a == "-c" and i < len(args):
            cmd = args[i]
            i += 1
        elif a[:1] == "-":
            sh.err("usage: su [-] [-c COMMAND] [USER]")
            return 1
        else:
            name = a
    if name not in table(sh):
        sh.err("su: user " + name + " does not exist or the user entry does not contain all the required fields")
        return 1
    if not sure and sh.vfs.isfile("/etc/shadow"):
        from A84LO import su
        if not su(sh, name):
            return 1
    keep = become(sh, name)
    if login and sh.vfs.isdir(sh.k.env["HOME"]):
        sh.cwd = sh.k.env["HOME"]
    if cmd is None and sh._depth == 0:
        if getattr(sh, "su", None) is None:
            sh.su = []
        sh.su.append(keep)              # `exit` goes back (A84EN)
        return 0
    try:
        return sh.run_script([cmd or ""], ["su"])
    finally:
        leave(sh, keep, True)


def cmd_sudo(sh, args):
    name = "root"
    if args == ["-k"]:
        sh.k.sudo_ok = None             # (A84LO: ask again)
        return 0
    if args[:1] == ["-u"] and len(args) > 1:
        name = args[1]
        args = args[2:]
    if args == ["-l"]:
        if sh.vfs.uid and me(sh) not in wheel(sh):
            sh.out("User " + me(sh) + " is not allowed to run sudo on " + sh.k.hostname() + ".\n")
            return 1
        sh.out("User " + me(sh) + " may run the following commands on " + sh.k.hostname() + ":\n    (ALL) ALL\n")
        return 0
    if args[:1] in (["-i"], ["-s"]):
        args = ["su"] + (["-"] if args[0] == "-i" else []) + [name]
    if not args:
        sh.err("usage: sudo [-u USER] COMMAND | -i | -l")
        return 1
    if name not in table(sh):
        sh.err("sudo: unknown user " + name)
        return 1
    if sh.vfs.uid and me(sh) not in wheel(sh):
        sh.err(me(sh) + " is not in the sudoers file.")
        return 1
    if sh.vfs.isfile("/etc/shadow"):
        from A84LO import sudo
        if not sudo(sh):
            return 1
    if args[0] == "su":
        return cmd_su(sh, args[1:], True)
    keep = become(sh, name)
    sh.k.env["SUDO_USER"] = keep[1] or "evo"
    try:
        return sh.call(args)
    finally:
        sh.k.env.pop("SUDO_USER", None)
        leave(sh, keep)


def groups(sh, name):
    return [name] + (["wheel"] if name in wheel(sh) else [])


def cmd_id(sh, args):
    what = [a for a in args if a[:1] == "-"]
    name = [a for a in args if a[:1] != "-"]
    name = name[0] if name else me(sh)
    t = table(sh)
    if name not in t:
        sh.err("id: '" + name + "': no such user")
        return 1
    n = str(t[name][0])
    if what:
        sh.out((name if "n" in what[0] else n) + "\n")
        return 0
    sh.out("uid=" + n + "(" + name + ") gid=" + n + "(" + name + ") groups=" + n + "(" + name + ")"
           + (",998(wheel)" if name in wheel(sh) else "") + "\n")
    return 0


def cmd_groups(sh, args):
    name = args[0] if args else me(sh)
    if name not in table(sh):
        sh.err("groups: '" + name + "': no such user")
        return 1
    sh.out(" ".join(groups(sh, name)) + "\n")
    return 0


def cmd_who(sh, args):
    sh.out(me(sh) + "  tty1\n")


def write(sh, users, admins):
    # root and evo alone, without passwords: no files, as at first
    v = sh.vfs
    if len(users) < 3 and not v.isfile("/etc/shadow"):
        for p in (PASSWD, GROUP):
            if v.isfile(p):
                v.remove(p)
        return
    v.write(PASSWD, "".join([n + ":x:" + str(users[n][0]) + ":" + str(users[n][0]) + "::" + users[n][1] + ":/bin/ash\n"
                             for n in sorted(users, key=lambda n: users[n][0])]))
    v.write(GROUP, "root:x:0:\nwheel:x:998:" + ",".join(admins) + "\n")


def cmd_useradd(sh, args):
    admin = False
    names = []
    i = 0
    while i < len(args):
        if args[i] == "-G" and i + 1 < len(args):
            admin = args[i + 1] == "wheel"
            i += 1
        elif args[i] not in ("-m", "-mG"):
            names.append(args[i])
        else:
            admin = admin or args[i] == "-mG"
        i += 1
    users = table(sh)
    if admin and len(names) == 2 and "wheel" in names:
        names.remove("wheel")
    if len(names) != 1 or names[0][:1] in ("", "-"):
        sh.err("usage: useradd [-m] [-G wheel] NAME")
        return 2
    name = names[0]
    good = name[0].isalpha() and len(name) < 33
    for c in name:
        good = good and (c in "-_0123456789" or "a" <= c <= "z")
    if not good:
        sh.err("useradd: invalid user name '" + name + "'")
        return 3
    if name in users:
        sh.err("useradd: user '" + name + "' already exists")
        return 9
    n = max([users[u][0] for u in users]) + 1
    home = "/home/" + name
    first = not sh.vfs.isfile(PASSWD)
    users[name] = n, home
    try:
        write(sh, users, wheel(sh) + ([name] if admin else []))
        if not sh.vfs.exists(home):
            sh.vfs.mkdir(home)
        sh.vfs.get(home).m = 0o700 + 4096 * n
    except VFSError as e:
        return fail(sh, "useradd", "cannot add " + name, e)
    apply(sh)
    if first:
        sh.out("Modes and owners count from now on: use sudo to change system files.\n")
    return 0


def cmd_userdel(sh, args):
    rm = args[:1] == ["-r"]
    args = args[1:] if rm else args
    users = table(sh)
    if len(args) != 1:
        sh.err("usage: userdel [-r] NAME")
        return 2
    name = args[0]
    if name not in users:
        sh.err("userdel: user '" + name + "' does not exist")
        return 6
    if name in ("root", first(sh)[0]) or name == me(sh):
        sh.err("userdel: user " + name + " is needed")
        return 8
    home = users.pop(name)[1]
    try:
        if sh.vfs.isfile("/etc/shadow"):
            sh.vfs.write("/etc/shadow", "".join([ln + "\n" for ln in sh.vfs.lines("/etc/shadow") if ln.split(":")[0] != name]))
        write(sh, users, [w for w in wheel(sh) if w != name])
    except VFSError as e:
        return fail(sh, "userdel", name, e)
    if rm and home[:6] == "/home/" and sh.vfs.isdir(home):
        sh.call(["rm", "-r", home])
    apply(sh)
    return 0


COMMANDS.update({"su": cmd_su, "sudo": cmd_sudo, "id": cmd_id, "groups": cmd_groups, "who": cmd_who,
                 "useradd": cmd_useradd, "userdel": cmd_userdel})
