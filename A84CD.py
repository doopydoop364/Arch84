# A84CD: commands (Arch84 module 7/10)

from A84FS import VERSION, VFSError


def fail(sh, cmd, arg, e):
    sh.err(cmd + ": " + arg + ": " + str(e))
    return 1


def cmd_help(sh, args):
    if args:
        return load_command("man")(sh, args)         # help COMMAND = man COMMAND
    names = all_commands()
    names.sort()
    sh.out("Arch84 " + VERSION + " commands:\n" + " ".join(names) + "\n")


def cmd_clear(sh, args):
    sh.term.clear()


def cmd_pwd(sh, args):
    sh.out(sh.cwd + "\n")


def cmd_ls(sh, args):
    show_all = False
    long = False
    paths = []
    for a in args:
        if a == "-a" or a == "-l" or a == "-la" or a == "-al":
            if a != "-l":
                show_all = True
            if a != "-a":
                long = True
        elif a.startswith("-") and len(a) > 1:
            sh.err("ls: invalid option -- '" + a[1:] + "'")
            return 2
        else:
            paths.append(a)
    if not paths:
        paths = ["."]
    st = 0
    plain = sh._sink is not None        # into a pipe or file: one plain name per line
    for p in paths:
        path = sh.resolve(p)
        node = sh.vfs.get(path)
        if node is None:
            sh.err("ls: cannot access '" + p + "': No such file or directory")
            st = 2
            continue
        if not node.is_dir:
            sh.out(p + "\n")
            continue
        if len(paths) > 1:
            sh.out(p + ":\n")
        names = []
        for n in sh.vfs.listdir(path):
            if n.startswith(".") and not show_all:
                continue
            q = path.rstrip("/") + "/" + n
            if sh.vfs.isdir(q):
                if not plain:
                    n += "/"
                if long:
                    n = "     - " + n
            elif long:
                n = pad(sh.vfs.size(q), 6) + " " + n
            names.append(n)
        if names:
            if long or plain:
                sh.out("\n".join(names) + "\n")
            else:
                sh.out("  ".join(names) + "\n")
    return st


def cmd_cd(sh, args):
    if args:
        target = args[0]
    else:
        target = "~"
    if target == "-":
        target = sh.k.env.get("OLDPWD", "")
        if target == "":
            sh.err("cd: OLDPWD not set")
            return 1
        sh.out(target + "\n")
    path = sh.resolve(target)
    node = sh.vfs.get(path)
    if node is None:
        sh.err("cd: " + target + ": No such file or directory")
        return 1
    if not node.is_dir:
        sh.err("cd: " + target + ": Not a directory")
        return 1
    sh.setvar("OLDPWD", sh.cwd)
    sh.cwd = path


def need(sh, cmd, args):
    if not args:
        sh.err(cmd + ": missing operand")
        return False
    return True


def cmd_mkdir(sh, args):
    parents = "-p" in args
    args = [a for a in args if a != "-p"]
    if not need(sh, "mkdir", args):
        return 1
    st = 0
    for a in args:
        try:
            p = sh.resolve(a)
            if parents:
                cur = ""
                for part in p.split("/")[1:]:
                    cur += "/" + part
                    if not sh.vfs.exists(cur):
                        sh.vfs.mkdir(cur)
                    elif not sh.vfs.isdir(cur):
                        raise VFSError("Not a directory")
            else:
                sh.vfs.mkdir(p)
        except VFSError as e:
            st = fail(sh, "mkdir", "cannot create directory '" + a + "'", e)
    return st


def cmd_touch(sh, args):
    if not need(sh, "touch", args):
        return 1
    st = 0
    for a in args:
        try:
            sh.vfs.touch(sh.resolve(a))
        except VFSError as e:
            st = fail(sh, "touch", "cannot touch '" + a + "'", e)
    return st


def cmd_cat(sh, args):
    if not args and (sh.stdin is not None or hasattr(sh.term, "cancelled")):
        args = ["-"]
    if not need(sh, "cat", args):
        return 1
    st = 0
    for a in args:
        try:
            for line in sh.lines(a):    # streamed: never the whole file
                sh.out(line + "\n")
        except VFSError as e:
            st = fail(sh, "cat", a, e)
    return st


def cmd_echo(sh, args):
    nl = "\n"
    esc = False
    while args and args[0] in ("-n", "-e", "-E", "-ne", "-en"):
        if "n" in args[0]:
            nl = ""
        esc = esc or "e" in args[0]
        args = args[1:]
    text = " ".join(args)
    if esc:
        text = sh.helper("A84SP").unescape(text)
    sh.out(text + nl)


def pad(v, w):
    s = str(v)
    return " " * (w - len(s)) + s


def join(a, b):
    if a.endswith("/"):
        return a + b
    return a + "/" + b


