# A84CE: shell-environment commands (Arch84 module). The startup files use it, then it leaves the memory until
# one of its commands is typed. Registers into A84CD.COMMANDS.

from A84PE import isname
from A84CD import COMMANDS, need


def cmd_env(sh, args):
    # env [-i] [-u NAME] [NAME=value...] [COMMAND]
    if args and args[0][:1] == "-":
        env = sh.k.env
        keep = dict(env)
        i = 0
        try:
            while i < len(args) and args[i][:1] == "-":
                a = args[i]
                i += 1
                if a == "-i" or a == "-":
                    env.clear()
                elif a[:2] == "-u" and (a[2:] or i < len(args)):
                    env.pop(a[2:] or args[i], None)
                    i += not a[2:]
                else:
                    sh.err("env: " + ("option requires an argument -- 'u'" if a == "-u" else "invalid option " + a))
                    return 125
            if i < len(args) and args[-1].find("=") > 0:        # no command: with those, the list
                for a in args[i:]:
                    n, _, v = a.partition("=")
                    env[n] = v
                i = len(args)
            return cmd_env(sh, args[i:])
        finally:
            env.clear()
            env.update(keep)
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
        for c in name[:-1] if name[-1:] == "+" and i > 0 else name:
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
            hid = name in sh.hidden
            sh.setvar(name, a[i + 1:])
            if not hid:
                sh.hidden.discard(name)
        elif name not in sh.k.env:
            sh.k.env[name] = ""
    return st


def cmd_unset(sh, args):
    # -f: functions, -v: variables; without: the variable, or else the function of that name
    o = args[0] if args and args[0][:1] == "-" else ""
    if o not in ("", "-f", "-v", "--"):
        sh.err("unset: " + o + ": invalid option")
        return 2
    for a in args[1:] if o else args:
        if o != "-f" and (a in sh.k.env or o == "-v" or "[" in a):
            if "[" in a or "\x01" in sh.k.env:
                sh.helper("A84SD").drop(sh, a)
            else:
                sh.k.env.pop(a, None)
        else:
            sh.funcs.pop(a, None)


def cmd_alias(sh, args):
    if args and args[0][:1] == "-" and args[0] != "-p":
        sh.err("alias: " + args[0] + ": invalid option")
        return 2
    if not args or args[0] == "-p":
        names = list(sh.k.aliases.keys())
        names.sort()
        for n in names:
            sh.out("alias " + n + "='" + sh.k.aliases[n].replace("'", "'\\''") + "'\n")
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


COMMANDS.update({
    "env": cmd_env, "export": cmd_export, "unset": cmd_unset,
    "alias": cmd_alias,
})
