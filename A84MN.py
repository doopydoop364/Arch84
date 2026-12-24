# A84MN: `man` - the manual pages (Arch84 module, lazily loaded; unloads itself after use).
# GENERATED from docs/manpages.txt by tools/genman.py - edit that file, not this one.
# The pages are in A84M1 ..., only the one that is asked for is loaded.
from A84FS import VERSION
from A84CD import COMMANDS, all_commands, roomy, unload

PARTS = ("A84M1", "A84M2", "A84M3")
FIRST = ('grep', 'shift')         # the first page of each part but the first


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
            if name in all_commands():
                sh.err("man: no manual page for " + name)
            else:
                sh.err("man: no such command: " + name)
            st = 1
            continue
        sh.out(page[0] + " - " + page[2] + "\nusage: " + page[1] + "\n")
    return st


def cmd_help(sh, args):
    if args:
        return cmd_man(sh, args)            # help COMMAND = man COMMAND
    names = all_commands()
    names.sort()
    sh.out("Arch84 " + VERSION + " commands:\n" + " ".join(names) + "\n")


COMMANDS["man"] = cmd_man
COMMANDS["help"] = cmd_help
