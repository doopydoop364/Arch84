# A84C2: true false (Arch84 module, lazily loaded). Registers itself into COMMANDS.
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


COMMANDS.update({"true": cmd_true, "false": cmd_false})
