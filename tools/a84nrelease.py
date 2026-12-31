#!/usr/bin/env python3
"""A release of Arch84 in flash (docs/UPDATES.md) from what native/mpflash/tools/build_flash.sh built (KEY_INPUT=1, clean commit).

  python3 tools/a84nrelease.py                       -> repo/sys/BUILD/: parts, parts.sig, MPIM, MPIX, MPIP...
  python3 tools/a84nrelease.py --publish             also copies it to the web site, with the package index
  ... --channel testing                              for calculators with `channel = testing` in /etc/pacman.conf

`parts` has a line for each: name, bytes, the sum the calculator checks, SHA-256 (the bridge checks it, and the signature)."""
import argparse
import hashlib
import os
import sys
import zlib
from pathlib import Path
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]
import a84release
import a84update

IMAGE = Path(os.environ.get("IMAGE_DIR", Path.home() / "arch84-mpflash" / "image"))

PACKS = "PQRSTUVWYZ"        # (X is the header)
OLD = 8                     # packs that the updater of Arch84 before 2026-12-30 takes; the loader lists as many


def parts(image=IMAGE):
    """-> {name: bytes} of the last build"""
    out = {"MPIM": image / "mpim.bin", "MPIX": image / "mpix.bin"}
    out.update(("MPI" + c, p) for c, p in zip(PACKS, sorted(image.glob("pack?.bin"))))
    out = {n: p.read_bytes() for n, p in out.items()}
    head = out["MPIX"][:80]
    word = lambda i: int.from_bytes(head[4 * i:4 * i + 4], "little")
    assert head[:4] == b"MPX4" and word(3) == zlib.crc32(out["MPIM"]) and word(17) == min(len(out) - 2, OLD), "not the parts of one build"
    assert all(len(b) <= 65000 for b in out.values())
    return out, word(16)


def optional(image=IMAGE):
    """-> {name: bytes} of the parts that Arch84 runs without (algebra, self-test, manual, network); they are in opt/, with a signed list of their own,
    because older updaters refuse a list with names they do not know. For the same reason the network, N, is not there but in net/"""
    out = {"MPI" + p.stem[-1]: p.read_bytes() for p in sorted(image.glob("opt_?.bin"))}
    assert all(b[:4] == b"APK1" for b in out.values())
    if (image / "net.bin").exists():
        out["MPIN"] = (image / "net.bin").read_bytes()
        assert out["MPIN"][:4] == b"A84M"
    assert all(len(b) <= 65000 and b[-8] == ord(n[3]) for n, b in out.items())
    return out


def listing(p):
    def line(n, b):
        s = zlib.adler32(b)
        return "%s %d %x-%x %s\n" % (n, len(b), s >> 16, s & 65535, hashlib.sha256(b).hexdigest())
    return "".join(line(n, b) for n, b in sorted(p.items())).encode()


def write(out, p, key=None, opt=None):
    if opt:
        n = write(out, p, key)
        for at in "opt", "net":
            q = {k: b for k, b in opt.items() if (k == "MPIN") == (at == "net")}
            n += write(os.path.join(out, at), q, key) if q else 0
        return n
    os.makedirs(out, exist_ok=True)
    text = listing(p)
    files = dict(p, parts=text)
    if key != "":
        files["parts.sig"] = a84release.sign(text, key or a84release.KEY)
    for n, b in files.items():
        with open(os.path.join(out, n), "wb") as f:
            f.write(b)
    return sum(map(len, p.values()))


def row(version, build, size, channel="native"):
    return a84release.row(SimpleNamespace(version=version, build=build, channel=channel), size)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--channel", default="stable", choices=a84update.CHANNELS)
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--many-packs", action="store_true", help="more than 8: only once a release that takes them has been stable")
    ap.add_argument("--site", default=os.path.expanduser("~/.cache/arch84/site"))
    a = ap.parse_args()
    from A84FS import VERSION
    build = (IMAGE / "build").read_text().strip()
    p, when = parts()
    if not a84update.ok_build(build) or when != int(build.split(".")[0]):
        sys.exit("commit, then build: a release is made from a clean commit (now: %r)" % build)
    if len(p) - 2 > OLD and not a.many_packs:
        sys.exit("%d packs: an Arch84 that has not had the release before could not update to this one (--many-packs)" % (len(p) - 2))
    channel = "native" if a.channel == "stable" else "native-" + a.channel
    out = os.path.join(a84release.OUT, build)
    opt = optional()
    size = write(out, p, opt=opt)
    print("%s: %d parts and %d optional ones, %d bytes, %s" % (build, len(p), len(opt), size, channel))
    if a.publish:
        import mkrepo
        mkrepo.publish(mkrepo.OUT, a.site, message="Arch84 %s (%s, %s)" % (VERSION, channel, build),
                       release=(SimpleNamespace(channel=channel), row(VERSION, build, size, channel), [out]))


if __name__ == "__main__":
    main()
