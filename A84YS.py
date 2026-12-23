# A84YS: what Arch84 itself is made of, as packages (Arch84 module, lazily loaded by pacman). tools/syspkgs.py reads
# this table too. All of them are always the same build: a build renames what its modules know of each other.
# name | what it needs besides arch84 | its modules without "A84" ("": all that no other package has) | description
from A84FS import VERSION

TABLE = """arch84|||The core: start-up, files, shell, pacman, network, basic commands
archive||AX AR AE|archive: move files to the Archive and back
bc||BC BX|bc: a calculator for very long numbers
curl||NC|wget curl ping net ntpdate
desktop||XS XD|startx: the desktop
edit||ED EV|edit: the text editor
findutils||FD|find: look for files by name, size, age
gawk||AK AT AV AW AO AU AG|awk: a small language for columns of text
grep||GP|grep egrep fgrep: lines that match a pattern
less||LS|less more: look through long texts
makepkg||PK|makepkg: make packages of your own
man-db||MN M1 M2 M3|man: the manual pages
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


def having(command):
    # which package has this command? None: none of the system's
    from A84CD import LAZY, COMMANDS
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
    return name + " is part of the system (pacman -Syu)" if find(name) else "target not found: " + name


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
