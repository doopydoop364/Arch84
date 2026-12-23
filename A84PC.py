# A84PC: `pacman -Sy`, downloading the mirror's index (Arch84 module, lazily loaded). See A84PN.
from A84FS import VFSError
from A84PM import REMOTEDB
from A84PD import mkdirs, remote_rows
from A84PN import checksum, mirror, writer
import A84NT

HEADER = "ARCH84-REPO "
DIFF = "ARCH84-DIFF "


def patched(vfs, new):
    # `new` can be only what changed: "ARCH84-DIFF SUM", then "=FROM COUNT" (lines of the index that is here) and lines as
    # they are. Puts the whole index in its place; False when it does not come out with that checksum
    out = writer(vfs)
    text = ""
    want = None
    for line in vfs.lines(new):
        if want is None:
            if line[:len(DIFF)] != DIFF:
                return True             # it is the whole index
            want = line[len(DIFF):]
            continue
        if line[:1] == "=":
            a, n = [int(x) for x in line[1:].split()]
            for old in vfs.lines(REMOTEDB):
                if n and a <= 0:
                    n -= 1
                    text += old + "\n"
                a -= 1
                if len(text) > 200 and out:
                    out.feed(text)
                    text = ""
        elif line:
            text += line + "\n"
    if out:
        out.feed(text)
        text = out.finish()
        vfs.ext = True
    vfs.put(new, text)
    return checksum(text) == want


def refresh(sh):
    # downloads the mirror's index -> (number of packages, None), (None, why not) or (None, None) when
    # this terminal has no network at all
    vfs = sh.vfs
    new = REMOTEDB + ".new"
    try:
        mkdirs(vfs, REMOTEDB[:REMOTEDB.rfind("/")], [])
        sh.k.spin("Downloading the package index")
        have = "#" + checksum(vfs._file(REMOTEDB).data) + "=" if vfs.isfile(REMOTEDB) else ""
        try:
            try:
                A84NT.fetch_file(sh, mirror(vfs) + "/index2" + have, new, 60000, "package index", 15.0, writer(vfs))
                if not patched(vfs, new):
                    A84NT.fetch_file(sh, mirror(vfs) + "/index2", new, 60000, "package index", 15.0, writer(vfs))
            except A84NT.NetError as e:
                if "404" not in str(e):
                    raise
                A84NT.fetch_file(sh, mirror(vfs) + "/index", new, 60000, "package index", 15.0, writer(vfs))     # an older mirror
        finally:
            sh.k.stop_spin()
        for line in vfs.lines(new):
            if line[:-1] != HEADER:
                vfs.remove(new)
                return None, "not a package index"
            break
        vfs.put(REMOTEDB, vfs._file(new).data)      # (a rename would load the whole cp/mv module)
        vfs.remove(new)
    except A84NT.NoNet:
        return None, None               # no color terminal: no network, nothing to say
    except A84NT.NetError as e:
        if "304" not in str(e):         # (304: the one that is here is the newest)
            return None, str(e)
        vfs.externalize(REMOTEDB, 300)  # (one saved by an older version can still be in the heap)
    except VFSError as e:
        return None, str(e)
    n = 0
    for r in remote_rows(vfs):
        n += 1
    return n, None
