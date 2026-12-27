#!/usr/bin/env python3
"""mploader/pick.h on the calculator's own archive code: the newest whole set of parts is started, never a cut-off one.
Run with ~/arch84-mpflash/.venv-emu/bin/python3."""
import struct, subprocess, sys, tempfile, zlib
from pathlib import Path
from test_clean import CC, CODE, RAM, T, Calc


def parts(built, packs=2, tag=b"x"):
    a, b = tag * 400, tag * 200
    head = struct.pack("<20I", 0x3458504D, 0, len(a), zlib.crc32(a), 0, 0, 0, 0, 0, 0, 80, 80, 0, len(b), 80, zlib.crc32(b), built, packs, 0, 0)
    out = {"M": a, "X": head + b}
    for i in range(packs): out["PQRS"[i]] = b"APK1" + tag * 96
    return out


def main():
    d = Path(tempfile.mkdtemp(prefix="a84pick"))
    (d / "t.c").write_text('typedef unsigned int u32;\n#include "%s"\n__attribute__((section(".text.first"))) void go(set_t *s) { pick(s); }\n' % (T.parents[1] / "mploader/pick.h"))
    subprocess.run([CC + "gcc", "-mthumb", "-mcpu=cortex-m33", "-Os", "-nostdlib", "-ffreestanding", "-Wl,-Ttext=%#x" % CODE, "-Wl,-e,go",
                    "-o", d / "t.elf", d / "t.c"], check=True)
    subprocess.run([CC + "objcopy", "-O", "binary", "-j", ".text", d / "t.elf", d / "t.bin"], check=True)
    go = int(next(l for l in subprocess.check_output([CC + "nm", d / "t.elf"], text=True).splitlines() if l.endswith(" go")).split()[0], 16)
    code, bad = (d / "t.bin").read_bytes(), []

    def case(name, want, p=None, q=None, leave=""):
        c = Calc(code=code)
        for pre, x in (("MPI", p), ("MQI", q)):
            for k, v in (x or {}).items():
                head = b"\1\0\0\0\1\x11\0\0"
                if pre + k not in leave.split(): c.store(pre + k, head + v)
        c.call(go, RAM + 0x8000)
        s = struct.unpack("<16I", c.rd(RAM + 0x8000, 64))
        got = (c.rd(s[0], 1).decode() if s[0] and not s[15] else "") + ("" if not s[15] else "why%d" % s[15])
        n = s[4]
        ok = got == want and not c.why and (s[15] or n == 2)
        print("ok  " if ok else "FAIL", name, "" if ok else (got, n, c.why))
        if not ok: bad.append(name)
    old, new = parts(1000, tag=b"o"), parts(2000, tag=b"n")
    hurt = dict(new, M=new["M"][:-1] + b"!")
    case("nothing there", "why1")
    case("only the first names", "o", old)
    case("only the second names", "o", None, old)
    case("the newer one, second", "n", old, new)
    case("the newer one, first", "n", new, old)
    case("an update that was cut off", "o", old, new, "MQIX")
    case("a pack is missing in the newer one", "o", old, new, "MQIQ")
    case("a pack is missing in the newer one, first names", "o", new, old, "MPIQ")
    case("the newer one is damaged", "o", old, hurt)
    case("the newer one is damaged, first names", "o", hurt, old)
    case("the only one is damaged", "why4", hurt)
    case("another format", "why2", dict(old, X=b"MPX3" + old["X"][4:]))
    case("another format beside a good one", "n", dict(old, X=b"MPX3" + old["X"][4:]), new)
    print("FAILED" if bad else "PASS")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
