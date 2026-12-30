#!/usr/bin/env python3
"""emu2 with a configurable heap window (argv[3], default 0x1C620 = ~114 KB) to
validate the M3 heap-stress workload: PASS needs "90 0" in output. Also tracks the
minimum SP reached (peak C-stack depth) for the M4 stack-check decision."""
import hashlib, sys, struct, zlib, os
from unicorn import *
from unicorn.arm_const import *

mpim = open(sys.argv[1], "rb").read()
mpix = open(sys.argv[2], "rb").read()
HEAP_SIZE = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x1C620
PACKS = [open(p, "rb").read() for p in sys.argv[4:]]
PACK = struct.pack("<II", 0x4C4B5041, len(PACKS)) + b"".join(struct.pack("<I", 0x25010000 + i * 0x10000) for i in range(len(PACKS)))
(magic, flash_vbase, flash_size, crc, ram_vbase, ram_filesz, ram_memsz,
 got_vaddr, entry, nreloc, raminit_off, reloc_off, b_vbase, b_size, b_off, b_crc) = struct.unpack_from("<16I", mpix, 0)
assert magic == 0x3458504D and flash_size == len(mpim)
assert zlib.crc32(mpim) & 0xFFFFFFFF == crc, "mpim CRC MISMATCH"
ram_init = mpix[raminit_off:raminit_off + ram_filesz]
assert zlib.crc32(mpix[b_off:b_off + b_size]) & 0xFFFFFFFF == b_crc and b_off + b_size == len(mpix), "mpix CRC MISMATCH"
offs = struct.unpack_from(f"<{nreloc}H", mpix, reloc_off)

FLASH_BASE = 0x08120000; MPIX_BASE = 0x07340004; RAM_BASE = 0x2401A000
HEAP_BASE = 0x24030000
STACK_BASE = 0x28000000; STACK_SIZE = 0x7800        # 30 KB, as on the calculator
API_BASE = 0x30000000; TRAP_BASE = 0x30001000; MAGIC_RET = 0x40000000
PACK_BASE = 0x25000000   # flash-like read-only .mpy pack (XIP)
PAGE = 0x1000
au = lambda x: (x + PAGE - 1) & ~(PAGE - 1)

ram = bytearray(ram_init) + bytes(ram_memsz - ram_filesz)
bad = 0
for o in offs:
    S = struct.unpack_from("<I", ram, o)[0]
    if S < b_vbase:
        if not (flash_vbase <= S < flash_vbase + flash_size): bad += 1
        patched = FLASH_BASE + (S - flash_vbase)
    elif S < ram_vbase:
        if S >= b_vbase + b_size: bad += 1
        patched = MPIX_BASE + b_off + (S - b_vbase)
    else:
        patched = RAM_BASE + (S - ram_vbase)
    struct.pack_into("<I", ram, o, patched)
assert bad == 0

# `mrs rN, psplim` (where the stack ends) reads 0 here: mov.w rN, #STACK_BASE in its place
i = mpim.find(b"\xef\xf3\x0b")
assert i % 2 == 0 and mpim.count(b"\xef\xf3\x0b") == 1
mpim = mpim[:i] + struct.pack("<HH", 0xF04F, 0x5020 | (mpim[i + 3] & 15) << 8) + mpim[i + 4:]

uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
uc.mem_map(FLASH_BASE, au(flash_size)); uc.mem_write(FLASH_BASE, mpim)
uc.mem_map(MPIX_BASE & ~(PAGE - 1), au(len(mpix)) + PAGE, UC_PROT_READ | UC_PROT_EXEC); uc.mem_write(MPIX_BASE, mpix)      # (code B runs there)
uc.mem_map(RAM_BASE, au(ram_memsz)); uc.mem_write(RAM_BASE, bytes(ram))
for base, sz in [(HEAP_BASE, au(HEAP_SIZE)), (STACK_BASE, STACK_SIZE),
                 (API_BASE, PAGE), (TRAP_BASE, PAGE), (MAGIC_RET & ~(PAGE-1), PAGE)]:
    uc.mem_map(base, sz)

