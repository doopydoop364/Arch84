# A84SF: a new version of Arch84 in flash (Arch84 module, lazily loaded by A84PU and A84KN). The calculator downloads the
# parts itself and writes them into the Archive beside those that run: there are two sets of names, MPI? and MQI?. The part
# ?X comes last and makes the set whole; the loader takes the newest whole set (native/mploader/pick.h). So nothing is
# lost if the cable is pulled or the power goes: what runs now stays until the new one has run once (tidy).
# The list of parts is signed and has the SHA-256 of each: both are checked here (A84PN), whatever computer brought them. The beginning of a part is
# written last, after that check: without it nobody takes the part for one.
import gc
import time
from A84FS import TI, VFSError

CLEANS = 0x78000
PART = 2048         # written at a time
OPT = (("cas", "C"), ("man-db", "H"), ("network", "N"), ("selftest", "K"))        # Arch84 runs without these (OPTIONAL in port/pack.c; N: native/netmod)
WITHOUT = "/var/lib/pacman/without"     # those that are not wanted


def built(p):
    # the time in the header of a part ?X
    return 0 if p is None or len(p) < 80 or p[0] == 255 else p[64] | p[65] << 8 | p[66] << 16 | p[67] << 24


def other():
    # -> (what the names of the set that does not run begin with, the time of the one that runs)
    run = TI.part() or "P"
    return "M" + ("Q" if run == "P" else "P") + "I", built(TI.part("M" + run + "IX"))


def waiting():
    # is a newer version there, that `reboot` should start?
    o, mine = other()
    return built(TI.part(o + "X")) > mine > 0


def tidy():
    # this version has started and ended well: the older one can go (what is not whole yet stays, to go on with it)
    o, mine = other()
    if 0 < built(TI.part(o + "X")) < mine:
        drop(o)


def drop(o):
    TI.part(o + "X", 0)             # (first: without it the rest is nothing)
    for c in "MPQRSTUVWYZCHNK":
        if TI.part(o + c) is not None:
            TI.part(o + c, 0)


def good(name, n, s, sha="", head=None):
    # is this part what the list says? head: how it begins, when that is not written yet. sha: its SHA-256 as well
    p = TI.part(name)
    if p is None or len(p) != n:
        return False
    k = len(head) if head else 0
    a, b = TI.adler(1, 0, head) if head else (1, 0)
    if k < n:
        a, b = TI.adler(a, b, p[k:] if k else p)
    if "%x-%x" % (b, a) != s:
        return False
    if not sha:
        return True
    from A84PN import digest_of
    h = digest_of(pieces(p, n, head), 1)
    return h is None or "".join(["%02x" % x for x in h]) == sha


def pieces(p, n, head):
    if head:
        yield head
    for k in range(len(head) if head else 0, n, PART):
        yield bytes(p[k:k + PART])


def mine(c):
    # the part of the version that runs
    return "M" + (TI.part() or "P") + "I" + c


def there(name):
    # is this optional part installed? None: it is none
    for n, c in OPT:
        if n == name:
            if TI.part() is None:       # (in a browser: no set of parts, all is in one)
                return True
            p = TI.part(mine(c))        # (whole: its letter is in the last bytes, tools/mk_xip.py)
            return p is not None and len(p) > 12 and p[len(p) - 8] == ord(c) and p[0] == 65


def unwanted(vfs):
    return vfs.read(WITHOUT).split() if vfs.isfile(WITHOUT) else []


def want(vfs, names):
    # from now on exactly these
    no = [n for n, c in OPT if n not in names]
    if no:
        if not vfs.isdir("/var/lib/pacman"):
            vfs.mkdir("/var/lib/pacman")
        vfs.write(WITHOUT, " ".join(no) + "\n")
    elif vfs.isfile(WITHOUT):
        vfs.remove(WITHOUT)


def absent(vfs):
    # wanted, but not there: after the update from a version that had them inside
    no = unwanted(vfs)
    return [n for n, c in OPT if n not in no and not there(n)]


