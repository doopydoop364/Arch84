# A84PC: `pacman -Sy`, downloading the mirror's index (Arch84 module, lazily loaded). See A84PN.
from A84FS import VFSError
from A84FS import iter_lines
from A84PM import REMOTEDB
from A84PD import index_data, mkdirs, remote_rows, shipped_index
from A84PN import checksum, mirror, ours, signed, writer
import A84NT
import time

HEADER = "ARCH84-REPO "
DIFF = "ARCH84-DIFF "


def patched(vfs, new):
    # `new` can be only what changed: "ARCH84-DIFF SUM", then "=FROM COUNT" (lines of the index that is here) and lines as
    # they are. Puts the whole index in its place; False when it does not come out with that checksum
    out = writer(vfs)
    text = ""
    want = None
    here = None
    for line in vfs.lines(new):
        if want is None:
            if line[:len(DIFF)] != DIFF:
                return True             # it is the whole index
            want = line[len(DIFF):]
            continue
        if line[:1] == "=":
            a, n = [int(x) for x in line[1:].split()]
            if here is None:
                try:
                    here = index_data(vfs)
                except MemoryError:
                    here = ""           # (the whole one is downloaded then)
            for old in iter_lines(here or ""):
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


def check(sh, url, data):
    # the list has to be signed by Arch84, whatever brought it here -> False: it is not
    text = []
    A84NT.fetch_text(sh, url + "/index2.sig", text.append, 1000, "signature")
    good = signed(data, "".join(text))
    if good is None and hasattr(time, "net"):
        sh.err("warning: without the network part (pacman -S network) only the computer checks who signed the packages")
    return good is not False


def refresh(sh):
    # downloads the mirror's index -> (number of packages, None), (None, why not) or (None, None) when
    # this terminal has no network at all
    vfs = sh.vfs
    new = REMOTEDB + ".new"
    try:
        mkdirs(vfs, REMOTEDB[:REMOTEDB.rfind("/")], [])
        sh.k.spin("Downloading the package index")
        have = index_data(vfs)
        have = "#" + checksum(have) + "=" if have else ""
        url = mirror(vfs)
        own = ours(url)
        try:
            try:
                try:
                    A84NT.fetch_file(sh, url + "/index2" + have, new, 60000, "package index", 15.0, writer(vfs))
                    good = patched(vfs, new) and (not own or check(sh, url, vfs._file(new).data))
                except A84NT.NetError as e:
                    # (304: the one that is here is the newest. An older system did not look who signed it)
                    if "304" not in str(e) or not own or shipped_index(vfs) or check(sh, url, vfs._file(REMOTEDB).data):
                        raise
                    good = False
                if not good:
                    A84NT.fetch_file(sh, url + "/index2", new, 60000, "package index", 15.0, writer(vfs))
                    if own and not check(sh, url, vfs._file(new).data):
                        raise A84NT.NetError("Arch84 did not sign this package index")
            except A84NT.NetError as e:
                if own or "404" not in str(e):      # (ours always has a signed one: a 404 must not lead around the signature)
                    raise
                A84NT.fetch_file(sh, mirror(vfs) + "/index", new, 60000, "package index", 15.0, writer(vfs))     # an older mirror
        finally:
            sh.k.stop_spin()
        for line in vfs.lines(new):
            if line[:-1] != HEADER:
                return None, "not a package index"
            break
        vfs.put(REMOTEDB, vfs._file(new).data)      # (a rename would load the whole cp/mv module)
    except A84NT.NoNet:
        return None, None               # no color terminal: no network, nothing to say
    except A84NT.NetError as e:
        if "304" not in str(e):         # (304: the one that is here is the newest)
            return None, str(e)
        if vfs.isfile(REMOTEDB):
            if shipped_index(vfs):
                vfs.remove(REMOTEDB)    # (what an older system left)
            else:
                vfs.externalize(REMOTEDB, 300)  # (one saved by an older version can still be in the heap)
    except VFSError as e:
        return None, str(e)
    finally:
        if vfs.isfile(new):
            vfs.remove(new)             # (refused, or half of it)
    n = 0
    for r in remote_rows(vfs):
        n += 1
    return n, None
