# A84SF: a new version of Arch84 in flash (Arch84 module, lazily loaded by A84PU and A84KN). The calculator downloads the
# parts itself and writes them into the Archive beside those that run: there are two sets of names, MPI? and MQI?. The part
# ?X comes last and makes the set whole; the loader takes the newest whole set (native/mploader/pick.h). So nothing is
# lost if the cable is pulled or the power goes: what runs now stays until the new one has run once (tidy).
import gc
from A84FS import TI

PART = 2048         # written at a time


def built(p):
    # the time in the header of a part ?X
    return 0 if p is None or len(p) < 80 else p[64] | p[65] << 8 | p[66] << 16 | p[67] << 24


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
    for c in "MPQRSTUVWYZ":
        if TI.part(o + c) is not None:
            TI.part(o + c, 0)


def good(name, n, s):
    p = TI.part(name)
    if p is None or len(p) != n:
        return False
    a, b = TI.adler(1, 0, p)
    return "%x-%x" % (b, a) == s


def listed(lines):
    # the list of parts, "NAME BYTES SUM ..." -> [(last letter, bytes, sum)], X at the end
    out = []
    for ln in lines:
        w = ln.split(" ")
        if len(w) < 3 or len(w[0]) != 4 or w[0][:3] != "MPI" or w[0][3] not in "MPQRSTUVWYZX" or not 0 < int(w[1]) <= 65000:
            raise ValueError("list of parts")
        out.append((w[0][3], int(w[1]), w[2]))
    out.sort(key=lambda x: (x[0] == "X", x[0]))        # (Y and Z are packs too)
    have = [x[0] for x in out]
    if have[:2] != ["M", "P"] or have[-1] != "X" or len(set(have)) != len(have):
        raise ValueError("list of parts")
    return out


def load(sh, url, name, n):
    # downloads one part into the Archive
    import A84NT
    buf = bytearray()
    st = [None, 0]

    def sink(raw):
        if st[0] is None:
            st[0] = raw[0]
            raw = raw[1:]
        buf.extend(raw)
        if st[0] != 0:
            return
        while len(buf) >= PART or st[1] + len(buf) == n and buf:
            k = min(PART, len(buf))
            TI.part(name, st[1], buf[:k])
            st[1] += k
            buf[:] = buf[k:]
    A84NT.request(sh, A84NT.OP_GET, (url + "#+").encode(), sink, 60.0, 20.0, "update")
    if st[0] != 0:
        raise A84NT.NetError(A84NT.explain(st[0] or 0, bytes(buf)))
    if st[1] != n or buf:
        raise A84NT.NetError("wrong size")


def install(sh, build):
    # -> exit status
    import A84NT
    from A84PN import mirror
    m = mirror(sh.vfs)
    url = m[:m.rfind("/")] + "/sys/" + build + "/"
    o = other()[0]
    text = []
    try:
        A84NT.fetch_text(sh, url + "parts", text.append, 4000, "update")
        parts = listed("".join(text).strip().split("\n"))
        todo = [p for p in parts if not good(o + p[0], p[1], p[2])]
        if todo and todo[-1][0] != "X":
            todo.append(parts[-1])      # (it says that all is there: again, after the rest)
        need = sum([p[1] + 64 for p in todo])
        if need + 24000 > TI.archive_free():
            sh.err("error: the Archive has " + str(TI.archive_free() // 1024) + " KB free, this needs " + str(need // 1024 + 24)
                   + ": type reboot, let it free the space of old saves, then try again")
            return 1
        if todo:
            TI.part(o + "X", 0)
        for i in range(len(todo)):
            c, n, s = todo[i]
            gc.collect()
            sh.k.spin("(" + str(i + 1) + "/" + str(len(todo)) + ") Arch84, " + str((n + 1023) // 1024) + " KB")
            mine = "MP" if o[1] == "Q" else "MQ"
            mine = mine + "I" + c
            same = good(mine, n, s)         # (this one did not change: from the version that runs)
            TI.part(o + c, n)
            if same:
                p = TI.part(mine)
                for at in range(0, n, PART):
                    TI.part(o + c, at, bytearray(p[at:at + PART]))
                    sh.k.tick()
            else:
                load(sh, url + "MPI" + c, o + c, n)
            if not good(o + c, n, s):
                raise A84NT.NetError("a part arrived damaged")
    except (A84NT.NetError, ValueError, RuntimeError) as e:
        sh.k.stop_spin()
        sh.err("error: not updated, this version stays: " + str(e))
        return 1
    sh.k.stop_spin()
    sh.out("Arch84 is updated: reboot starts\nthe new version.\n")
    return 0
