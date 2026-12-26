#!/usr/bin/env python3
"""Execute the relocated MicroPython image in Unicorn (Cortex-M / thumb).

Maps the flash (R+E) and RAM (RW) PT_LOADs at UNRELATED bases, applies the
two-bias R_ARM_RELATIVE relocations exactly as the device loader will, stubs the
EVOKER AppAPI to capture draw_text() output, sets r0=api/r1=heap_lo/r2=heap_hi/
r9=GOT, and calls mp_app_entry. Gate: captured "4" (print(2+2)) + ret 0x4D50B007.
"""
import sys, struct
from elftools.elf.elffile import ELFFile
from unicorn import *
from unicorn.arm_const import *

SO = sys.argv[1] if len(sys.argv) > 1 else "image/libmp_app.so"

# Unrelated bases: flash and RAM far apart, neither equal to the link vaddrs.
FLASH_BASE = 0x00A14000      # where "mpim" (XIP code) lands
RAM_BASE   = 0x20004000      # app RAM window
HEAP_BASE  = 0x20010000; HEAP_SIZE = 0x8000      # 32 KiB GC heap
STACK_BASE = 0x2003C000; STACK_SIZE = 0x4000     # 16 KiB stack (OS-provided)
API_BASE   = 0x30000000                          # fake AppAPI table
TRAP_BASE  = 0x30001000                          # bx-lr trampolines for API fns
MAGIC_RET  = 0x40000000                          # LR sentinel -> stop

R_ARM_RELATIVE = 23
PAGE = 0x1000
def align_up(x, a=PAGE): return (x + a - 1) & ~(a - 1)

elf = ELFFile(open(SO, "rb"))
entry = elf.header.e_entry
loads = []
for seg in elf.iter_segments():
    if seg["p_type"] == "PT_LOAD":
        loads.append((seg["p_vaddr"], seg["p_filesz"], seg["p_memsz"],
                      bool(seg["p_flags"] & 0x1), seg.data()))
flash = next(s for s in loads if s[3])       # executable
ram   = next(s for s in loads if not s[3])
flash_vbase, flash_fsz, _, _, flash_data = flash
ram_vbase, ram_fsz, ram_msz, _, ram_data = ram
got = elf.get_section_by_name(".got")
got_vaddr = got["sh_addr"]

def v2a(v):  # image vaddr -> emulated address, two-bias
    if v < ram_vbase: return FLASH_BASE + (v - flash_vbase)
    return RAM_BASE + (v - ram_vbase)

# --- relocations: read addend from file image, classify, write to RAM copy ---
ram_buf = bytearray(ram_data) + bytes(ram_msz - ram_fsz)
relsec = elf.get_section_by_name(".rel.dyn")
nrel = flashptr = ramptr = bad = 0
for r in relsec.iter_relocations():
    if r["r_info_type"] != R_ARM_RELATIVE: continue
    off = r["r_offset"]
    assert ram_vbase <= off < ram_vbase + ram_msz, f"reloc loc {off:#x} not in RAM"
    i = off - ram_vbase
    S = struct.unpack_from("<I", ram_buf, i)[0]
    if S < ram_vbase:
        if S >= flash_fsz: bad += 1
        patched = FLASH_BASE + S; flashptr += 1
    else:
        patched = RAM_BASE + (S - ram_vbase); ramptr += 1
    struct.pack_into("<I", ram_buf, i, patched); nrel += 1
print(f"relocs: {nrel}  flash_ptr={flashptr} ram_ptr={ramptr} bad={bad}")
assert bad == 0

uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
# memory
uc.mem_map(FLASH_BASE, align_up(flash_fsz)); uc.mem_write(FLASH_BASE, flash_data)
uc.mem_map(RAM_BASE, align_up(ram_msz));     uc.mem_write(RAM_BASE, bytes(ram_buf))
uc.mem_map(HEAP_BASE, HEAP_SIZE)
uc.mem_map(STACK_BASE, STACK_SIZE)
uc.mem_map(API_BASE, PAGE)
uc.mem_map(TRAP_BASE, PAGE)
uc.mem_map(MAGIC_RET & ~(PAGE-1), PAGE)

