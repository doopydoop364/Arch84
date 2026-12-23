# A84C2: true false (Arch84 module, lazily loaded). Registers itself into COMMANDS.
from A84CD import COMMANDS


def cmd_true(sh, args):
    return 0


def cmd_false(sh, args):
    return 1


COMMANDS.update({"true": cmd_true, "false": cmd_false})