COMMANDS = {
    "help": cmd_help, "clear": cmd_clear, "pwd": cmd_pwd, "ls": cmd_ls,
    "cd": cmd_cd, "mkdir": cmd_mkdir, "touch": cmd_touch, "cat": cmd_cat,
    "echo": cmd_echo,
}


# Commands that live in lazily loaded modules: known by name only, loaded on first use, so they cost
# nothing until you run one. One line per module: its name without "A84", then its commands, each with a
# space on both sides. (One string, not a table: it is always in memory.)
MODS = ("C2 true false find \n"
        "CE history env export unset alias unalias \n"
        "GP grep egrep fgrep \n"
        "C3 sort wc basename dirname \n"
        "C4 du df free mount umount uptime \n"
        "C5 date reboot poweroff \n"
        "C6 uniq tee \n"
        "EV edit \n"
        "PX pacman \n"
        "PK makepkg \n"
        "AX archive \n"
        "FK fsck \n"
        "C7 uname whoami hostname which keys selftest \n"
        "C8 cut tr nl seq \n"
        "C9 test [ expr \n"
        "MN man \n"
        "CA sed rev \n"
        "CB printenv setenv unsetenv \n"
        "CG rm rmdir cp mv head tail \n"
        "NF neofetch \n"
        "NC wget curl ping net ntpdate \n"
        "SB : . source read local return break continue shift set eval let sh type command \n"
        "PY python \n"
        "LS less more \n"
        "GO getopts pushd popd dirs \n"
        "SP printf sleep yes time xargs watch sudo \n")
BAK = __name__[5:]          # "BAK" in the backup copy of the system (deploy.py), whose modules end so


def mods():
    # (module, its commands) one at a time: evict() runs when there is hardly any memory
    i = 0
    while i < len(MODS):
        j = MODS.find("\n", i)
        yield "A84" + MODS[i:i + 2] + BAK, MODS[i + 3:j - 1].split(" ")
        i = j + 1


class Lazy:
    # dict-like view of MODS: name -> module
    def __getitem__(self, name):
        i = MODS.find(" " + name + " ")
        if i < 0 or " " in name:
            raise KeyError(name)
        i = MODS.rfind("\n", 0, i) + 1
        return "A84" + MODS[i:i + 2] + BAK

    def __contains__(self, name):
        return " " not in name and MODS.find(" " + name + " ") >= 0

    def __iter__(self):
        return iter(self.keys())

    def keys(self):
        out = []
        for m, names in mods():
            out.extend(names)
        return out


LAZY = Lazy()


def all_commands():
    names = list(COMMANDS.keys())
    for n in LAZY.keys():
        if n not in COMMANDS:
            names.append(n)
    return names


# library modules the lazy commands import; evicted together with them
HELPERS = "RM RE CS SX SM SV SG SL SR CP CY CM SW PN NT NS PM PG PS PQ PD PI PR PB PU PL AI AR AE ED TR TK"


def unload(command, *gone):
    # a rarely used command drops its own modules when it finishes, so the RAM it
    # freed (archive) is not immediately spent on its code
    import sys
    import gc
    COMMANDS.pop(command, None)
    for m, names in mods():
        if m in gone:
            for n in names:
                COMMANDS.pop(n, None)
    for m in gone:
        b = sys.modules.pop(m, None)
        # merged with others at boot (tools/bundle.py): its names go, the others stay
        for n in getattr(b, "_once", {}).pop(m, ()):
            delattr(b, n)
    gc.collect()


def evict(keep=()):
    # Lazy command modules stay resident once loaded. When the heap is too full to
    # compile the next one, drop them all (they reload on demand) and collect. keep: modules in use
    import sys
    import gc
    gone = 0
    for m, names in mods():
        if m in keep:
            continue
        for n in names:
            COMMANDS.pop(n, None)
        if m in sys.modules:
            del sys.modules[m]
            gone += 1
    for m in HELPERS.split(" "):
        m = "A84" + m + BAK
        if m in sys.modules and m not in keep:
            del sys.modules[m]
            gone += 1
    gc.collect()
    return gone


def load_command(name):
    # the command function, importing its module first if needed (None if unknown)
    if name not in COMMANDS and name in LAZY:
        need = 52000 if name == "pacman" or name == "makepkg" else 30000 if name == "sed" else 0
        if need:
            # large: the other commands go first (they load again when used). A failed try leaves crumbs, and costs seconds
            import gc
            if hasattr(gc, "mem_free") and gc.mem_free() < need:
                evict()
        if name == "sed":
            from A84KN import together
            together("A84BA", 26000, "A84CS", "A84CA")
        try:
            __import__(LAZY[name])
        except MemoryError:
            # MicroPython keeps a module that ran out of memory half-built in sys.modules:
            # evict() drops those too, so the retry starts clean (and so does a later try)
            evict()
            try:
                __import__(LAZY[name])
            except MemoryError:
                evict()
                raise
    return COMMANDS.get(name)