def folder(c):
    # where a version has this optional part. The network has a list of its own: updaters until 2026-12-30 refuse one with an N
    return "net/" if c == "N" else "opt/"


def listed(lines, opt=""):
    # the list of parts, "NAME BYTES SUM SHA256" -> [(last letter, bytes, sum, SHA-256 or "")], X at the end. opt: only these optional ones
    out = []
    for ln in lines:
        w = ln.split(" ")
        if opt and len(w) > 2 and len(w[0]) == 4 and w[0][:3] == "MPI" and w[0][3] not in opt:
            continue            # (one that a later version has. Until 2026-12-30 this made the whole list a wrong one)
        if len(w) < 3 or len(w[0]) != 4 or w[0][:3] != "MPI" or w[0][3] not in (opt or "MPQRSTUVWYZX") or not 0 < int(w[1]) <= 65000:
            raise ValueError("list of parts")
        out.append((w[0][3], int(w[1]), w[2], w[3] if len(w) > 3 else ""))
    out.sort(key=lambda x: (x[0] == "X", x[0]))        # (Y and Z are packs too)
    have = [x[0] for x in out]
    if opt:
        return out
    if have[:2] != ["M", "P"] or have[-1] != "X" or len(set(have)) != len(have):
        raise ValueError("list of parts")
    return out


def load(sh, url, name, n):
    # downloads one part into the Archive -> how it begins: that is not written yet
    import A84NT
    buf = bytearray()
    st = [None, 0, b""]

    def sink(raw):
        if st[0] is None:
            st[0] = raw[0]
            raw = raw[1:]
        buf.extend(raw)
        if st[0] != 0:
            return
        while len(buf) >= PART or st[1] + len(buf) == n and buf:
            k = min(PART, len(buf))
            if st[1]:
                TI.part(name, st[1], buf[:k])
            else:
                st[2] = buf[:k]
            st[1] += k
            buf[:] = buf[k:]
    A84NT.request(sh, A84NT.OP_GET, (url + "#+").encode(), sink, 60.0, 20.0, "update")
    if st[0] != 0:
        raise A84NT.NetError(A84NT.explain(st[0] or 0, bytes(buf)))
    if st[1] != n or buf:
        raise A84NT.NetError("wrong size")
    return st[2]


def fetch(sh, url, o, todo, when=0):
    import A84NT
    from A84PN import unload
    held = A84NT.hold(sh)
    try:
        fetch_(sh, url, o, todo, when)
    finally:
        if held:
            A84NT.release()
        unload()


