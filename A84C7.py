# A84C7: uname whoami hostname which keys selftest (Arch84 module, loaded on first use;
# split from A84CE so the always-resident part stays small). Registers itself into COMMANDS.
from A84FS import BUILD, VERSION, StorageError, VFSError
from A84CD import COMMANDS, LAZY, fail, need


def cmd_uname(sh, args):
    # -s name, -n host, -r release, -v build, -m machine, -o what it runs on: always in this order
    what = {"s": "Arch84", "n": sh.k.hostname(), "r": VERSION, "v": BUILD or "development", "m": "evo", "o": "Python"}
    got = ""
    for a in args:
        for c in a[1:] if a[:1] == "-" and len(a) > 1 else "?":
            if c == "a":
                got += "snrmo"
            elif c in what:
                got += c
            else:
                sh.err("uname: invalid option '" + a + "'")
                return 1
    sh.out(" ".join([what[c] for c in "snrvmo" if c in (got or "s")]) + "\n")


def cmd_whoami(sh, args):
    sh.out((sh.k.who or sh.k.env.get("USER", "evo")) + "\n")        # (not $USER, which anyone can set)


def cmd_hostname(sh, args):
    if not args or args[0][:1] == "-":
        sh.out(sh.k.hostname() + "\n")
        return
    name = args[0]
    ok = 0 < len(name) < 25 and name[-1] != "-"
    for c in name:
        if not (c.isalpha() or c.isdigit() or c == "-"):
            ok = False
    try:
        if not ok:
            raise VFSError("the specified hostname is invalid")
        sh.vfs.write("/etc/hostname", name + "\n")
    except VFSError as e:
        sh.err("hostname: " + str(e))
        return 1


def cmd_which(sh, args):
    every = args and args[0] == "-a"
    if every:
        args = args[1:]
    if not need(sh, "which", args):
        return 1
    st = 0
    for a in args:
        got = []
        if a in sh.k.aliases:
            got.append(a + ": aliased to " + sh.k.aliases[a])
        if a in COMMANDS or a in LAZY:
            got.append(a + ": shell built-in command")
        for d in sh.k.env.get("PATH", "").split(":"):
            if d != "" and (every or not got) and sh.vfs.isfile(d.rstrip("/") + "/" + a):
                got.append(d.rstrip("/") + "/" + a)
        if got:
            sh.out("\n".join(got if every else got[:1]) + "\n")
        else:
            sh.err(a + " not found in " + sh.k.env.get("PATH", ""))
            st = 1
    return st


def cmd_whereis(sh, args):
    if not need(sh, "whereis", args):
        return 1
    for a in args:
        got = [a + ":"]
        if a in COMMANDS or a in LAZY:
            got.append("built-in")
        for d in ("/bin", "/usr/bin", "/usr/local/bin"):
            if sh.vfs.isfile(d + "/" + a):
                got.append(d + "/" + a)
        sh.out(" ".join(got) + "\n")


def cmd_keys(sh, args):
    sh.out("alpha=1 letter  2nd+alpha=lock\n"
           "2nd then letter = UPPER\n"
           "mode=Tab del=bksp clear=clr\n"
           "2nd+: <=home >=end del=del\n"
           "mem=space (-)=_ stat=~\n"
           "Y=\" window' zoom$ trace> graph=\n"
           "math or trace = >  2nd+()-+={}[]\n"
           "x^=^ /*-+ . , ( )\n"
           "sin=| cos=< tan=; x^2=\\ vars=&\n"
           "2nd+: 1! 2@ 3# 5% window`\n"
           "2nd+up/down = scroll\n")


def unload_selftest():
    # the test modules (~15 KB resident) are only needed while testing: drop
    # them on the calculator so a later sync/command has the memory back
    import sys
    if getattr(sys.implementation, "name", "") == "cpython":
        return                  # desktop tests patch and re-run the module
    try:
        for m in ("A84TS", "A84T1", "A84T2", "A84T3", "A84T4", "A84TX"):
            if m in sys.modules:
                del sys.modules[m]
    except Exception:
        pass
    import gc
    gc.collect()


def cmd_selftest(sh, args):
    # runs in a sandbox shell; never touches the real filesystem
    try:
        from A84TS import selftest
    except ImportError:
        sh.err("selftest is not installed: pacman -S selftest")
        return 1
    except MemoryError:
        sh.err("selftest: out of memory loading the test modules (try reboot first)")
        return 1
    try:
        return selftest(sh, args)
    finally:
        selftest = None         # drop the last reference, then unload
        unload_selftest()


def cmd_history(sh, args):
    if args and args[0] == "-c":
        while sh.k.history:
            sh.k.history.pop()
        sh.k.hist_new = True
        return
    h = sh.k.history
    n = len(h)
    if args and args[0] == "-r":
        try:
            f = sh.resolve(args[1]) if len(args) > 1 else sh.k.hist_file()
            for line in sh.vfs.lines(f):
                sh.k.add_history(line)
        except VFSError as e:
            return fail(sh, "history", args[1] if len(args) > 1 else f, e)
        return
    if args and args[0] in ("-w", "-a"):
        try:
            sh.k.save_history()
        except (StorageError, VFSError) as e:
            return fail(sh, "history", args[0], e)
        return
    if args and args[0][:2] == "-d":
        a = args[0][2:] or (args[1] if len(args) > 1 else "")
        if not a.isdigit() or not 0 < int(a) <= n:
            sh.err("history: " + a + ": history position out of range")
            return 1
        del h[int(a) - 1]
        sh.k.hist_new = True
        return
    if args and args[0][:1] == "-":
        sh.err("history: " + args[0] + ": invalid option")
        return 2
    if args:
        try:
            n = int(args[0])
        except ValueError:
            sh.err("history: " + args[0] + ": numeric argument required")
            return 1
    for i in range(max(0, len(h) - n), len(h)):
        sh.out(str(i + 1) + "  " + h[i] + "\n")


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
    "uname": cmd_uname, "whoami": cmd_whoami, "hostname": cmd_hostname,
    "which": cmd_which, "whereis": cmd_whereis, "history": cmd_history, "unalias": cmd_unalias, "keys": cmd_keys, "selftest": cmd_selftest,
})
