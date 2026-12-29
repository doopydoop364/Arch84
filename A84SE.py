# A84SE: trap, exec and set -o (Arch84 module, lazily loaded)
from A84CD import COMMANDS

NAMES = ("EXIT", "HUP", "INT", "QUIT", "ERR", "TERM")
NUMBERS = {"0": "EXIT", "1": "HUP", "2": "INT", "3": "QUIT", "15": "TERM"}
LONG = (("errexit", "e"), ("nounset", "u"), ("pipefail", "p"), ("xtrace", "x"))


def fire(sh, name):
    # run what `trap` keeps for EXIT, INT or ERR -> whether there was something
    code = sh.traps.get(name)
    if code is None:
        return False
    if name == "EXIT":
        sh.traps.pop(name)
    if code and not sh._trap:
        keep = (sh.status, sh._jump)
        sh._trap = True
        sh._jump = ""
        try:
            sh.execute(code)
            sh.flush_out()
        finally:
            sh._trap = False
            if sh._jump != "exit":          # (exit N in a trap is the status of the script)
                sh.status, sh._jump = keep
    return True


def cmd_trap(sh, args):
    if args[:1] == ["--"]:
        args = args[1:]
    if args == ["-l"]:
        sh.out(" ".join(NAMES) + "\n")
        return 0
    if not args or args[0] == "-p":
        for n in NAMES:
            if n in sh.traps and (len(args) < 2 or n in args or "SIG" + n in args):
                sh.out("trap -- '" + sh.traps[n].replace("'", "'\\''") + "' " + ("" if n in ("EXIT", "ERR") else "SIG") + n + "\n")
        return 0
    code = args[0]
    if len(args) == 1:                      # trap INT: as trap - INT
        code = "-"
        args = ["-"] + args
    st = 0
    for a in args[1:]:
        n = a.upper()
        n = NUMBERS.get(n, n[3:] if n[:3] == "SIG" else n)
        if n not in NAMES:
            sh.err("trap: " + a + ": invalid signal specification")
            st = 1
        elif code == "-":
            sh.traps.pop(n, None)
        else:
            sh.traps[n] = code
            if n == "ERR":
                sh.traps["@"] = sh._apart    # (for failed())
    return st


def cmd_exec(sh, args):
    # exec COMMAND: instead of the rest of the script. exec > FILE: from here on
    if not args:
        sh._keep = True
        return 0
    if sh._depth:
        sh.traps.pop("EXIT", None)          # (the shell that would run it is gone)
    sh.call(args)
    if sh._depth:
        sh._jump = "exit"
    return sh.status


def option(sh, on, name):
    # set -o NAME, set +o NAME; without a name: the list
    if name is None:
        for n, c in LONG:
            sh.out(n + " " * (16 - len(n)) + ("on" if c in sh.opts else "off") + "\n")
        return 0
    for n, c in LONG:
        if n == name:
            sh.opts = sh.opts.replace(c, "") + (c if on else "")
            return 0
    sh.err("set: " + name + ": invalid option name")
    return 2


COMMANDS.update({"trap": cmd_trap, "exec": cmd_exec})
