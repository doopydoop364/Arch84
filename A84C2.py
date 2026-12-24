# A84C2: true false arch tty logout builtin help (Arch84 module, lazily loaded). Registers itself into COMMANDS.
from A84FS import VERSION
from A84CD import COMMANDS, all_commands


def cmd_true(sh, args):
    return 0


def cmd_false(sh, args):
    return 1


def asked(sh, words):
    # NAME --help: its page
    n = words[0]
    if n not in sh.funcs and n != "echo" and n in all_commands():
        return ["man", n]
    return words


def cmd_arch(sh, args):
    sh.out("evo\n")


def cmd_tty(sh, args):
    sh.out("/dev/tty\n")


def cmd_logout(sh, args):
    return sh.call(["exit"] + args)


def cmd_builtin(sh, args):
    if args and args[0] not in all_commands():
        sh.err("builtin: " + args[0] + ": not a shell builtin")
        return 1
    return sh.call(["command"] + args) if args else 0


def cmd_help(sh, args):
    if args:
        return sh.call(["man"] + args)      # help COMMAND = man COMMAND
    names = all_commands()
    names.sort()
    sh.out("Arch84 " + VERSION + " commands:\n" + " ".join(names) + "\n")


COMMANDS.update({"true": cmd_true, "false": cmd_false, "arch": cmd_arch, "tty": cmd_tty, "logout": cmd_logout, "builtin": cmd_builtin,
                 "help": cmd_help})
