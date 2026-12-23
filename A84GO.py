# A84GO: getopts, pushd popd dirs (Arch84 module, lazily loaded). Registers itself into COMMANDS.
from A84CD import COMMANDS, load_command


def cmd_getopts(sh, args):
    if len(args) < 2:
        sh.err("usage: getopts OPTIONS NAME [ARG...]")
        return 2
    spec, name = args[0], args[1]
    argv = args[2:] or sh.args[1:]
    quiet = spec[:1] == ":"
    v = sh.k.env.get("OPTIND", "1")
    ind = int(v) if v.isdigit() and v != "0" else 1
    at = getattr(sh, "optat", (0, 0))       # (argument, letter in it) where the last call stopped
    pos = at[1] if at[0] == ind else 1
    word = argv[ind - 1] if ind <= len(argv) else ""
    if pos == 1 and (len(word) < 2 or word[0] != "-" or word == "--"):
        if word == "--":
            ind += 1
        sh.setvar(name, "?")
        sh.setvar("OPTIND", str(ind))
        sh.optat = (0, 0)
        return 1
    c = word[pos:pos + 1]
    pos += 1
    k = spec.find(c) if c != ":" else -1
    got = None
    out = c
    if k < 0:
        out = "?"
        if quiet:
            got = c
        else:
            sh.err(sh.args[0] + ": illegal option -- " + c)
    elif spec[k + 1:k + 2] == ":":
        if pos < len(word):
            got = word[pos:]
        elif ind < len(argv):
            ind += 1
            got = argv[ind - 1]
        elif quiet:
            out, got = ":", c
        else:
            out = "?"
            sh.err(sh.args[0] + ": option requires an argument -- " + c)
        pos = len(word)
        word = ""
    if pos >= len(word):
        ind += 1
        pos = 1
    sh.optat = (ind, pos)
    sh.setvar("OPTIND", str(ind))
    sh.setvar(name, out)
    if got is None:
        sh.k.env.pop("OPTARG", None)
    else:
        sh.setvar("OPTARG", got)
    return 0


def stack(sh):
    if not hasattr(sh, "dirs"):
        sh.dirs = []
    return sh.dirs


def cmd_dirs(sh, args):
    if args == ["-c"]:
        sh.dirs = []
        return 0
    home = sh.k.env.get("HOME", "")
    all = [sh.cwd] + stack(sh)
    sh.out(" ".join(["~" + d[len(home):] if home and (d == home or d.startswith(home + "/")) else d for d in all]) + "\n")
    return 0


def go(sh, name, to):
    if sh.vfs.isdir(sh.resolve(to)):
        load_command("cd")(sh, [to])
        return True
    sh.err(name + ": " + to + ": No such file or directory")
    return False


def cmd_pushd(sh, args):
    s = stack(sh)
    old = sh.cwd
    if not args:
        if not s:
            sh.err("pushd: no other directory")
            return 1
        if not go(sh, "pushd", s[0]):
            return 1
        s[0] = old
    elif go(sh, "pushd", args[0]):
        s.insert(0, old)
    else:
        return 1
    return cmd_dirs(sh, [])


def cmd_popd(sh, args):
    s = stack(sh)
    if not s:
        sh.err("popd: directory stack empty")
        return 1
    if not go(sh, "popd", s[0]):
        return 1
    s.pop(0)
    return cmd_dirs(sh, [])


COMMANDS.update({"getopts": cmd_getopts, "pushd": cmd_pushd, "popd": cmd_popd, "dirs": cmd_dirs})
