#!/usr/bin/env python3
"""mk_mod.py ELF OUT HEADER [LETTER NAME]: the linked module -> the file for the Archive (mod.h), and a C header with its length and fingerprint for Arch84."""
import hashlib, re, struct, sys
from pathlib import Path
from elftools.elf.elffile import ELFFile

API = int(re.search(r"MOD_API (\d+)u", (Path(__file__).parent / "mod.h").read_text()).group(1))
TEXT, DATA = 0x08000000, 0x20000000


def make(elf, letter="N"):
    sec = elf.get_section_by_name
    code, bss, got = sec(".text").data(), sec(".bss"), sec(".got")
    data = b""
    for s in got, sec(".data"):
        if s and s["sh_size"]:
            assert s["sh_addr"] >= DATA + len(data)
            data += bytes(s["sh_addr"] - DATA - len(data)) + s.data()
    assert not bss or not bss["sh_size"] or bss["sh_addr"] == DATA + len(data), "a gap before the zeros"
    zero = bss["sh_size"] if bss else 0
    fix = []
    for s in elf.iter_sections():
        if s["sh_type"] == "SHT_REL" and s.name == ".rel.dyn":
            for r in s.iter_relocations():
                at = r["r_offset"] - DATA
                assert r["r_info_type"] == 23, "a relocation that is not R_ARM_RELATIVE: something is undefined"
                assert 0 <= at < len(data) and at % 4 == 0 and at // 4 < 65536, "a pointer in the code itself, at %#x: it cannot be corrected there" % r["r_offset"]
                v = struct.unpack_from("<I", data, at)[0]
                assert TEXT <= v <= TEXT + len(code) or DATA <= v <= DATA + len(data) + zero, "%#x points nowhere" % v
                fix.append(at // 4)
    assert len(code) % 4 == 0 and len(data) % 4 == 0 and zero % 4 == 0
    out = struct.pack("<8I", 0x4D343841, API, len(code), len(data), zero, len(fix), elf.header.e_entry - TEXT, (got["sh_addr"] - DATA) if got else 0)
    out += struct.pack("<%dH" % len(fix), *sorted(fix))
    out += bytes(-len(out) % 4) + code + data + letter.encode() + bytes(7)      # (its letter at the end, as mk_xip.py does it for a pack: it is whole)
    assert len(out) <= 64800, "%d bytes: too large for one record" % len(out)
    return out


def chain(b):
    """the fingerprint, as arch84_mod.c computes it: the chip refuses 19 KB at once"""
    h = bytes(32)
    for i in range(0, len(b), 480):
        h = hashlib.sha256(h + b[i:i + 480]).digest()
    return h


if __name__ == "__main__":
    letter, name = sys.argv[4:] or ("N", "MOD")
    with open(sys.argv[1], "rb") as f:
        out = make(ELFFile(f), letter)
    open(sys.argv[2], "wb").write(out)
    open(sys.argv[3], "w").write("/* made by mk_mod.py */\n#define %s_LEN %du\n#define %s_SHA {%s}\n" % (name, len(out), name, ",".join(map(str, chain(out)))))
    print("module: %d bytes, %d places to correct" % (len(out), struct.unpack_from("<I", out, 20)[0]))
