#!/usr/bin/env python3
"""Emulate the TWO-VAR device format (mpim + mpix) exactly as the device loader
will: verify mpim CRC, map flash+RAM at unrelated bases, apply relocs by range
re-biasing (flash_vbase / ram_vbase), set r9/r0/r1/r2, call entry. Gate: "4",
"24", "gc ok", ret 0x4D50B007."""
import sys, struct, zlib
from unicorn import *
from unicorn.arm_const import *

mpim = open(sys.argv[1], "rb").read()
mpix = open(sys.argv[2], "rb").read()
(magic, flash_vbase, flash_size, crc, ram_vbase, ram_filesz, ram_memsz,
 got_vaddr, entry, nreloc, raminit_off, reloc_off, *_) = struct.unpack_from("<16I", mpix, 0)
assert magic == 0x3258504D, "bad mpix magic"
assert flash_size == len(mpim), "flash_size mismatch"
assert zlib.crc32(mpim) & 0xFFFFFFFF == crc, "mpim CRC MISMATCH"
ram_init = mpix[raminit_off:raminit_off + ram_filesz]
offs = struct.unpack_from(f"<{nreloc}I", mpix, reloc_off)
print(f"mpim={len(mpim)}B mpix={len(mpix)}B crc_ok flash_vbase={flash_vbase:#x} "
      f"ram_vbase={ram_vbase:#x} nreloc={nreloc}")

FLASH_BASE = 0x08120000; RAM_BASE = 0x2401A000
HEAP_BASE = 0x24030000; HEAP_SIZE = 0x8000
STACK_BASE = 0x2405C000; STACK_SIZE = 0x4000
API_BASE = 0x30000000; TRAP_BASE = 0x30001000; MAGIC_RET = 0x40000000
PAGE = 0x1000
au = lambda x: (x + PAGE - 1) & ~(PAGE - 1)

ram = bytearray(ram_init) + bytes(ram_memsz - ram_filesz)
flashp = ramp = bad = 0
for o in offs:
    S = struct.unpack_from("<I", ram, o)[0]
    if S < ram_vbase:
        if not (flash_vbase <= S < flash_vbase + flash_size): bad += 1
        patched = FLASH_BASE + (S - flash_vbase); flashp += 1
    else:
        patched = RAM_BASE + (S - ram_vbase); ramp += 1
    struct.pack_into("<I", ram, o, patched)
print(f"relocs applied: flash={flashp} ram={ramp} bad={bad}")
assert bad == 0

uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
uc.mem_map(FLASH_BASE, au(flash_size)); uc.mem_write(FLASH_BASE, mpim)
uc.mem_map(RAM_BASE, au(ram_memsz)); uc.mem_write(RAM_BASE, bytes(ram))
for base, sz in [(HEAP_BASE, HEAP_SIZE), (STACK_BASE, STACK_SIZE),
                 (API_BASE, PAGE), (TRAP_BASE, PAGE), (MAGIC_RET & ~(PAGE-1), PAGE)]:
    uc.mem_map(base, sz)

SLOTS = {12: "draw_text", 24: "wait_key", 28: "poll_key"}
for off in range(0, 0x100, 4):
    uc.mem_write(TRAP_BASE + off, b"\x70\x47")
    uc.mem_write(API_BASE + off, struct.pack("<I", (TRAP_BASE + off) | 1))
uc.mem_write(API_BASE + 0, struct.pack("<I", RAM_BASE))

cap = []
def rd(a):
    o = b""
    while True:
        c = uc.mem_read(a + len(o), 1)
        if c == b"\x00" or len(o) > 255: break
        o += c
    return o.decode("latin1")
def trap(uc, addr, size, u):
    n = SLOTS.get((addr - TRAP_BASE) & ~3)
    if n == "draw_text": cap.append(rd(uc.reg_read(UC_ARM_REG_R2)))
    elif n in ("wait_key", "poll_key"): uc.reg_write(UC_ARM_REG_R0, 0)
uc.hook_add(UC_HOOK_CODE, trap, begin=TRAP_BASE, end=TRAP_BASE + 0x100)

r9 = RAM_BASE + (got_vaddr - ram_vbase)
entry_addr = FLASH_BASE + ((entry & ~1) - flash_vbase)
uc.reg_write(UC_ARM_REG_R0, API_BASE)
uc.reg_write(UC_ARM_REG_R1, HEAP_BASE)
uc.reg_write(UC_ARM_REG_R2, HEAP_BASE + HEAP_SIZE)
uc.reg_write(UC_ARM_REG_R9, r9)
uc.reg_write(UC_ARM_REG_SP, STACK_BASE + STACK_SIZE - 16)
uc.reg_write(UC_ARM_REG_LR, MAGIC_RET | 1)
hit = {"v": False}
try:
    uc.emu_start(entry_addr | 1, MAGIC_RET | 1, count=200_000_000)
except UcError:
    if uc.reg_read(UC_ARM_REG_PC) & ~1 == MAGIC_RET: hit["v"] = True
ret = uc.reg_read(UC_ARM_REG_R0); out = "".join(cap)
print(f"ret={ret:#x} out={out!r}")
ok = hit["v"] and ret == 0x4D50B007 and "4" in out and "gc ok" in out
print("VERDICT:", "PASS — two-var format boots" if ok else "FAIL")
sys.exit(0 if ok else 1)
