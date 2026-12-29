#!/usr/bin/env python3
"""Pack the linked .so into three parts (each < 64 KB): two for the loader, the third goes into a pack (mk_xip.py --code)

  mpim  = code A: .text                              (runs in flash, 4-aligned)
  mpix  = [header(80B) | RAM image | reloc table(nreloc x u16) | code B: .text2 .. .rodata (runs in flash too)]
  code3 = [linked address | n | n x s16, places in RAM from arch84_third on | code C: .text3 (runs in flash too)]

No calculator needs another loader for C: `pacman -Syu` does not bring one, and the old one would stop at an address it does not
know. So what points into C is not in its table; Arch84 fixes those places itself before anything runs (port/pack.c). The RAM
image has the size and CRC32 of code3 in front of the slots: packs are only compared by names, and another build's C would crash.

They lie anywhere in the Archive, so no branch can reach from one to the other: the distance is not known. tools/mk_split.py
puts the compiler and other parts into .text2 and .text3; every bl/b.w that crosses goes to a stub at the end of its own part,
    ldr.w ip, [r9, #slot] ; bx ip          (r9: the GOT, always)
and the slots, addresses that the loader fixes like all others, are at the end of .data (tools/mk_split.py leaves room). What starts as
zero (.bss) is not in the file: the loader clears it. Any other reference that crosses
stops the build (needs the .so linked with --emit-relocs).

The reloc table holds each R_ARM_RELATIVE location as an offset from ram_vbase; the loader reads the stored address and adds
the base of the part it points into (A, B or RAM). A CRC32 of A and of B is stored.
"""
import sys, struct, zlib
from elftools.elf.elffile import ELFFile

R_ARM_RELATIVE = 23
MAGIC = 0x3458504D   # 'MPX4'
HDR_WORDS = 20

