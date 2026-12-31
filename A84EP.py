# A84EP: packages that bring a program of EVOKER, like `gameboy` (Arch84 module, lazily loaded; `evoker --sync`). Such a program is
# machine code and lies in the Archive in one piece, not among the files. The package has only /usr/lib/evoker/NAME: "FILE BYTES SUM SHA256",
# signed with the package; FILE lies beside the packages on the mirror. HAVE says which ones came this way: only those go again.
import gc
from A84SF import TI, good, load, room

WANT = "/usr/lib/evoker"
HAVE = "/var/lib/evoker"


def due(vfs):
    # is there anything to do after packages came or went?
    return vfs.isfile(HAVE) or vfs.isdir(WANT)


def rows(vfs):
    out = {}
    if vfs.isdir(WANT):
        for n in vfs.listdir(WANT):
            w = vfs.read(WANT + "/" + n).split()
            if len(w) != 4 or not n.isalpha() or not 2 < len(n) < 8 or n[:2] == "mp":
                raise ValueError(WANT + "/" + n)
            out[n] = w[0], int(w[1]), w[2], w[3]
    return out


def bring(sh, n, row):
    file, size, total, sha = row
    name = n.upper()
    if good(name, size, total, sha):
        return
    if not room(sh, [row]):
        raise ValueError("no room")
    from A84PN import mirror
    sh.k.spin("Downloading " + file + ", " + str((size + 1023) // 1024) + " KB")
    TI.part(name, size)
    head = load(sh, mirror(sh.vfs) + "/" + file, name, size)
    if not good(name, size, total, sha, head):
        raise ValueError(file + " arrived damaged, or it is not the one that Arch84 signed")
    TI.part(name, 0, head)


def sync(sh):
    import time
    vfs = sh.vfs
    if vfs.uid:
        sh.err("evoker: --sync is for root")
        return 1
    st = 0
    want = rows(vfs)
    have = vfs.read(HAVE).split() if vfs.isfile(HAVE) else []
    apps = getattr(time, "apps", None)
    if want and (apps is None or apps() is None):
        sh.err("warning: " + " ".join(sorted(want)) + ": this needs EVOKER 2, not downloaded")
        return 1
    for n in have[:]:
        if n not in want:
            TI.part(n.upper(), 0)
            have.remove(n)
            sh.out("removed the program " + n + "\n")
    for n in sorted(want):
        gc.collect()
        try:
            bring(sh, n, want[n])
            if n not in have:
                have.append(n)
        except Exception as e:
            p = TI.part(n.upper())
            if p is not None and bytes(p[:4]) == b"\xff\xff\xff\xff":
                TI.part(n.upper(), 0)       # (half of it)
            sh.err("error: " + n + ": " + (str(e) or "the Archive has another file of this name") + " (again: sudo evoker --sync)")
            st = 1
        finally:
            sh.k.stop_spin()
    if have:
        if not vfs.isdir("/var/lib"):
            vfs.mkdir("/var/lib")
        vfs.write(HAVE, "\n".join(have) + "\n")
    elif vfs.isfile(HAVE):
        vfs.remove(HAVE)
    return st