# AppAPI fn-pointer table -> thumb bx-lr trampolines; slot i at TRAP_BASE+i*4
SLOTS = {0:"fb",4:"clear",8:"fill_rect",12:"draw_text",16:"draw_text_center",
         20:"draw_icon",24:"wait_key",28:"poll_key",32:"delay",36:"get_time",
         40:"fill_round",44:"run_app",48:"app_count",52:"present"}
for off in range(0, 0x100, 4):
    uc.mem_write(TRAP_BASE + off, b"\x70\x47")              # bx lr (thumb)
    uc.mem_write(API_BASE + off, struct.pack("<I", (TRAP_BASE + off) | 1))
uc.mem_write(API_BASE + 0, struct.pack("<I", RAM_BASE))    # fb -> some RAM
uc.mem_write(API_BASE + 48, struct.pack("<I", 0))          # app_count = 0

captured = []
def read_cstr(addr, n=256):
    out = b""
    for k in range(n):
        b = uc.mem_read(addr + k, 1)
        if b == b"\x00": break
        out += b
    return out.decode("latin1")

def hook_trap(uc, address, size, u):
    off = (address - TRAP_BASE) & ~3
    name = SLOTS.get(off)
    if name == "draw_text":          # (x,y,const char*,color,size)
        s = read_cstr(uc.reg_read(UC_ARM_REG_R2))
        captured.append(s)
    elif name in ("wait_key","poll_key"): uc.reg_write(UC_ARM_REG_R0, 0)
uc.hook_add(UC_HOOK_CODE, hook_trap, begin=TRAP_BASE, end=TRAP_BASE + 0x100)

def hook_unmapped(uc, access, address, size, value, u):
    pc = uc.reg_read(UC_ARM_REG_PC)
    print(f"!! unmapped {access} @ {address:#x} size {size} pc={pc:#x}")
    return False
uc.hook_add(UC_HOOK_MEM_UNMAPPED, hook_unmapped)

stopped = {"hit": False}
def hook_ret(uc, address, size, u):
    if address & ~1 == (MAGIC_RET & ~1):
        stopped["hit"] = True; uc.emu_stop()
uc.hook_add(UC_HOOK_CODE, hook_ret, begin=MAGIC_RET & ~1, end=(MAGIC_RET & ~1)+4)

# registers
r9 = RAM_BASE + (got_vaddr - ram_vbase)
uc.reg_write(UC_ARM_REG_R0, API_BASE)
uc.reg_write(UC_ARM_REG_R1, HEAP_BASE)
uc.reg_write(UC_ARM_REG_R2, HEAP_BASE + HEAP_SIZE)
uc.reg_write(UC_ARM_REG_R9, r9)
uc.reg_write(UC_ARM_REG_SP, STACK_BASE + STACK_SIZE - 16)
uc.reg_write(UC_ARM_REG_LR, MAGIC_RET | 1)
entry_addr = v2a(entry & ~1)        # translate entry through the flash bias
print(f"entry_vaddr={entry:#x} entry_addr={entry_addr:#x} r9(GOT)={r9:#x} flash@{FLASH_BASE:#x} ram@{RAM_BASE:#x}")

try:
    uc.emu_start(entry_addr | 1, MAGIC_RET | 1, count=200_000_000)
except UcError as e:
    pc = uc.reg_read(UC_ARM_REG_PC)
    if pc & ~1 == (MAGIC_RET & ~1):
        stopped["hit"] = True          # clean return to the LR sentinel
    else:
        print(f"!! UcError: {e}  pc={pc:#x}")

ret = uc.reg_read(UC_ARM_REG_R0)
out = "".join(captured)
print(f"returned_to_sentinel={stopped['hit']}  ret={ret:#x}")
print(f"captured draw_text output: {out!r}")
ok = stopped["hit"] and ret == 0x4D50B007 and "4" in out and "arch84" in out
print("VERDICT:", "PASS — interpreter ran, printed, returned magic" if ok else "FAIL")
sys.exit(0 if ok else 1)