so, out_mpim, out_mpix, out_code3, out_hdr = sys.argv[1:6]
npacks, built = 0, 0                    # (mk_xip.py --head writes them, once it has made the packs)
elf = ELFFile(open(so, "rb"))
entry = elf.header.e_entry
sec = elf.get_section_by_name
got = sec(".got")["sh_addr"]
loads = [s for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
flash_seg = next(s for s in loads if s["p_flags"] & 1)
ram_seg = next(s for s in loads if not (s["p_flags"] & 1))
fv, fdata = flash_seg["p_vaddr"], flash_seg.data()
ram_vbase, ram_filesz, ram_memsz = ram_seg["p_vaddr"], ram_seg["p_filesz"], ram_seg["p_memsz"]


class Part:
    def __init__(self, first, last):
        self.lo = first["sh_addr"]
        self.end = (last["sh_addr"] + last["sh_size"] + 3) & ~3      # what the program itself fills
        assert self.lo % 4 == 0, "not 4-aligned"
        self.b = bytearray(fdata[self.lo - fv:self.end - fv].ljust(self.end - self.lo, b"\0"))
        self.stubs = {}

    def has(self, a): return self.lo <= a < self.end


A, B, C = PARTS = Part(sec(".text"), sec(".text")), Part(sec(".text2"), sec(".rodata")), Part(sec(".text3"), sec(".text3"))
assert A.end <= C.lo and C.end <= B.lo and B.end <= ram_vbase
ram_memsz = ram_memsz + 3 & ~3
ram = bytearray(ram_seg.data()[:ram_filesz])
slot_end = sec(".data")["sh_addr"] + sec(".data")["sh_size"] - ram_vbase
assert slot_end == ram_filesz and slot_end % 4 == 0
slots, offs = {}, []
SLOTS = 600
third = slot_end - SLOTS - 8        # arch84_third


def stub(part, target):
    """where in `part` the stub for this address is"""
    if target not in part.stubs:
        if target not in slots:
            o = slot_end - SLOTS + 4 * len(slots)
            assert o < slot_end, "more slots than mk_split.py leaves room for"
            slots[target] = o
            offs.append(o)
            struct.pack_into("<I", ram, o, target | 1)
        n = ram_vbase + slots[target] - got
        assert 0 <= n < 4096, "too many slots"
        part.stubs[target] = part.lo + len(part.b)
        part.b += struct.pack("<HHHH", 0xF8D9, 0xC000 | n, 0x4760, 0xBF00)
    return part.stubs[target]


def branch(pc, w1, w2):
    """target of bl / b.w (encoding T4)"""
    s, j1, j2 = w1 >> 10 & 1, w2 >> 13 & 1, w2 >> 11 & 1
    v = s << 24 | (1 ^ j1 ^ s) << 23 | (1 ^ j2 ^ s) << 22 | (w1 & 0x3FF) << 12 | (w2 & 0x7FF) << 1
    return pc + 4 + (v - (1 << 25) if s else v)


def encode(pc, to, w2):
    v = to - pc - 4
    assert -(1 << 24) <= v < 1 << 24 and not v & 1
    s, i1, i2 = v >> 24 & 1, v >> 23 & 1, v >> 22 & 1
    return 0xF000 | s << 10 | v >> 12 & 0x3FF, w2 & 0xD000 | (1 ^ i1 ^ s) << 13 | (1 ^ i2 ^ s) << 11 | v >> 1 & 0x7FF


# calls: every place in the code that the linker filled in
NONE, ABS32, REL32, THM_CALL, GOT_BREL, THM_JUMP24, THM_JUMP19, THM_JUMP11, THM_JUMP8 = 0, 2, 3, 10, 26, 30, 51, 102, 103
crossed = 0
for part, name in ((A, ".rel.text"), (B, ".rel.text2"), (C, ".rel.text3"), (B, ".rel.rodata")):
    r = sec(name)
    if r is None:
        assert name == ".rel.rodata", "no " + name + ": link with --emit-relocs"
        continue
    syms = elf.get_section(r["sh_link"])
    for x in r.iter_relocations():
        t, at = x["r_info_type"], x["r_offset"]
        if t in (NONE, GOT_BREL, 40):              # (40: V4BX, a mark)
            continue
        o = at - part.lo
        if t in (THM_CALL, THM_JUMP24):
            w1, w2 = struct.unpack_from("<HH", part.b, o)
            assert w1 & 0xF800 == 0xF000 and w2 & 0x9000 == 0x9000, "not a bl or b.w at %#x" % at
            to = branch(at, w1, w2)
            if any(p.has(to) for p in PARTS if p is not part):
                struct.pack_into("<HH", part.b, o, *encode(at, stub(part, to), w2))
                assert branch(at, *struct.unpack_from("<HH", part.b, o)) == part.stubs[to]
                crossed += 1
            else:
                assert part.has(to), "%#x branches to %#x" % (at, to)
            continue
        to = syms.get_symbol(x["r_info_sym"])["st_value"] & ~1
        if t in (THM_JUMP19, THM_JUMP11, THM_JUMP8, REL32) and part.has(to):
            continue
        raise SystemExit("REFUSE: %s at %#x: relocation %d to %#x" % (name, at, t, to))

nptr = [0, 0, 0, 0]
offs3 = []
for r in sec(".rel.dyn").iter_relocations():
    if r["r_info_type"] != R_ARM_RELATIVE:
        raise SystemExit(f"unexpected dynamic reloc type {r['r_info_type']}")
    offs.append(r["r_offset"] - ram_vbase)
for o in offs:
    assert 0 <= o < len(ram), f"reloc {o:#x} not in RAM"
    v = struct.unpack_from("<I", ram, o)[0]
    k = 0 if A.has(v) else 1 if B.has(v) else 3 if C.has(v) else 2 if ram_vbase <= v <= ram_vbase + ram_memsz else None
    if k is None:
        raise SystemExit("REFUSE: pointer %#x at %#x" % (v, o))
    nptr[k] += 1
    if k == 3:
        offs3.append(o)
offs = [o for o in offs if o not in offs3]
assert A.has(entry & ~1)
code3 = struct.pack("<II", C.lo, len(offs3)) + b"".join(struct.pack("<h", o - third) for o in offs3)
code3 += bytes(-len(code3) % 4) + bytes(C.b)
struct.pack_into("<II", ram, third, len(code3), zlib.crc32(code3))

hdr_size = HDR_WORDS * 4
reloc_off = hdr_size + len(ram)
table = b"".join(struct.pack("<H", o) for o in offs)
table += bytes(-len(table) % 4)
b_off = reloc_off + len(table)
crc = zlib.crc32(A.b) & 0xFFFFFFFF
# where B starts and ends, seen from A, is all the loader needs: RAM addresses are above both
hdr = struct.pack("<20I", MAGIC, A.lo, len(A.b), crc, ram_vbase, len(ram), ram_memsz, got,
                  entry, len(offs), hdr_size, reloc_off, B.lo, len(B.b), b_off, zlib.crc32(B.b) & 0xFFFFFFFF, built, npacks, 0, 0)
mpix = hdr + bytes(ram) + table + bytes(B.b)
assert B.lo > A.lo and ram_vbase >= B.end
open(out_mpim, "wb").write(A.b)
open(out_mpix, "wb").write(mpix)
open(out_code3, "wb").write(code3)
with open(out_hdr, "w") as f:
    f.write("/* generated by mk_mpimage2.py */\n#pragma once\n")
    f.write(f"#define MP2_MAGIC 0x{MAGIC:08X}u\n")

import json
print(json.dumps({
    "mpim_bytes": len(A.b), "mpix_bytes": len(mpix), "code3_bytes": len(code3),
    "under_64k": len(A.b) < 65000 and len(mpix) < 65000 and len(code3) < 64000,
    "code_b": len(B.b), "ram": len(ram), "slots": len(slots), "stubs": [len(p.stubs) for p in PARTS], "calls_crossing": crossed,
    "nreloc": len(offs), "pointers_A_B_RAM_C": nptr}, indent=2))
