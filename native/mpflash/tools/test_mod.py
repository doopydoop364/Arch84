#!/usr/bin/env python3
"""The native module (native/netmod) and what loads it (port/arch84_mod.c), built for the calculator and run in an emulated processor.

Needs devkitARM, and unicorn and pyelftools as the build does:  ~/arch84-mpflash/.venv-emu/bin/python3 native/mpflash/tools/test_mod.py"""
import hashlib, random, struct, subprocess, sys, tempfile
from pathlib import Path
from unicorn import *
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[3]
CC = "/opt/devkitpro/devkitARM/bin/arm-none-eabi-"
PIC = "-fpic -msingle-pic-base -mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden".split()
CPU = "-mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft -Os -std=c99 -Wall -Wextra -Werror -ffreestanding".split()
CODE, FILE, RAM, STACK, RET = 0x24000000, 0x00B00000, 0x24100000, 0x24200000, 0x10000000
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11]
STUBS = """
#include <stdint.h>
#include <string.h>
void *memcpy(void *a, const void *b, size_t n) { uint8_t *x = a; const uint8_t *y = b; while (n--) *x++ = *y++; return a; }
void *memset(void *a, int c, size_t n) { uint8_t *x = a; while (n--) *x++ = (uint8_t)c; return a; }
__attribute__((naked)) int arch84_sha(const void *p, uint32_t n, uint8_t *to) { __asm__("nop\\n bx lr"); }
__attribute__((naked)) uint32_t clock_ms(void) { __asm__("movw r0, #1234\\n bx lr"); }
"""


def sh(*a): subprocess.run([str(x) for x in a], check=True)


def build(t):
    sh(CC + "gcc", "-c", *PIC, *CPU, "-ffunction-sections", ROOT / "native/netmod/mod.c", "-o", t / "mod.o")
    sh(CC + "gcc", "-shared", *PIC, *CPU, "-nostdlib", "-Wl,-Bsymbolic,--no-undefined,--no-warn-rwx-segments", "-Wl,-T," + str(ROOT / "native/netmod/mod.ld"), t / "mod.o", "-o", t / "mod.elf")
    sh(sys.executable, ROOT / "native/netmod/mk_mod.py", t / "mod.elf", t / "mod.bin", t / "mod_sum.h")
    (t / "stubs.c").write_text(STUBS)
    sh(CC + "gcc", *CPU, "-Wno-unused-parameter", "-fno-builtin", "-nostdlib", "-I", ROOT / "native/netmod", "-I", t, ROOT / "native/mpflash/port/arch84_mod.c", t / "stubs.c",
       "-Wl,-Ttext=%#x" % CODE, "-Wl,-e,arch84_mod_load", "-o", t / "door.elf")
    sh(CC + "objcopy", "-O", "binary", t / "door.elf", t / "door.bin")
    names = {}
    for ln in subprocess.run([CC + "nm", t / "door.elf"], capture_output=True, text=True, check=True).stdout.splitlines():
        a, _, n = ln.split()
        names[n] = int(a, 16)
    return (t / "mod.bin").read_bytes(), (t / "door.bin").read_bytes(), names


