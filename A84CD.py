# A84CD: commands (Arch84 module 7/10)

from A84FS import VFSError, dlen, dpieces


def fail(sh, cmd, arg, e):
    sh.err(cmd + ": " + arg + ": " + str(e))
    return 1


def cmd_clear(sh, args):
    sh.term.clear()


def cmd_pwd(sh, args):
    sh.out(sh.cwd + "\n")


def cmd_ls(sh, args):
    # ls [-a] [PATH...]; everything else is in A84MD
    show_all = False
    paths = []
    for a in args:
        if a == "-a":
            show_all = True
        elif a[:1] == "-" and len(a) > 1:
            ls = roomy("A84MD").ls
            return ls(sh, args)
        else:
            paths.append(a)
    st = 0
    plain = sh._sink is not None        # into a pipe or file: one plain name per line
    for p in paths or ["."]:
        path = sh.resolve(p)
        node = sh.vfs.get(path) or sh.vfs.get(path, False)
        if node is None or p == "":
            sh.err("ls: cannot access '" + p + "': No such file or directory")
            st = 2
            continue
        if not node.is_dir:
            sh.out(p + "\n")
            continue
        if len(paths) > 1:
            sh.out(p + ":\n")
        names = [] if not show_all else [".", ".."] if plain else ["./", "../"]
        for n in sh.vfs.listdir(path):
            if n[:1] != "." or show_all:
                if not plain and sh.vfs.isdir(path.rstrip("/") + "/" + n):
                    n += "/"
                names.append(n)
        if names:
            show(sh, names, "\n" if plain else "  ")
    return st


def show(sh, names, gap, color=True):
    # names for `ls`. On the colour screen folders are blue, and no name is cut at the edge
    w = 0 if gap == "\n" or not hasattr(sh.term, "palette") else sh.term.cols
    row = ""
    n = 0
    for x in names:
        if n:
            n += 2
            if w and n + len(x) > w:
                sh.out(row + "\n")
                row = ""
                n = 0
            else:
                row += gap
        n += len(x)
        row += "\x03b" + x + "\x03w" if color and x[-1:] == "/" and n <= w else x
    sh.out(row + "\n")


def cmd_cd(sh, args):
    if len(args) > 1:
        sh.err("cd: too many arguments")
        return 1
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
    if not args or "-" in [a[:1] for a in args]:
        from A84CG import mkdir
        return mkdir(sh, args)
    st = 0
    for a in args:
        try:
            sh.vfs.mkdir(sh.resolve(a))
        except VFSError as e:
            st = fail(sh, "mkdir", "cannot create directory '" + a + "'", e)
    return st


def cmd_touch(sh, args):
    if not need(sh, "touch", args):
        return 1
    if args[0][:1] == "-":
        load_command("stat")
        from A84MO import touch
        return touch(sh, args)
    st = 0
    for a in args:
        try:
            if not a:
                raise VFSError("No such file or directory")
            sh.vfs.touch(sh.resolve(a))
        except VFSError as e:
            st = fail(sh, "touch", "cannot touch '" + a + "'", e)
    return st


def cmd_cat(sh, args):
    if not args and (sh.stdin is not None or hasattr(sh.term, "cancelled")):
        args = ["-"]
    if not need(sh, "cat", args):
        return 1
    if len(args[0]) > 1 and args[0][0] == "-":
        from A84C8 import cat
        return cat(sh, args)
    st = 0
    for a in args:
        try:
            for line, nl in ends(sh, a, True):  # streamed: never the whole file
                sh.out(line + nl)
        except VFSError as e:
            st = fail(sh, "cat", a, e)
    return st


class Rest:
    # file data (like A84BL.Ext, see dpieces): the text D without its first K characters, not copied
    def __init__(self, d, k):
        if isinstance(d, Rest):         # (one after the other must not end up inside each other)
            k += d.k
            d = d.d
        self.d = d
        self.k = k

    def __getattr__(self, a):
        if a == "n":                    # asked for each time: the file may have grown
            return dlen(self.d) - self.k
        raise AttributeError(a)

    def pieces(self):
        k = self.k
        for p in dpieces(self.d):
            if k < len(p):
                yield p[k:] if k else p
            k = max(0, k - len(p))