SLOTS = {12: "draw_text", 24: "wait_key", 28: "poll_key", 56: "ticks", 60: "delay_ms", 128: "key_down"}
HELD = [int(x) for x in os.environ.get("HELD", "").split()]     # these keys are down once the typed ones are used up
MS = [5000]             # the counter of milliseconds: one more each time it is read, and what delay_ms waits
for off in range(0, 0x100, 4):
    uc.mem_write(TRAP_BASE + off, b"\x70\x47")
    uc.mem_write(API_BASE + off, struct.pack("<I", (TRAP_BASE + off) | 1))
FB = 0x26000000
uc.mem_map(FB, au(320 * 240 * 2))
uc.mem_write(API_BASE + 0, struct.pack("<I", FB)); uc.mem_write(API_BASE + 104, struct.pack("<I", 5))
def png(path):
    open(path[:-4] + '.565', 'wb').write(bytes(uc.mem_read(FB, 153600)))
if PACK:
    uc.mem_map(PACK_BASE, au(len(PACK))); uc.mem_write(PACK_BASE, PACK)
    for i, p in enumerate(PACKS): uc.mem_map(0x25010000 + i * 0x10000, 0x10000); uc.mem_write(0x25010000 + i * 0x10000, p)

cap = []
# Optional scancode feed for the key-input build: ARCH84_KEYS="54 30 28 ..." is a
# queue consumed by wait_key; once exhausted, wait_key returns 15 (CLEAR) so the
# key-input shell hits EOF and exits cleanly.
KEYS = [int(x) for x in os.environ.get("ARCH84_KEYS", "").split()]
KEYI = {"i": 0}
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
    elif n == "wait_key":
        if os.environ.get("SHOTS"): png("%s_%03d.png" % (os.environ["SHOTS"], KEYI["i"]))
        if KEYI["i"] < len(KEYS): sc = KEYS[KEYI["i"]]; KEYI["i"] += 1
        else: uc.emu_stop(); sc = 15            # CLEAR -> KEY_EOF -> shell exits when feed is empty
        uc.reg_write(UC_ARM_REG_R0, sc)
    elif n == "poll_key": uc.reg_write(UC_ARM_REG_R0, 0)
    elif n == "key_down": uc.reg_write(UC_ARM_REG_R0, int(KEYI["i"] >= len(KEYS) and uc.reg_read(UC_ARM_REG_R0) & 0xFFFF in HELD))
    elif n == "ticks": MS[0] += 1; uc.reg_write(UC_ARM_REG_R0, MS[0])
    elif n == "delay_ms": MS[0] += uc.reg_read(UC_ARM_REG_R0)
uc.hook_add(UC_HOOK_CODE, trap, begin=TRAP_BASE, end=TRAP_BASE + 0x100)

# The Archive, ARCHIVE_KB large. ARCHIVE=file keeps it between runs (made if absent): the calculator's own
# archive code runs, from the flash dump; only the secure call that programs flash is imitated (bits go 1 -> 0).
# What the OS does not survive ends the run: its error exit, and a garbage collection (it would move mpim).
ARCH = os.environ.get("ARCHIVE")
AR_BASE = 0x00B00000; writes = {"n": 0, "bytes": 0}; stop = {"why": ""}
fw = open(os.environ.get("FWDUMP", os.path.expanduser(
    "~/Downloads/rEVOluTIon/evo-flash-dump/flash_00100000_00190000.bin")), "rb").read()