def fetch_(sh, url, o, todo, when):
    # when: the time that the header has to have. Every list was signed once: else an old version could be passed off as the new one
    # downloads these parts, or takes them from the version that runs when they did not change
    import A84NT
    for i in range(len(todo)):
        c, n, s, sha, at = todo[i]
        gc.collect()
        sh.k.spin("(" + str(i + 1) + "/" + str(len(todo)) + ") Arch84, " + str((n + 1023) // 1024) + " KB")
        old = mine(c)
        same = old != o + c and good(old, n, s)
        TI.part(o + c, n)
        if same:
            p = TI.part(old)
            head = bytearray(p[:PART])
            for k in range(PART, n, PART):
                TI.part(o + c, k, bytearray(p[k:k + PART]))
                sh.k.tick()
        else:
            head = load(sh, url + at + "MPI" + c, o + c, n)
        if not good(o + c, n, s, sha, head):
            raise A84NT.NetError("a part arrived damaged, or Arch84 did not sign it")
        if when and c == "X" and built(head) != when:
            raise A84NT.NetError("this is another version than the list says")
        TI.part(o + c, 0, head)


def room(sh, todo):
    need = sum([p[1] + 64 for p in todo])
    if need + 24000 <= TI.archive_free():
        return True
    have = TI.archive_free()
    try:
        while TI.archive_free() >= CLEANS:      # (a loader from before 2026-12-31 only cleans below that: it would never come to it)
            TI.part(other()[0] + "J", 60000)
            TI.part(other()[0] + "J", 0)
    except RuntimeError:
        pass
    sh.err("error: the Archive has " + str(have // 1024) + " KB free, this needs " + str(need // 1024 + 24)
           + ": type reboot, let it free the space of old saves, then try again")
    return False


def lists(sh, build, core, names):
    # -> (where the parts are, [(last letter, bytes, sum, SHA-256, folder)]), X at the end
    import A84NT
    from A84PN import mirror, ours, signed
    m = mirror(sh.vfs)
    own = ours(m)
    url = m[:m.rfind("/")] + "/sys/" + build + "/"
    out = []
    said = False
    for at in "opt/", "net/", "":
        cs = "".join([c for n, c in OPT if n in names and folder(c) == at])
        if not (cs if at else core):
            continue
        text = []
        try:
            A84NT.fetch_text(sh, url + at + "parts", text.append, 4000, "update")
        except A84NT.NetError as e:
            if at != "net/" or not core:
                raise
            sh.err("warning: the package network did not come: " + str(e))      # (a version without it. absent() finds it later, if there is one)
            continue
        text = "".join(text)
        if own:
            sig = []
            A84NT.fetch_text(sh, url + at + "parts.sig", sig.append, 1000, "signature")
            ok = signed(text, "".join(sig))
            if ok is False:
                raise A84NT.NetError("Arch84 did not sign this list of parts")
            if ok is None and hasattr(time, "net") and not said:
                said = True
                sh.err("warning: without the network part only the computer checks who signed this")
        got = [p + (at,) for p in listed(text.strip().split("\n"), cs)]
        if own and [p for p in got if len(p[3]) != 64]:
            raise ValueError("list of parts")
        out += got
    return url, out


def change(sh, build, names):
    # the optional parts shall be exactly these. They can be used at once. -> exit status
    import A84NT
    try:
        todo = [c for n, c in OPT if n in names and not there(n)]
        if todo:
            url, parts = lists(sh, build, False, names)
            todo = [p for p in parts if p[0] in todo]
            if not room(sh, todo):
                return 1
            fetch(sh, url, mine(""), todo)
        for n, c in OPT:
            if n not in names and TI.part(mine(c)) is not None:
                TI.part(mine(c), 0)
        want(sh.vfs, names)
    except (A84NT.NetError, ValueError, RuntimeError, MemoryError, VFSError) as e:
        sh.k.stop_spin()
        for n, c in OPT:
            if not there(n) and TI.part(mine(c)) is not None:
                TI.part(mine(c), 0)     # (half of it)
        sh.err("error: " + str(e))
        return 1
    sh.k.stop_spin()
    return 0


def install(sh, build):
    # -> exit status
    import A84NT
    from A84PN import unload
    o = other()[0]
    no = unwanted(sh.vfs)
    try:
        url, parts = lists(sh, build, True, [n for n, c in OPT if n not in no])
        todo = [p for p in parts if not good(o + p[0], p[1], p[2], p[3])]
        unload()
        when = int(build.split(".")[0])
        if not todo and built(TI.part(o + "X")) != when:
            raise ValueError("this is another version than the list says")
        if todo and todo[-1][0] != "X":
            todo.append(parts[-1])      # (it says that all is there: again, after the rest)
        if not room(sh, todo):
            return 1
        if todo:
            TI.part(o + "X", 0)
        for n, c in OPT:
            if c not in [p[0] for p in parts] and TI.part(o + c) is not None:
                TI.part(o + c, 0)
        fetch(sh, url, o, todo, when)
    except (A84NT.NetError, ValueError, RuntimeError, MemoryError) as e:
        sh.k.stop_spin()
        sh.err("error: not updated, this version stays: " + str(e))
        return 1
    sh.k.stop_spin()
    sh.out("Arch84 is updated: reboot starts\nthe new version.\n")
    return 0
