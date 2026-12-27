# A84TH: theme, the colours of the terminal and the desktop (Arch84 module, lazily loaded; at the start by A84BT when
# there is an /etc/theme). The background stays black.
import A84GX
from A84CD import COMMANDS, fail
from A84FS import VFSError

FILE = "/etc/theme"
# green red yellow blue magenta cyan white
THEMES = """arch 00c800 eb3c3c e6c800 5a96ff c850dc 00bec8 e1e1e1
dracula 50fa7b ff5555 f1fa8c bd93f9 ff79c6 8be9fd f8f8f2
gruvbox b8bb26 fb4934 fabd2f 83a598 d3869b 8ec07c ebdbb2
nord a3be8c bf616a ebcb8b 81a1c1 b48ead 88c0d0 e5e9f0
solarized 859900 dc322f b58900 268bd2 d33682 2aa198 eee8d5
matrix 00ff41 ff5555 b4ff00 00b43c 64ff96 00dc82 b4ffb4"""


def names():
    return [ln.split(" ")[0] for ln in THEMES.split("\n")]


def current(vfs):
    if vfs.isfile(FILE):
        for ln in vfs.lines(FILE):
            if ln.strip() in names():
                return ln.strip()
    return "arch"


def use(name):
    # -> is there such a theme?
    for ln in THEMES.split("\n"):
        w = ln.split(" ")
        if w[0] == name:
            for i in range(7):
                n = int(w[i + 1], 16)
                A84GX.COL["grybmnw"[i]] = n >> 16, n >> 8 & 255, n & 255
            return True
    return False


def choose(sh, name):
    # for good. Raises VFSError
    sh.vfs.write(FILE, name + "\n")
    use(name)


def cmd_theme(sh, args):
    if len(args) > 1 or args and args[0][:1] == "-":
        sh.err("usage: theme [NAME]")
        return 2
    if not args:
        now = current(sh.vfs)
        for n in names():
            sh.out(("* " if n == now else "  ") + n + "\n")
        return 0
    if args[0] not in names():
        sh.err("theme: no theme '" + args[0] + "': " + " ".join(names()))
        return 1
    try:
        choose(sh, args[0])
    except VFSError as e:
        return fail(sh, "theme", FILE, e)
    return 0


COMMANDS["theme"] = cmd_theme
