# A84PN: the network side of pacman (Arch84 module, lazily loaded): `pacman -Sy` downloads the
# mirror's index (A84PC, a part of its own: they are never needed together), `pacman -S` downloads the package files it has to install. Everything goes
# through the PC bridge (A84NT, docs/NETWORK.md). Downloads are checked against the index
# (characters and checksum) before they enter the repository cache.
from A84FS import VFSError, dlen, dpieces
from A84PM import MIRROR, MIRRORCONF, REMOTEDB, REPO, PkgError, Sum
from A84PD import mkdirs, remote_rows
import gc
gc.collect()                # (one more clean start for the compiler)
import A84NT


def mirror(vfs):
    if vfs.isfile(MIRRORCONF):
        for line in vfs.lines(MIRRORCONF):
            line = line.strip()
            if line[:7] == "http://" or line[:8] == "https://":
                return line.rstrip("/")
    from A84PU import _channel
    return MIRROR + ("-testing" if _channel(vfs) == "testing" else "")       # (a folder of its own, with a key of its own)


def checksum(data):
    s = Sum()
    for piece in dpieces(data):
        s.add(piece)
    return s.hex()


def writer(vfs):
    if vfs.store is None:
        return None
    from A84BM import BlobWriter
    return BlobWriter(vfs)


def fetch(sh, file):
    # downloads the package file `file` of the index into the repository cache -> its path
    vfs = sh.vfs
    row = None
    for r in remote_rows(vfs, (file[:file.rfind("-")],)):
        if r[2] == file:
            row = r
    if row is None:
        raise PkgError("not in the package index: " + file + " (pacman -Sy)")
    mkdirs(vfs, REPO, [])
    path = REPO + "/" + file
    sh.k.spin("Downloading " + file)
    try:
        A84NT.fetch_file(sh, mirror(vfs) + "/" + file, path, 60000, file, 25.0, writer(vfs))
    except A84NT.NetError as e:
        raise PkgError("cannot download " + file + ": " + str(e))
    finally:
        sh.k.stop_spin()
    data = vfs._file(path).data
    if dlen(data) != row[3] or checksum(data) != row[4]:
        vfs.remove(path)
        raise PkgError(file + ": corrupted download (size or checksum does not match the index)")
    return path
