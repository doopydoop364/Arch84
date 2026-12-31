# A84MN: `man` - the manual pages (Arch84 module, lazily loaded; unloads itself after use).
# GENERATED from docs/manpages.txt by tools/genman.py - edit that file, not this one.
# The pages are in A84M1 ..., only the one that is asked for is loaded.
from A84CD import COMMANDS, all_commands, roomy, unload

PARTS = ("A84M1", "A84M2", "A84M3")
FIRST = ('getopts', 'setenv')         # the first page of each part but the first


def find(name):
    i = 0
    while i < len(FIRST) and name >= FIRST[i]:
        i += 1
    for chunk in roomy(PARTS[i]).PAGES:
        i = chunk.find(name + "\t")
        while i >= 0:
            if i == 0 or chunk[i - 1] == "\n":
                j = chunk.find("\n", i)
                return chunk[i:j].split("\t")
            i = chunk.find(name + "\t", i + 1)
    return None


def cmd_man(sh, args):
    try:
        return run(sh, args)
    except ImportError:
        sh.err("man is not installed: pacman -S man-db")
        return 1
    finally:
        unload("man", "A84MN", *PARTS)


def run(sh, args):
    if not args or args[0][:1] == "-" and args[0] != "-k" or args[0] == "-k" and len(args) != 2:
        sh.err("usage: man COMMAND | man -k WORD")
        return 1
    if args[0] == "-k":
        word = args[1]
        hit = False
        for part in PARTS:
            for chunk in roomy(part).PAGES:
                for line in chunk.split("\n"):
                    if line != "" and word in line:
                        f = line.split("\t")
                        sh.out(f[0] + " - " + f[2][:40] + "\n")
                        hit = True
            unload("", part)
        if not hit:
            sh.err("man: nothing appropriate: " + word)
            return 1
        return 0
    st = 0
    for name in args:
        page = find(name)
        if page is None:
            d = None if name in all_commands() else packaged(sh, name)
            if d:
                sh.out(name + " - " + d + "\n")
                continue
            sh.err("man: no manual entry for " + name)
            st = 16
            continue
        sh.out(page[0] + " - " + page[2] + "\nusage: " + page[1] + "\n")
    return st


def packaged(sh, name):
    # the package that brought this command: what it says about itself, or None
    from A84PD import db_read, owner
    try:
        pkg = owner(sh.vfs, "/usr/bin/" + name)
        return pkg and db_read(sh.vfs, pkg, False)["desc"] + " (package " + pkg + ")"
    finally:
        unload("", "A84PD", "A84PM")


def cmd_apropos(sh, args):
    if not args:
        sh.err("apropos what?")
        return 1
    return cmd_man(sh, ["-k", args[0]])


def cmd_whatis(sh, args):
    st = 0 if args else 1
    if st:
        sh.err("whatis what?")
    try:
        for name in args:
            page = find(name)
            if page is None:
                d = packaged(sh, name)
                if d:
                    sh.out(name + " (1) - " + d + "\n")
                    continue
                sh.err(name + ": nothing appropriate.")
                st = 16
            else:
                sh.out(name + " (1) - " + page[2] + "\n")
    finally:
        unload("man", "A84MN", *PARTS)
    return st


COMMANDS.update({"man": cmd_man, "apropos": cmd_apropos, "whatis": cmd_whatis})
