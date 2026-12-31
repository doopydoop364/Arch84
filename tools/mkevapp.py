#!/usr/bin/env python3
"""mkevapp.py NAME FILE.evapp: puts a program of EVOKER into the package NAME (repo/src/NAME, its version from PKGINFO): the file beside the
packages (repo/pkgs/NAME-VERSION.evapp), and what the calculator checks it with into the package (A84EP.py). Then: tools/mkrepo.py"""
import hashlib
import os
import struct
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def row(file, b):
    a = zlib.adler32(b)
    return "%s %d %x-%x %s\n" % (file, len(b), a >> 16, a & 65535, hashlib.sha256(b).hexdigest())


def main(name, path):
    b = open(path, "rb").read()
    if struct.unpack("<2I", b[:8]) != (0x50415645, 4) or not (name.isalpha() and name.islower() and 2 < len(name) < 8):
        sys.exit("mkevapp: no program for EVOKER 2, or no name of 3 to 7 small letters")
    src = os.path.join(ROOT, "repo/src", name)
    version = [ln.split("=")[1].strip() for ln in open(os.path.join(src, "PKGINFO")) if ln.startswith("version")][0]
    file = "%s-%s.evapp" % (name, version)
    out = os.path.join(ROOT, "repo/pkgs")
    for f in os.listdir(out):
        if f.startswith(name + "-") and f.endswith(".evapp"):
            os.remove(os.path.join(out, f))
    with open(os.path.join(out, file), "wb") as f:
        f.write(b)
    os.makedirs(src + "/root/usr/lib/evoker", exist_ok=True)
    with open(src + "/root/usr/lib/evoker/" + name, "w") as f:
        f.write(row(file, b))
    print(file, len(b))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(*sys.argv[1:])