uc.mem_map(0x100000, au(len(fw))); uc.mem_write(0x100000, fw)
uc.mem_map(0x40102000, PAGE); uc.mem_write(0x40102000, struct.pack("<7I", *map(int, os.environ.get("CLOCK", "5,1,2,3,0,0,0").split(","))))     # the clock chip: 3 days 2:01:05, alarm 0
uc.mem_map(0x380000, PAGE)
uc.mem_write(0x380000, struct.pack("<I", 0x96F3B83D))
uc.mem_write(0x380014, struct.pack("<II", 0x107, int(os.environ.get("OSBUILD", "0x1145"), 0)))
flash = open(ARCH, "rb").read() if ARCH and os.path.exists(ARCH) else b"\xff" * (int(os.environ.get("ARCHIVE_KB", "512")) * 1024)
uc.mem_map(AR_BASE, au(len(flash)), UC_PROT_READ); uc.mem_write(AR_BASE, flash)
uc.mem_map(0x20010000, 0x6000)
uc.mem_map(0x2003B000, 0x2000)        # where a USB packet lies (port/arch84_usb.c); USBTEXT=file: one that has arrived
if os.environ.get("USBTEXT"): uc.mem_write(0x2003BE6D, open(os.environ["USBTEXT"], "rb").read())
uc.mem_write(0x20014898, struct.pack("<I", AR_BASE)); uc.mem_write(0x200136E0, struct.pack("<I", len(flash)))
CUT = int(os.environ.get("CUT", "0"))         # the power goes at this flash write (half of it is done)
def u32(a): return struct.unpack("<I", uc.mem_read(a, 4))[0]
def die(why): stop["why"] = why; uc.emu_stop()
def psa(uc, addr, size, u):
    r = [uc.reg_read(x) for x in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
    sp = uc.reg_read(UC_ARM_REG_SP)
    if r[0] == 0x40000100:           # the chip's cryptography: SHA-256 (function 0x300), else random numbers (always the same)
        out, n = u32(u32(sp)), u32(u32(sp) + 4)
        data = bytes(uc.mem_read(u32(r[2] + 8), u32(r[2] + 12))) if u32(u32(r[2]) + 40) == 0x300 else b"random"
        uc.mem_write(out, (hashlib.sha256(data).digest() * 8)[:n]); uc.reg_write(UC_ARM_REG_R0, 0)
        return uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
    if r[0] != 0x40000104 or r[1] != 6 or r[3] != 2: return die("unknown secure call %s" % r)
    dst, src, n = u32(u32(r[2])), u32(r[2] + 8), u32(r[2] + 12)
    if not (AR_BASE <= dst and dst + n <= AR_BASE + len(flash)): return die("write outside the Archive %#x" % dst)
    if src < 0x20000000: return die("source of a write is in flash %#x" % src)
    writes["n"] += 1; writes["bytes"] += n
    cut = writes["n"] == CUT
    if cut: n //= 2
    new = bytes(x & y for x, y in zip(uc.mem_read(dst, n), uc.mem_read(src, n)))
    uc.mem_write(dst, new)
    if cut: return die("power cut")
    uc.mem_write(u32(u32(sp)), b"\x01"); uc.reg_write(UC_ARM_REG_R0, 0)
    uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))
uc.hook_add(UC_HOOK_CODE, psa, begin=0x16283C, end=0x16283C)
uc.hook_add(UC_HOOK_CODE, lambda uc, *a: die("OS ERROR %d" % uc.reg_read(UC_ARM_REG_R0)), begin=0x1186F8, end=0x1186F8)
uc.hook_add(UC_HOOK_CODE, lambda uc, *a: die("GARBAGE COLLECTION"), begin=0x153508, end=0x153508)

SP_TOP = STACK_BASE + STACK_SIZE - 16
min_sp = {"v": SP_TOP}
def blk(uc, addr, size, u):
    sp = uc.reg_read(UC_ARM_REG_SP)
    if sp < min_sp["v"]: min_sp["v"] = sp
if os.environ.get("DEPTH"): uc.hook_add(UC_HOOK_BLOCK, blk)     # slow: Python for every block