def ends(sh, f, cat=False):
    # the lines of FILE ("-": standard input), each with its newline: "" for a last line
    # that has none, so a copy is exact. Streamed: only the size is known ahead
    left = sh.fsize(f)                  # (before any of it is copied: tee -a f < f)
    box = sh.stdin
    it = sh.lines(f)
    out = sh._sink
    if cat and out and isinstance(out, str):
        # cat refuses a file that is its own output, unless that is still empty (cat f > f)
        if f != "-":
            node = sh.vfs.get(sh.resolve(f))
        else:
            node = box[1] if left and len(box) > 1 else None      # cat < f >> f
        if node is not None and node is sh.vfs.get(out):
            sh.flush_out()
            if dlen(node.data):
                if f == "-":
                    sh.unread(0)
                raise VFSError("input file is output file")
    for line in it:
        left -= len(line) + 1
        yield line, "\n" if left >= 0 else ""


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
    "clear": cmd_clear, "pwd": cmd_pwd, "ls": cmd_ls,
    "cd": cmd_cd, "mkdir": cmd_mkdir, "touch": cmd_touch, "cat": cmd_cat,
    "echo": cmd_echo,
}


# Commands that live in lazily loaded modules: known by name only, loaded on first use, so they cost
# nothing until you run one. One line per module: its name without "A84", then its commands, each with a
# space on both sides. (One string, not a table: it is always in memory.)
MODS = ("C2 true false arch tty logout builtin help reboot poweroff \n"
        "FD find \n"
        "AK awk \n"
        "BC bc \n"
        "ZA cas \n"
        "QB plot3d \n"
        "QC chip8 \n"
        "CE env export unset alias \n"
        "GP grep egrep fgrep \n"
        "C3 wc basename dirname \n"
        "SO sort \n"
        "C4 du df free mount umount uptime \n"
        "C5 date \n"
        "C6 uniq tee head tail \n"
        "EV edit \n"
        "PX pacman \n"
        "PH pkginst \n"
        "IN archinstall pacstrap genfstab arch-chroot \n"
        "PK makepkg \n"
        "AX archive \n"
        "FK fsck \n"
        "C7 uname whoami hostname which whereis history unalias keys selftest \n"
        "C8 cut tr nl seq \n"
        "C9 test [ expr \n"
        "MN man apropos whatis \n"
        "CA sed rev \n"
        "CB printenv setenv unsetenv \n"
        "CG rm rmdir cp mv \n"
        "NF neofetch \n"
        "TH theme \n"
        "PO software \n"
        "SI lsblk timedatectl \n"
        "US su sudo id groups who useradd userdel \n"
        "LO passwd \n"
        "QD cryptsetup \n"
        "A0 startx \n"
        "SY systemctl \n"
        "JR journalctl logger \n"
        "NC wget curl ping net nc ntpdate \n"
        "SS ssh ssh-keygen ssh-copy-id \n"
        "UN uninstall \n"
        "SD declare typeset readonly mapfile readarray \n"
        "SE trap exec \n"
        "SB : . source read local return break continue shift set eval let sh type command \n"
        "A1 python \n"
        "LS less more \n"
        "LN ln readlink \n"
        "MO stat file chmod chown \n"
        "GO getopts pushd popd dirs \n"
        "D2 snapshot \n"
        "E1 evoker \n"
        "E2 openvt chvt \n"
        "D1 autosave notify-send acpi at atq atrm \n"
        "PJ jobs fg bg wait kill \n"
        "SP printf sleep yes time timeout xargs watch \n")
AWAY = ""                   # the same for parts that are not installed, with the part's name in front (A84BO.leave)
JOBS = []                   # jobs in the background, and ended ones whose output nobody has read (A84PJ)
DAEMONS = {}                # the services that run in the job they share (A84D1): 1 until its first step
HELD = []                   # [terminal, A84IP.Talk or None]: that command asks the bridge more than once and keeps its connection (A84NT.hold)
UNSIGNED = [None, None]     # when the bridge did not know the signed network; when the prompt last said that pairing would be better (A84NT)
BUSY = []                   # what only one may use at a time: "net", "pacman" (A84NT.request, A84PX)
NOTES = []                  # messages for the next prompt (A84D1.notify)
RUN = []                    # a program that is running and must not be taken apart (awk)


def mods():
    # (module, its commands) one at a time: evict() runs when there is hardly any memory
    i = 0
    while i < len(MODS):
        j = MODS.find("\n", i)
        yield "A84" + MODS[i:i + 2], MODS[i + 3:j - 1].split(" ")
        i = j + 1


class Lazy:
    # dict-like view of MODS: name -> module
    def __getitem__(self, name):
        i = MODS.find(" " + name + " ")
        if i < 0 or " " in name:
            raise KeyError(name)
        i = MODS.rfind("\n", 0, i) + 1
        return "A84" + MODS[i:i + 2]

    def __contains__(self, name):
        return " " not in name and MODS.find(" " + name + " ") >= 0

    def keys(self):
        out = []
        for m, names in mods():
            out.extend(names)
        return out


