#!/usr/bin/env python3
"""mploader/clean.h on the calculator's own archive code (flash dump, in the emulator): are all records whole after the
Archive was cleaned, and what does a power cut in the middle do? Run with ~/arch84-mpflash/.venv-emu/bin/python3."""
import os, random, struct, subprocess, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unicorn import *
from unicorn.arm_const import *
T = Path(__file__).resolve().parent
FW = (Path.home() / "Downloads/rEVOluTIon/evo-flash-dump/flash_00100000_00190000.bin").read_bytes()
CC = "/opt/devkitpro/devkitARM/bin/arm-none-eabi-"
AR, SIZE, SPARE, SECT = 0xB00000, 0x80000, 0xA00000, 0x1000
CODE, RAM, RET = 0x24000000, 0x24100000, 0x10000000      # (0x40000000 cannot be executed)
u32 = lambda b, a: struct.unpack_from("<I", b, a)[0]


class Calc:
    def __init__(self, flash=None, code=b"", cut=0):
        self.why, self.ops, self.cut, self.erased = "", 0, cut, 0
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        for a, n in ((0x100000, 0x90000), (0x380000, 0x1000), (AR, SIZE), (SPARE, SECT), (0x20010000, 0x6000), (CODE, 0x1000),
                     (RAM, 0x20000), (RET, 0x1000)): uc.mem_map(a, n)
        uc.mem_write(0x100000, FW)
        uc.mem_write(CODE, code)
        uc.mem_write(AR, flash or b"\xff" * SIZE)
        uc.mem_write(SPARE, b"\xff" * SECT)
        uc.mem_write(0x380000, struct.pack("<I", 0x96F3B83D)); uc.mem_write(0x380014, struct.pack("<II", 0x107, 0x1145))
        uc.mem_write(0x20014898, struct.pack("<I", AR)); uc.mem_write(0x200136E0, struct.pack("<I", SIZE))
        uc.hook_add(UC_HOOK_CODE, self.secure, begin=0x16283C, end=0x16283C)
        uc.hook_add(UC_HOOK_CODE, lambda uc, *a: self.die("OS ERROR %d" % uc.reg_read(UC_ARM_REG_R0)), begin=0x1186F8, end=0x1186F8)

    def die(self, why): self.why = why; self.uc.emu_stop()
    def rd(self, a, n): return bytes(self.uc.mem_read(a, n))
    def w(self, a): return u32(self.rd(a, 4), 0)

    def secure(self, uc, *_):       # the part of the OS that owns the flash chip
        inp, sp = uc.reg_read(UC_ARM_REG_R2), uc.reg_read(UC_ARM_REG_SP)
        kind, out = uc.reg_read(UC_ARM_REG_R1), self.w(self.w(sp))
        if kind in (2, 5):
            uc.mem_write(out, struct.pack("<I", SPARE if kind == 2 else SECT))
        elif kind in (6, 7):
            dst = self.w(self.w(inp))
            n = self.w(inp + 12) if kind == 6 else SECT
            if not (AR <= dst and dst + n <= AR + SIZE or SPARE <= dst and dst + n <= SPARE + SECT) or kind == 7 and dst % SECT:
                return self.die("bad flash address %#x" % dst)
            new = b"\xff" * n
            if kind == 6: new = bytes(x & y for x, y in zip(self.rd(dst, n), self.rd(self.w(inp + 8), n)))
            else: self.erased += 1
            self.ops += 1
            if self.ops == self.cut:
                uc.mem_write(dst, new[:n // 2])
                return self.die("power cut")
            uc.mem_write(dst, new)
            uc.mem_write(out, b"\x01")
        else: return self.die("unknown secure call %d" % kind)
        uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def call(self, f, *args):
        uc, sp = self.uc, RAM + 0x1F000
        for i, a in enumerate(args[:4]): uc.reg_write((UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)[i], a)
        for i, a in enumerate(args[4:]): uc.mem_write(sp + 4 * i, struct.pack("<I", a))
        uc.reg_write(UC_ARM_REG_SP, sp); uc.reg_write(UC_ARM_REG_LR, RET | 1)
        try: uc.emu_start(f | 1, RET, timeout=50_000_000)
        except UcError as e: self.why = self.why or "%s at %#x" % (e, uc.reg_read(UC_ARM_REG_PC))
        return uc.reg_read(UC_ARM_REG_R0)

    def store(self, name, data):
        t = b"".join(struct.pack("<H", 0xE800 + ord(c) - 65) for c in name)
        self.uc.mem_write(RAM, t); self.uc.mem_write(RAM + 0x100, data)
        self.call(0x1039B0, 0x11, RAM, len(t), len(data) - 8, 8, 0, 0)
        self.call(0x10405C, 0x11, RAM, len(t), 0, RAM + 0x100, len(data))

    def retire(self, name):
        self.uc.mem_write(RAM, b"".join(struct.pack("<H", 0xE800 + ord(c) - 65) for c in name))
        self.call(0x103F98, 0x11, RAM, 2 * len(name), 0)

    def flash(self): return self.rd(AR, SIZE)


def records(f):
    """{name: contents} of what is in use, bytes of the rest"""
    p, live, dead = SIZE - 44, {}, 0
    while p >= 0 and u32(f, p) == 0x23455432:
        n = u32(f, p + 16)
        if u32(f, p + 4) == 0xFF: live[f[p + 28:p + 28 + u32(f, p + 24)]] = f[p - (n + 3 & ~3):p][:n]
        else: dead += n + 47 & ~3
        p -= n + 47 & ~3
    return live, dead


def cut_at(a):
    flash, code, k = a
    c = Calc(flash, code, k); c.call(0x103A1C)
    return records(c.flash())[0], c.why


if __name__ == "__main__":
    bad = []
    def check(name, ok, more=""):
        print("ok  " if ok else "FAIL", name, "" if ok else more, flush=True)
        if not ok: bad.append(name)
    d = Path(tempfile.mkdtemp(prefix="a84clean"))
    (d / "t.c").write_text('typedef unsigned int u32;\n#include "%s"\nint full(void) { return ar_full(); }\nu32 dead(void) { return ar_dead(); }\n'
                           % (T.parents[1] / "mploader/clean.h"))
    subprocess.run([CC + "gcc", "-mthumb", "-mcpu=cortex-m33", "-Os", "-nostdlib", "-ffreestanding", "-Wl,-Ttext=%#x" % CODE,
                    "-Wl,-e,full", "-o", d / "t.elf", d / "t.c"], check=True)
    subprocess.run([CC + "objcopy", "-O", "binary", "-j", ".text", d / "t.elf", d / "t.bin"], check=True)
    sym = {l.split()[2]: int(l.split()[0], 16) for l in subprocess.check_output([CC + "nm", d / "t.elf"], text=True).splitlines()}
    code = (d / "t.bin").read_bytes()

    rnd, c = random.Random(84), Calc(code=code)
    big = {n: rnd.randbytes(k) for n, k in (("MPIM", 65000), ("MPIX", 24903), ("MPIP", 60748), ("MPIQ", 50542))}
    check("an empty Archive is left alone", c.call(sym["full"]) == 0)
    for i, (n, v) in enumerate(big.items()):
        c.store(n, v)
        for k in range(20):                         # saves in between, as they happen
            name = "SAVE" + "ABCDE"[k % 5]
            if i or k > 4: c.retire(name)
            c.store(name, rnd.randbytes(rnd.randrange(20, 520)))
    k = 0
    while c.call(0x103BB0) > 60000 and not c.why:   # until little is left
        name = "SAVE" + "ABCDE"[k % 5]; k += 1
        c.retire(name); c.store(name, rnd.randbytes(rnd.randrange(400, 520)))
    full = c.flash(); live, dead = records(full)
    check("built with the calculator's own routines", not c.why and len(live) == 9 and dead > 60000, c.why)
    check("bytes of old records counted right", c.call(sym["dead"]) == dead)
    check("time to clean", c.call(sym["full"]) == 1)
    left, c.ops, c.erased = c.call(0x103BB0), 0, 0
    c.call(0x103A1C)
    after, dead2 = records(c.flash())
    check("no error", not c.why, c.why)
    check("every record is whole", after == live, "%d of %d" % (sum(after.get(n) == v for n, v in live.items()), len(live)))
    check("the space is free again: %d, was %d" % (c.call(0x103BB0), left), dead2 == 0 and c.call(0x103BB0) == left + dead)
    check("not again right after", c.call(sym["full"]) == 0)
    n = c.ops
    print("     %d erased, %d operations on flash" % (c.erased, n))
    with ProcessPoolExecutor(8) as pool:
        cuts = list(pool.map(cut_at, [(full, code, k) for k in range(1, n + 1, max(1, n // 60))]))
    lost = [len(live) - sum(r.get(x) == v for x, v in live.items()) for r, _ in cuts]
    print("     power cut at %d places: in %d of them records are lost (at most %d of %d)" % (len(cuts), sum(map(bool, lost)), max(lost), len(live)))
    print("FAILED: " + ", ".join(bad) if bad else "PASS")
    sys.exit(bool(bad))
