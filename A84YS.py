# A84YS: what Arch84 itself is made of, as packages (Arch84 module, lazily loaded by pacman). tools/syspkgs.py reads
# this table too. All of them are always the same build: a build renames what its modules know of each other.
# name | what it needs besides arch84 | its modules without "A84" ("": all that no other package has) | description
import A84FS
from A84FS import VERSION

APART = "cas", "man-db", "network", "selftest"       # (OPT in A84SF: each its own piece in flash)

TABLE = """arch84|||The core: start-up, files, shell, pacman, network, basic commands
archive||AX AR AE|archive: move files to the Archive and back
bc||BC BX|bc: a calculator for very long numbers
curl||NC|wget curl ping net nc ntpdate
desktop||A0 A2 PO|startx software: the desktop and its Store
edit||ED EV|edit: the text editor
findutils||FD|find: look for files by name, size, age
gawk||AK AT AV AW AO AU AG|awk: a small language for columns of text
grep||GP|grep egrep fgrep: lines that match a pattern
less||LS|less more: look through long texts
makepkg||PK|makepkg: make packages of your own
man-db||MN M1 M2 M3|man apropos whatis: the manual pages
openssh||SS|ssh ssh-keygen ssh-copy-id: a shell or a command on another computer
sed||CS CA|sed rev: change text line by line
selftest|archive bc edit findutils gawk grep less makepkg man-db sed vm|T1 T2 T3 T4 TS TX|selftest: checks all of Arch84
vm||VM|Memory pages in lists, for programs that need more room
"""


def rows():
    # (name, needs, modules, description), one at a time
    for line in TABLE.split("\n"):
        if line:
            n, needs, mods, desc = line.split("|")
            yield n, needs.split(), mods.split(), desc
    if native():
        yield "cas", [], [], "cas edit -c plot3d: algebra"
        yield "network", [], [], "The calculator's own signed network, with a firewall"


def native():
    # in flash all but three parts are one piece (OPT in A84SF)
    return hasattr(A84FS.TI, "part")


def here(name):
    # is this part installed?
    if native() and name in APART and here("archiso"):
        from A84SF import there
        return there(name)
    return " " + name + " " not in A84FS.LEFT


def part(name):
    # is it a part of the system that is installed?
    return bool(find(name)) and here(name)


def having(command):
    # which package has this command? None: none of the system's
    from A84CD import AWAY, LAZY, COMMANDS
    for line in AWAY.split("\n"):
        if " " + command + " " in line:
            return line.split(" ")[0]
    if find(command):           # (selftest: its command is one of arch84, which loads the rest)
        return command
    if command not in LAZY:
        return "arch84" if command in COMMANDS and command.isalpha() else None
    m = LAZY[command][3:5]
    for n, needs, mods, desc in rows():
        if m in mods:
            return n
    return "arch84"


def find(name):
    # -> what A84PD.db_read gives for a package, with its modules; None when it is not part of the system
    for n, needs, mods, desc in rows():
        if n == name:
            return {"name": n, "version": VERSION, "desc": desc, "depends": needs if n == "arch84" else ["arch84"] + needs,
                    "modules": mods}
    return None


def missing(name):
    # why pacman cannot install or remove it
    return "needs " + name + ": pacman -S " + name if find(name) else "target not found: " + name


def change(sh, op, names):
    # pacman -S, -R of parts of the system: they are programs, so the computer brings them (A84PU), after pacman has ended.
    # -> False when none of the names is a part
    from A84PD import requirers
    from A84PM import PkgError
    from A84PX import SURE
    other = [n for n in names if not find(n)]
    if len(other) == len(names):
        return False
    if other:
        raise PkgError("parts of the system are changed on their own, without " + " ".join(other))
    left = [r[0] for r in rows() if not here(r[0])]
    was = list(left)
    if native() and op != "S":
        if A84FS.TI.part() is None:
            raise PkgError("the system cannot be changed here")
        for n in names:
            if n not in APART:
                raise PkgError(n + " is in the core, which is one piece")
    if op == "S":
        want = list(names)
        for n, needs, mods, desc in rows():
            if n in names:
                want += needs
        for n in names:
            if n not in left:
                sh.out(n + " is up to date\n")
        left = [n for n in left if n not in want]
    else:
        for n in names:
            if n in left:
                raise PkgError("target not found: " + n)
            for d in requirers(sh.vfs, n):
                raise PkgError(n + " is required by " + d)
        left += names
        for n, needs, mods, desc in rows():
            for d in needs:
                if d in names and n not in left:
                    raise PkgError(d + " is required by " + n)
    if left != was:
        if sh._starting or sh._depth:
            raise PkgError("the system can only be changed from the prompt")
        sh.out(("Packages: " + " ".join([n for n in was if n not in left]) if op == "S" else
                "Without: " + " ".join(names) + ("" if native() else "\nTheir programs stay in the Archive until you delete them there.")) + "\n")
        later(sh, SURE[0], False, left)
    return True


def closed(vfs, want):
    # these parts, what they need, and what installed packages need: in the order of the table
    from A84PD import requirers
    want = list(want)
    for n, needs, mods, desc in rows():
        if n != "arch84" and n not in want and requirers(vfs, n):
            want.append(n)
    for i in range(3):              # (a part that needs one that needs one)
        for n, needs, mods, desc in rows():
            if n in want:
                want += [d for d in needs if d not in want]
    return [r[0] for r in rows() if r[0] in want]


def setup(sh, want, sure):
    # archinstall, pacstrap: the core and exactly these. -> False when that is what there is
    from A84PM import PkgError
    want = closed(sh.vfs, want)
    left = [r[0] for r in rows() if r[0] != "arch84" and r[0] not in want]
    if here("archiso") and left == [r[0] for r in rows() if not here(r[0])]:
        return False
    if sh._starting or sh._depth:
        raise PkgError("the system can only be changed from the prompt")
    later(sh, sure, False, left)
    return True


def later(sh, *how):
    # A84PU.follow, at the next prompt. The updater does not fit beside pacman or archinstall, and a function of this
    # module would keep them all in memory: this one has globals of its own. u: sudo is over by then, but root asked for it
    g = {"sh": sh, "how": how, "u": sh.vfs.uid}
    exec("def go():\n v = sh.vfs\n o = v.uid\n v.uid = u\n del sh.prompt\n from A84CD import evict\n evict()\n try:\n"
         "  try:\n   import A84PU\n   A84PU.follow(sh, *how)\n"
         "  except MemoryError:\n   sh.err('error: not enough memory: not updated')\n  return sh.prompt()\n finally:\n  v.uid = o\n", g)
    sh.prompt = g["go"]


def which(sh, cmd):
    # pacman -F: which packages have this command?
    from A84PD import remote_rows
    n = having(cmd)
    if n:
        sh.out(n + " " + VERSION + "\n    " + cmd + "\n")
    st = 0 if n else 1
    for r in remote_rows(sh.vfs):
        if cmd in r[9].split(" "):
            sh.out(r[0] + " " + r[1] + "\n    /usr/bin/" + cmd + "\n")
            st = 0
    return st


def show(sh, m, mods):
    # one line of pacman -Q, or its -Qi, -Ql
    if "l" in mods:
        for x in m["modules"]:
            sh.out(m["name"] + " A84" + x + "\n")
    elif "i" in mods:
        sh.out("Name        : " + m["name"] + "\nVersion     : " + VERSION + "\nDescription : " + m["desc"] + "\nDepends On  : "
               + (" ".join(m["depends"]) or "None") + "\nRepository  : system (pacman -Syu)\n")
    else:
        sh.out(m["name"] + " " + VERSION + "\n")
