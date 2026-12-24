# A84CE: shell-environment commands (Arch84 module). The startup files use it, then it leaves the memory until
# one of its commands is typed. Registers into A84CD.COMMANDS.

from A84PE import isname
from A84CD import COMMANDS, need


def cmd_history(sh, args):
    if args and args[0] == "-c":
        while sh.k.history:
            sh.k.history.pop()
        sh.k.hist_new = True
        return
    h = sh.k.history
    n = len(h)
    if args:
        try:
            n = int(args[0])
        except ValueError:
            sh.err("history: " + args[0] + ": numeric argument required")
            return 1
    for i in range(max(0, len(h) - n), len(h)):
        sh.out(str(i + 1) + "  " + h[i] + "\n")


def cmd_env(sh, args):
    # env [NAME=value...] [COMMAND]
    i = 0
    while i < len(args) and args[i].find("=") > 0:
        i += 1
    if i < len(args):
        sh.run_words((args[i:], args[:i]))
        return sh.status
    names = list(sh.k.env.keys())
    names.sort()
    for n in names:
        if n in sh.hidden:
            continue
        sh.out(n + "=" + sh.k.env[n] + "\n")


def cmd_export(sh, args):
    if not args:
        return cmd_env(sh, args)
    st = 0
    for a in args:
        i = a.find("=")
        name = a
        if i >= 0:
            name = a[:i]
        ok = name != "" and not ("0" <= name[0] <= "9")
        for c in name:
            if not isname(c):
                ok = False
        if not ok:
            sh.err("export: '" + a + "': not a valid identifier")
            st = 1
        else:
            sh.hidden.discard(name)
        if not ok:
            pass
        elif i >= 0:
            sh.k.env[name] = a[i + 1:]
        elif name not in sh.k.env:
            sh.k.env[name] = ""
    return st


def cmd_unset(sh, args):
    for a in args:
        sh.k.env.pop(a, None)


def cmd_alias(sh, args):
    if not args:
        names = list(sh.k.aliases.keys())
        names.sort()
        for n in names:
            sh.out("alias " + n + "='" + sh.k.aliases[n] + "'\n")
        return
    for a in args:
        i = a.find("=")
        if i <= 0:
            if a in sh.k.aliases:
                sh.out("alias " + a + "='" + sh.k.aliases[a] + "'\n")
            else:
                sh.err("alias: " + a + ": not found")
                return 1
        else:
            sh.k.aliases[a[:i]] = a[i + 1:]


def cmd_unalias(sh, args):
    if not need(sh, "unalias", args):
        return 1
    st = 0
    for a in list(sh.k.aliases) if args[0] == "-a" else args:
        if a in sh.k.aliases:
            del sh.k.aliases[a]
        else:
            sh.err("unalias: " + a + ": not found")
            st = 1
    return st


COMMANDS.update({
    "history": cmd_history, "env": cmd_env, "export": cmd_export, "unset": cmd_unset,
    "alias": cmd_alias, "unalias": cmd_unalias,
})
