# A84PN: the network side of pacman (Arch84 module, lazily loaded): `pacman -Sy` downloads the
# mirror's index (A84PC, a part of its own: they are never needed together), `pacman -S` downloads the package files it has to install. Everything goes
# through the PC bridge (A84NT, docs/NETWORK.md). Downloads are checked against the index
# (characters and checksum) before they enter the repository cache.
from A84FS import VFSError, dlen, dpieces
from A84PM import MIRROR, MIRRORCONF, REMOTEDB, REPO, PkgError, Sum
from A84PD import mkdirs, remote_rows
from A84CD import BUSY
import gc
import time
gc.collect()                # (one more clean start for the compiler)
import A84NT


NET_SIGNED, NET_SUM = 17, 19
B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
# the public key that signs the lists of packages: repo/arch84.pub. A key for testing gets its place here when there is one
KEY = b"\x08\x4c\x22\x6f\x5c\x92\x49\x2b\x29\x1b\x52\xca\x68\x4e\x96\x82\x50\x09\x18\x2b\x43\x26\x63\x17\x65\xb7\xe6\x20\x47\xd3\xf0\xa0"
SIGHEAD = (b"SSHSIG\0\0\0\x01\0\0\0\x33\0\0\0\x0bssh-ed25519\0\0\0 " + KEY + b"\0\0\0\x06arch84\0\0\0\0\0\0\0\x06sha512"
           b"\0\0\0S\0\0\0\x0bssh-ed25519\0\0\0@")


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


def halves(data):
    for piece in dpieces(data):
        for i in range(0, len(piece), 500):
            yield piece[i:i + 500].encode()


def digest(data, small):
    # the SHA-512 (small: SHA-256) of a file's data -> bytes, or None
    return digest_of(halves(data), small)


def digest_of(pieces, small):
    # of pieces of bytes, made in C; None: this Arch84 came without the network part
    if not hasattr(time, "net"):
        return None
    try:
        time.net(NET_SUM, bytearray((0, small)))
    except OSError:
        return None
    for piece in pieces:
        b = bytearray(b"\1")
        b.extend(piece)
        time.net(NET_SUM, b)
    b = bytearray(64)
    b[0] = 2
    n = time.net(NET_SUM, b)
    return bytes(b[:n])


def unload():
    # the C part and its 42 KB, unless the network is using it
    if hasattr(time, "net") and "net" not in BUSY:
        time.net()


def signed(data, sig):
    # is `sig` (the text of a file that `ssh-keygen -Y sign` made) Arch84's signature of data? -> None: cannot be checked here.
    # Everything in it except the last 64 bytes has to be just what we expect: nobody can bring a key of their own
    b = bytearray()
    n = k = 0
    for line in sig.split("\n"):
        if line[:1] != "-":
            for c in line.strip().rstrip("="):
                i = B64.find(c)
                if i < 0:
                    return False
                n = (n << 6 | i) & 0xFFFF
                k += 6
                if k > 7:
                    k -= 8
                    b.append(n >> k & 255)
    try:
        h = digest(data, 0)
        if h is None:
            return None
        if len(b) != len(SIGHEAD) + 64 or bytes(b[:-64]) != SIGHEAD:
            return False
        return time.net(NET_SIGNED, bytearray(KEY + bytes(b[-64:]) + b"SSHSIG\0\0\0\x06arch84\0\0\0\0\0\0\0\x06sha512\0\0\0@" + h)) == 0
    finally:
        unload()


def ours(url):
    # our own mirrors are signed; what somebody runs for themself is not
    return url == MIRROR or url == MIRROR + "-testing"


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
    if ours(mirror(vfs)):
        # the list is signed and names the SHA-256 of each package. (The sum below is against accidents: anybody can make a file that fits it)
        good = False
        try:
            h = digest(data, 1)
            good = h is None or "".join(["%02x" % c for c in h]) == row[10]
        finally:
            unload()
            if not good:
                vfs.remove(path)
        if not good:
            raise PkgError(file + ": not the package that Arch84 signed")
    if dlen(data) != row[3] or checksum(data) != row[4]:
        vfs.remove(path)
        raise PkgError(file + ": corrupted download (size or checksum does not match the index)")
    return path