class Machine:
    def __init__(self, door, names, file):
        self.names, self.why = names, ""
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(CODE, 0x10000, UC_PROT_READ | UC_PROT_EXEC)
        uc.mem_map(FILE, 0x10000, UC_PROT_READ | UC_PROT_EXEC)          # (the Archive: nobody writes there)
        uc.mem_map(RAM, 0x20000, UC_PROT_READ | UC_PROT_WRITE)          # (and nothing runs from here)
        uc.mem_map(STACK, 0x4000, UC_PROT_READ | UC_PROT_WRITE)
        uc.mem_map(RET, 0x1000)
        uc.mem_write(CODE, door)
        uc.mem_write(FILE, file)
        uc.mem_write(RAM, b"\xaa" * 0x20000)
        a = names["arch84_sha"] & ~1
        uc.hook_add(UC_HOOK_CODE, self.sha, begin=a, end=a)

    def sha(self, uc, *_):
        p, n, to = (uc.reg_read(r) for r in R[:3])
        uc.mem_write(to, hashlib.sha256(bytes(uc.mem_read(p, n))).digest())
        uc.reg_write(R[0], 1)

    def call(self, name, *args):
        uc, sp = self.uc, STACK + 0x3F00
        for i, r in enumerate(R[4:]): uc.reg_write(r, 0x11111111 * (i + 1))
        for i, a in enumerate(args[:4]): uc.reg_write(R[i], a)
        for i, a in enumerate(args[4:]): uc.mem_write(sp + 4 * i, struct.pack("<I", a))
        uc.reg_write(UC_ARM_REG_SP, sp); uc.reg_write(UC_ARM_REG_LR, RET | 1)
        uc.emu_start(self.names[name] | 1, RET, timeout=20_000_000)
        assert uc.reg_read(UC_ARM_REG_PC) == RET, "it did not come back"
        assert uc.reg_read(UC_ARM_REG_SP) == sp, "the stack is not as it was"
        assert [uc.reg_read(r) for r in R[4:]] == [0x11111111 * (i + 1) for i in range(8)], "r4 to r11 (r9!) are not as they were"
        return uc.reg_read(R[0])


def check(what, ok):
    print("%-60s %s" % (what, "ok" if ok else "FAILED"))
    if not ok: sys.exit(1)


def main():
    with tempfile.TemporaryDirectory() as t:
        mod, door, names = build(Path(t))
    n = len(mod)
    head = struct.unpack_from("<8I", mod)
    size = head[3] + head[4]
    m = Machine(door, names, mod)
    check("it knows its own module, and how much memory it wants", m.call("arch84_mod_size", FILE, n) == size)
    ram, arg, api = RAM + 0x1000, RAM + 0x8000, RAM + 0x9000
    check("loads", m.call("arch84_mod_load", FILE, n, ram) == 1)
    around = bytes(m.uc.mem_read(ram - 64, 64)) + bytes(m.uc.mem_read(ram + size, 64))
    check("writes nothing beside its memory", around == b"\xaa" * 128)
    m.uc.mem_write(api, struct.pack("<3I", names["clock_ms"] | 1, 0, 0))
    m.uc.mem_write(arg, struct.pack("<5I", 20, 3, 0, 0, 0))
    got = [m.call("arch84_mod_call", FILE, ram, api, 0, arg, 5)] + list(struct.unpack("<5I", m.uc.mem_read(arg, 20)))
    check("runs: data, zeros, both kinds of pointers, a call back", got == [41, 20, 3, 23, ord("8") << 8 | ord("4"), 1234])
    got = [m.call("arch84_mod_call", FILE, ram, api, 0, arg, 5)] + list(struct.unpack("<5I", m.uc.mem_read(arg, 20)))
    check("keeps its data until the next call", got[:4] == [42, 20, 3, 46])
    check("an unknown number is refused", m.call("arch84_mod_call", FILE, ram, api, 77, arg, 5) == 0xFFFFFFFF)
    m.call("arch84_mod_load", FILE, n, ram + 0x2000)
    check("loaded a second time: from the beginning, elsewhere", m.call("arch84_mod_call", FILE, ram + 0x2000, api, 0, arg, 5) == 41)

    def refused(bad, length):
        x = Machine(door, names, bad)
        return x.call("arch84_mod_size", FILE, length) == 0 and x.call("arch84_mod_load", FILE, length, ram) == 0 and bytes(x.uc.mem_read(ram, size)) == b"\xaa" * size
    rnd = random.Random(1)
    check("any changed byte is refused, and nothing is written", all(refused(mod[:i] + bytes([mod[i] ^ 1 << rnd.randrange(8)]) + mod[i + 1:], n) for i in range(n)))
    check("so is a shorter or a longer one", refused(mod, n - 4) and refused(mod + bytes(4), n + 4) and refused(mod, 0))
    m.uc.mem_write(FILE + 0x1002, mod)
    check("and one at an odd place", m.call("arch84_mod_size", FILE + 0x1002, n) == 0)


if __name__ == "__main__":
    main()