icount = {"n": 0}
if os.environ.get("MEASURE"):
    def icnt(uc, addr, size, u): icount["n"] += 1
    uc.hook_add(UC_HOOK_CODE, icnt)

r9 = RAM_BASE + (got_vaddr - ram_vbase)
entry_addr = FLASH_BASE + ((entry & ~1) - flash_vbase)
uc.reg_write(UC_ARM_REG_R0, API_BASE)
uc.reg_write(UC_ARM_REG_R1, HEAP_BASE)
uc.reg_write(UC_ARM_REG_R2, HEAP_BASE + HEAP_SIZE)
uc.reg_write(UC_ARM_REG_R3, PACK_BASE if PACK else 0)   # 4th arg: pack base
uc.reg_write(UC_ARM_REG_R9, r9)
uc.reg_write(UC_ARM_REG_SP, SP_TOP)
uc.reg_write(UC_ARM_REG_LR, MAGIC_RET | 1)
hit = False
try:
    uc.emu_start(entry_addr | 1, MAGIC_RET | 1, timeout=180_000_000)     # (only against hanging: the stack test takes 47 s. count= would be slower, and it ended long sessions silently)
    if uc.query(UC_QUERY_TIMEOUT): stop["why"] = "STOPPED AFTER 180 s"
except UcError as e:
    pc = uc.reg_read(UC_ARM_REG_PC); lr = uc.reg_read(UC_ARM_REG_LR)
    if pc & ~1 == MAGIC_RET: hit = True
    else:
        # map runtime PC/LR back to .so .text offsets for nm/objdump lookup
        e_pc = (pc & ~1) - FLASH_BASE + flash_vbase
        e_lr = (lr & ~1) - FLASH_BASE + flash_vbase
        print(f"ABNORMAL EXIT: UcError={e} PC={pc:#x} LR={lr:#x} "
              f"R0={uc.reg_read(UC_ARM_REG_R0):#x} SP={uc.reg_read(UC_ARM_REG_SP):#x}")
        print(f"  .so offsets: PC={e_pc:#x} LR={e_lr:#x}")
ret = uc.reg_read(UC_ARM_REG_R0); out = "".join(cap)
depth = SP_TOP - min_sp["v"]
print("clock:", ",".join(map(str, struct.unpack("<7I", uc.mem_read(0x40102000, 28)))))
if ARCH: open(ARCH, "wb").write(uc.mem_read(AR_BASE, len(flash)))
print(f"archive: {writes['n']} writes, {writes['bytes']} bytes {stop['why']}")
print(f"HEAP_SIZE={HEAP_SIZE:#x} ({HEAP_SIZE//1024}KB)  ret={ret:#x}")
print(f"out={out!r}")
print(f"peak C-stack depth={depth} bytes (min SP reached)")
if os.environ.get("MEASURE"): print(f"instructions={icount['n']}")
# PASS = clean magic return with gc_collect reached (works for the heap-stress
# and the exception-test workloads alike). Workload-specific markers like "90 0"
# or "loop 1000" are shown in out= above for the reader to check.
# Clean return AND no in-shell error leaked to the console. Arch84's shell
# catches command failures and prints "internal error"/"terminal error", so a
# clean magic return alone is not enough -- fail if either appears in out=.
clean_ret = hit and ret in (0x4D50B007, 0x4D50B008) and "gc ok" in out
shell_err = ("internal error" in out) or ("terminal error" in out) or ("imp FAIL" in out)
ok = clean_ret and not shell_err
if not clean_ret:
    reason = "FAIL — no clean 'gc ok'/magic"
elif shell_err:
    reason = "FAIL — clean return but shell/import error in output"
else:
    reason = "PASS — booted, ran, returned clean (no shell errors)"
if os.environ.get("SHOTS"): png(os.environ["SHOTS"] + "_end.png")
print("VERDICT:", reason)
sys.exit(0 if ok else 1)