LAZY = Lazy()


def program(name):
    # one of EVOKER 2's programs with this name (A84E1) -> the function that runs it, or None
    import time
    if hasattr(time, "apps") and "evoker" in LAZY:
        for t, d in time.apps() or ():
            if t.lower().replace(" ", "") == name.lower():
                return lambda sh, args: load_command("evoker")(sh, [name])


def unknown(name):
    # what to say when there is no such command
    i = AWAY.find(" " + name + " ")
    if i < 0 or " " in name:
        return "ash: command not found: " + name
    i = AWAY.rfind("\n", 0, i) + 1
    p = AWAY[i:AWAY.find(" ", i)]
    return "ash: " + name + " is not installed: " + ("archinstall" if " archiso " in __import__("A84FS").LEFT else "pacman -S " + p)


def all_commands():
    names = list(COMMANDS.keys())
    for n in LAZY.keys():
        if n not in COMMANDS:
            names.append(n)
    return names


# library modules the lazy commands import; evicted together with them
HELPERS = "RM RE CS SX SM SV SG SL SR CP CY CM SW PC PN NT NS PM PG PS PQ PD PI PR PB PV PU PL YS AI AR AE ED TR TK MD AT AV AW AO AU AG BX A2 M1 M2 M3 QA"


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
        if m in keep or getattr(sys.modules.get(m), "_on", 0):
            continue                    # (the desktop is running: this would stay in memory, and be loaded a second time)
        for n in names:
            COMMANDS.pop(n, None)
        if m in sys.modules:
            del sys.modules[m]
            gone += 1
    for i in range(0, len(HELPERS), 3):     # (split() would need 256 bytes in one piece, just when there is none)
        m = "A84" + HELPERS[i:i + 2]
        if m in sys.modules and m not in keep:
            if (RUN or JOBS) and hasattr(sys.modules[m], "OWN"):
                continue                # a part of the program that is running
            gone += 1
            empty(m)
    scrub()
    gc.collect()
    return gone


def scrub(n=6):
    # The GC is conservative: a stale pointer in a dead stack slot keeps what it points at alive. Running some
    # calls with fresh locals overwrites those slots first.
    a = b = c = d = e = f = g = h = 0
    if n:
        scrub(n - 1)
    return a + b + c + d + e + f + g + h


def empty(*names):
    # forget modules piece by piece, when they have a tuple OWN (their classes and globals()): one stale pointer to a
    # class would keep all its methods in memory (7 KB for A84AV)
    import sys
    import gc
    for n in names:
        b = sys.modules.pop(n, None)
        for c in getattr(b, "_once", {}).pop(n, ()):        # (part of a larger program: see unload)
            delattr(b, c)
        for c in () if JOBS else getattr(b, "OWN", ()):     # (a job may be using it)
            if isinstance(c, dict):
                c.clear()
                continue
            for k in list(getattr(c, "__dict__", ())):
                try:
                    delattr(c, k)
                except (AttributeError, TypeError):
                    pass
    b = c = k = None
    scrub()
    gc.collect()


def load_command(name):
    # the command function, importing its module first if needed (None if unknown)
    if name not in COMMANDS and name in LAZY:
        need = 52000 if name == "pacman" or name == "makepkg" else 36000 if name == "awk" else 30000 if name == "sed" else 0
        if need:
            # large: the other commands go first (they load again when used). A failed try leaves crumbs, and costs seconds
            import gc
            if hasattr(gc, "mem_free") and gc.mem_free() < need:
                evict()
        if name == "sed":
            from A84KN import together
            together("A84BA", 26000, "A84CS", "A84CA")
        roomy(LAZY[name])
        room(18000, LAZY[name])
    return COMMANDS.get(name)


def room(low, keep=""):
    # Less than this left: drop what is loaded and not in use before something runs out half-way (a script that uses
    # ten commands, in the last one). Not the block interpreter: a loop that is running would load it a second time
    import gc
    if hasattr(gc, "mem_free"):
        gc.collect()
        if gc.mem_free() < low:
            evict((keep, "A84SL", "A84SR"))


def roomy(module):
    try:
        return __import__(module)
    except MemoryError:
        # MicroPython keeps a module that ran out of memory half-built in sys.modules:
        # evict() drops those too, so the retry starts clean (and so does a later try)
        evict()
        try:
            return __import__(module)
        except MemoryError:
            evict()
            raise
