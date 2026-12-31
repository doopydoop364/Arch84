#!/usr/bin/env python3
"""The Game Boy core on the PC. Random programs run in the C code and in a second processor, written here from the description of the
instructions (by the bits of each code, not as the big table in gb_cpu.c), and random pictures are compared with one that is worked out
dot by dot. No game and no test ROM by others is needed. python3 test_gb.py"""
import ctypes as c
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
P16 = c.c_void_p * 16


class GB(c.Structure):
    _fields_ = [("f", c.c_uint8), ("a", c.c_uint8), ("bc", c.c_uint16), ("de", c.c_uint16), ("hl", c.c_uint16), ("sp", c.c_uint16), ("pc", c.c_uint16),
                ("ime", c.c_uint8), ("ei", c.c_uint8), ("halted", c.c_uint8), ("bad", c.c_uint8), ("now", c.c_uint32), ("stop", c.c_uint32),
                ("rd", P16), ("wr", P16), ("line_at", c.c_uint32), ("div_at", c.c_uint32), ("tima_at", c.c_uint32),
                ("ly", c.c_uint8), ("wline", c.c_uint8), ("keys", c.c_uint8), ("rom", c.c_void_p),
                ("rom_size", c.c_uint32), ("ram_size", c.c_uint32), ("ram", c.c_void_p), ("mbc", c.c_uint8), ("ram_on", c.c_uint8), ("mode", c.c_uint8),
                ("bank_hi", c.c_uint8), ("bank", c.c_uint16), ("vram", c.c_uint8 * 0x2000), ("wram", c.c_uint8 * 0x2000),
                ("oam", c.c_uint8 * 0xA0), ("io", c.c_uint8 * 0x80), ("hram", c.c_uint8 * 0x80), 
                ("sent_at", c.c_uint32), ("window", c.c_uint8), ("again", c.c_uint8), ("before", c.c_uint8), ("over", c.c_uint8), ("shade", c.c_uint8 * 32), ("line", c.c_uint8 * 176)]


LINE_C = c.CFUNCTYPE(None, c.c_void_p, c.c_int, c.POINTER(c.c_uint8), c.POINTER(c.c_uint8))


def LINE(f=None):
    """f(arg, y, the 160 shades)"""
    return LINE_C(lambda a, y, d, s: f(a, y, [s[k] for k in d[:160]])) if f else LINE_C()


def library(d):
    so = Path(d) / "gb.so"
    # (the pointers of the memory map begin before their arrays on purpose)
    subprocess.run(["cc", "-O1", "-fsanitize=undefined", "-fno-sanitize=pointer-overflow", "-fno-sanitize-recover", "-shared", "-fPIC", "-Wall", "-Wextra",
                    "-o", so, HERE / "gb.c", HERE / "gb_cpu.c"], check=True)
    lib = c.CDLL(str(so))
    lib.gb_run.argtypes = [c.POINTER(GB)]
    lib.gb_frame.argtypes = [c.POINTER(GB), LINE_C, c.c_void_p]
    lib.gb_start.argtypes = [c.POINTER(GB), c.c_void_p, c.c_uint32, c.c_void_p]
    return lib


class CPU:
    """x: the two highest bits of the code, y the next three, z the last three. r: B C D E H L - A"""
    BAD = {0xD3, 0xDB, 0xDD, 0xE3, 0xE4, 0xEB, 0xEC, 0xED, 0xF4, 0xFC, 0xFD}

    def __init__(self, mem, r):
        self.m, self.t = mem, 0
        self.r = [r.randrange(256) for _ in range(8)]
        self.z, self.n, self.h, self.c = (r.random() < .5 for _ in range(4))
        self.sp, self.pc, self.on = r.randrange(65536), r.randrange(65536), False

    def fetch(self):
        b = self.m[self.pc]
        self.pc = (self.pc + 1) % 65536
        return b

    def word(self):
        lo = self.fetch()
        return lo + 256 * self.fetch()

    def hl(self):
        return self.r[4] * 256 + self.r[5]

    def get(self, i):
        return self.m[self.hl()] if i == 6 else self.r[i]

    def put(self, i, v):
        if i == 6:
            self.m[self.hl()] = v % 256
        else:
            self.r[i] = v % 256

    def pair(self, i, last="sp"):
        if i == 3:
            return self.sp if last == "sp" else self.r[7] * 256 + 128 * self.z + 64 * self.n + 32 * self.h + 16 * self.c
        return self.r[2 * i] * 256 + self.r[2 * i + 1]

    def set_pair(self, i, v, last="sp"):
        v %= 65536
        if i < 3:
            self.r[2 * i], self.r[2 * i + 1] = divmod(v, 256)
        elif last == "sp":
            self.sp = v
        else:
            self.r[7] = v // 256
            self.z, self.n, self.h, self.c = (bool(v >> k & 1) for k in (7, 6, 5, 4))

    def push(self, v):
        for b in (v // 256, v % 256):
            self.sp = (self.sp - 1) % 65536
            self.m[self.sp] = b

    def pop(self):
        lo = self.m[self.sp]
        hi = self.m[(self.sp + 1) % 65536]
        self.sp = (self.sp + 2) % 65536
        return lo + 256 * hi

    def cond(self, y):
        return [not self.z, self.z, not self.c, self.c][y]

    def alu(self, y, v):
        a, k = self.r[7], int(self.c) if y in (1, 3) else 0
        self.n = y in (2, 3, 7)
        if y < 2:
            r, self.h, self.c = a + v + k, a % 16 + v % 16 + k > 15, a + v + k > 255
        elif self.n:
            r, self.h, self.c = a - v - k, a % 16 < v % 16 + k, a < v + k
        else:
            r, self.h, self.c = [a & v, a ^ v, a | v][y - 4], y == 4, False
        self.z = r % 256 == 0
        if y != 7:
            self.r[7] = r % 256

    def turn(self, y, v):
        old = int(self.c)
        bits = format(v, "08b")
        out = {0: bits[0], 2: bits[0], 4: bits[0], 1: bits[7], 3: bits[7], 5: bits[7], 7: bits[7], 6: "0"}[y]
        new = {0: bits[1:] + bits[0], 1: bits[7] + bits[:7], 2: bits[1:] + str(old), 3: str(old) + bits[:7], 4: bits[1:] + "0",
               5: bits[0] + bits[:7], 6: bits[4:] + bits[:4], 7: "0" + bits[:7]}[y]
        self.n = self.h = False
        self.c = out == "1"
        self.z = "1" not in new
        return int(new, 2)

    def step(self):
        op = self.fetch()
        x, y, z = op >> 6, op >> 3 & 7, op & 7
        p, q = y >> 1, y & 1
        t = 1
        if op == 0xCB:
            op = self.fetch()
            x, y, z = op >> 6, op >> 3 & 7, op & 7
            v = self.get(z)
            t = 2 if z != 6 else 3 if x == 1 else 4
            if x == 0:
                self.put(z, self.turn(y, v))
            elif x == 1:
                self.z, self.n, self.h = v // 2 ** y % 2 == 0, False, True
            else:
                self.put(z, v - v // 2 ** y % 2 * 2 ** y + (x == 3) * 2 ** y)
        elif x == 1:
            self.put(y, self.get(z))
            t = 2 if 6 in (y, z) else 1
        elif x == 2:
            self.alu(y, self.get(z))
            t = 2 if z == 6 else 1
        elif x == 0:
            if z == 0:
                if y == 0:
                    pass
                elif y == 1:
                    a = self.word()
                    self.m[a], self.m[(a + 1) % 65536] = self.sp % 256, self.sp // 256
                    t = 5
                else:
                    d = self.fetch()
                    t = 2
                    if y == 3 or self.cond(y - 4):
                        self.pc = (self.pc + d - 256 * (d > 127)) % 65536
                        t = 3
            elif z == 1 and q == 0:
                self.set_pair(p, self.word())
                t = 3
            elif z == 1:
                a, b = self.hl(), self.pair(p)
                self.n, self.h, self.c = False, a % 4096 + b % 4096 > 4095, a + b > 65535
                self.set_pair(2, a + b)
                t = 2
            elif z == 2:
                a = self.pair(min(p, 2))
                if q:
                    self.r[7] = self.m[a]
                else:
                    self.m[a] = self.r[7]
                if p > 1:
                    self.set_pair(2, a + (1 if p == 2 else -1))
                t = 2
            elif z == 3:
                self.set_pair(p, self.pair(p) + (-1 if q else 1))
                t = 2
            elif z in (4, 5):
                v = self.get(y)
                w = (v + (1 if z == 4 else -1)) % 256
                self.z, self.n, self.h = w == 0, z == 5, (v % 16 == 15) if z == 4 else (v % 16 == 0)
                self.put(y, w)
                t = 3 if y == 6 else 1
            elif z == 6:
                v = self.fetch()
                self.put(y, v)
                t = 3 if y == 6 else 2
            elif y < 4:
                self.r[7] = self.turn(y, self.r[7])
                self.z = False
            elif y == 4:                                # (decimal)
                a, k, hi = self.r[7], 0, self.c
                if self.h or not self.n and a % 16 > 9:
                    k += 6
                if self.c or not self.n and a > 153:
                    k += 96
                    hi = True
                a = (a - k if self.n else a + k) % 256
                self.r[7], self.z, self.h, self.c = a, a == 0, False, hi
            elif y == 5:
                self.r[7] = 255 - self.r[7]
                self.n = self.h = True
            else:
                self.n = self.h = False
                self.c = y == 6 or not self.c
        elif z == 0 and y < 4:
            t = 2
            if self.cond(y):
                self.pc = self.pop()
                t = 5
        elif op in (0xE0, 0xF0):
            a = 0xFF00 + self.fetch()
            t = 3
            if op == 0xE0:
                self.m[a] = self.r[7]
            else:
                self.r[7] = self.m[a]
        elif op in (0xE8, 0xF8):
            d = self.fetch()
            s = self.sp
            self.z, self.n, self.h, self.c = False, False, s % 16 + d % 16 > 15, s % 256 + d > 255
            r = s + d - 256 * (d > 127)
            t = 4 if op == 0xE8 else 3
            self.set_pair(3 if op == 0xE8 else 2, r)
        elif z == 1 and q == 0:
            self.set_pair(p, self.pop(), "af")
            t = 3
        elif op in (0xC9, 0xD9):
            self.pc = self.pop()
            t = 4
        elif op == 0xE9:
            self.pc = self.hl()
        elif op == 0xF9:
            self.sp = self.hl()
            t = 2
        elif z == 2 and y < 4 or op == 0xC3:
            a = self.word()
            t = 3
            if op == 0xC3 or self.cond(y):
                self.pc = a
                t = 4
        elif op in (0xE2, 0xF2):
            a = 0xFF00 + self.r[1]
            t = 2
            if op == 0xE2:
                self.m[a] = self.r[7]
            else:
                self.r[7] = self.m[a]
        elif op in (0xEA, 0xFA):
            a = self.word()
            t = 4
            if op == 0xEA:
                self.m[a] = self.r[7]
            else:
                self.r[7] = self.m[a]
        elif op in (0xF3, 0xFB):
            pass
        elif z == 4 or op == 0xCD:
            a = self.word()
            t = 3
            if op == 0xCD or self.cond(y):
                self.push(self.pc)
                self.pc = a
                t = 6
        elif z == 5:
            self.push(self.pair(p, "af"))
            t = 4
        elif z == 6:
            self.alu(y, self.fetch())
            t = 2
        else:
            assert z == 7
            self.push(self.pc)
            self.pc = 8 * y
            t = 4
        self.t += t


def processor(lib):
    seen, n = set(), 0
    for seed in range(400):
        r = random.Random(seed)
        mem = bytearray(r.randrange(256) for _ in range(65536))
        if seed & 1:                                    # half of them: more of the CB codes
            for i in range(0, 65536, 5):
                mem[i] = 0xCB
        flat = (c.c_uint8 * 65536)(*mem)
        g, m = GB(), CPU(mem, r)
        for i in range(16):
            g.rd[i] = g.wr[i] = c.addressof(flat)
        g.a, g.bc, g.de, g.hl, g.sp, g.pc = m.r[7], m.pair(0), m.pair(1), m.pair(2), m.sp, m.pc
        g.f = m.pair(3, "af") & 255
        for k in range(1500):
            op, at = mem[m.pc], m.pc
            if op in CPU.BAD or op in (0x10, 0x76):     # (not in this comparison)
                m.pc = g.pc = (m.pc + 1) % 65536
                continue
            seen.add((op, mem[(m.pc + 1) % 65536]) if op == 0xCB else op)
            m.step()
            g.stop = g.now + 1
            lib.gb_run(g)
            n += 1
            a = (g.a << 8 | g.f, g.bc, g.de, g.hl, g.sp, g.pc, g.now, g.bad)
            b = (m.pair(3, "af"), m.pair(0), m.pair(1), m.pair(2), m.sp, m.pc, m.t, 0)
            assert a == b, "seed %d, %02X at %04X:\nC      %s\nPython %s" % (seed, op, at, a, b)
            if k % 100 == 99:
                assert bytes(flat) == bytes(mem), "seed %d: the memory" % seed
        assert bytes(flat) == bytes(mem), "seed %d: the memory" % seed
    want = 256 - len(CPU.BAD) - 3 + 256
    assert len(seen) == want, "%d of %d codes" % (len(seen), want)
    print("processor: %d instructions are equal, all %d codes, their time too" % (n, want))


def picture(g, ly, wline):
    """a line, dot by dot"""
    io, v, out = g.io, g.vram, []
    lcdc = io[0x40]
    shade = lambda reg, k: io[reg] >> 2 * k & 3

    def dot(tile, x, y):
        return (v[16 * tile + 2 * y] >> (7 - x) & 1) + 2 * (v[16 * tile + 2 * y + 1] >> (7 - x) & 1)

    def ground(base, x, y):
        t = v[(0x1C00 if base else 0x1800) + y // 8 * 32 + x // 8]
        return dot(t if lcdc & 16 or t > 127 else 256 + t, x % 8, y % 8)
    tall = 16 if lcdc & 4 else 8
    row = [i for i in range(40) if g.oam[4 * i] - 16 <= ly < g.oam[4 * i] - 16 + tall][:10] if lcdc & 2 else []
    for x in range(160):
        b = 0
        if lcdc & 1:
            wx = io[0x4B] - 7
            if lcdc & 32 and ly >= io[0x4A] and x >= wx:
                b = ground(lcdc & 64, x - wx, wline)
            else:
                b = ground(lcdc & 8, (x + io[0x43]) % 256, (ly + io[0x42]) % 256)
        best = None
        for i in row:
            sy, sx, t, f = g.oam[4 * i:4 * i + 4]
            dx, dy = x - (sx - 8), ly - (sy - 16)
            if not 0 <= dx < 8:
                continue
            if f & 32:
                dx = 7 - dx
            if f & 64:
                dy = tall - 1 - dy
            if tall == 16:
                t &= 254
            k = dot(t + dy // 8, dx, dy % 8)
            if k and (best is None or (sx, i) < best[0]):
                best = ((sx, i), shade(0x49 if f & 16 else 0x48, k), f & 128)
        out.append(best[1] if best and not (best[2] and b) else shade(0x47, b))
    return out


def rom_of(code, kind=0, size=0x8000, ram=0, at={}):
    b = bytearray(size)
    b[0x100:0x103] = b"\xC3\x50\x01"
    b[0x147], b[0x149] = kind, ram
    b[0x150:0x150 + len(code)] = code
    for a, x in at.items():
        b[a:a + len(x)] = x
    return bytes(b)


def machine(lib, rom, ram=0x8000):
    g = GB()
    g.keep = (c.create_string_buffer(rom, len(rom)), c.create_string_buffer(ram))
    assert lib.gb_start(g, c.addressof(g.keep[0]), len(rom), c.addressof(g.keep[1])) == 0
    return g


def pictures(lib):
    n = 0
    for seed in range(60):
        r = random.Random(seed)
        g = machine(lib, rom_of(b"\x18\xFE"))           # (a jump to itself)
        for i in range(0x2000):
            g.vram[i] = r.randrange(256)
        for i in range(40):
            near = r.random() < .5                      # (many at one place: only ten of a line, and which is in front)
            g.oam[4 * i:4 * i + 4] = [r.randrange(60, 90) if near else r.randrange(176), r.randrange(60, 80) if near else r.randrange(176), r.randrange(256), r.randrange(256) & 0xF0]
        for a, v in ((0x40, 0x80 | r.randrange(128)), (0x42, r.randrange(256)), (0x43, r.randrange(256)), (0x47, r.randrange(256)), (0x48, r.randrange(256)),
                     (0x49, r.randrange(256)), (0x4A, r.randrange(160)), (0x4B, r.randrange(175))):
            g.io[a] = v
        w, bad = 0, []

        def line(_, y, d):
            nonlocal w, n
            if d[:160] != picture(g, y, w):
                bad.append(y)
            w += bool(g.io[0x40] & 1 and g.io[0x40] & 32 and y >= g.io[0x4A] and g.io[0x4B] < 167)
            n += 1
            if seed & 1 and r.random() < .1:            # (games change these from line to line, and the window goes on where it was)
                g.io[r.choice((0x42, 0x43, 0x4B, 0x4B))] = r.randrange(200)
        lib.gb_frame(g, LINE(line), None)
        assert not bad, "picture %d line %d" % (seed, bad[0])
    print("picture: %d lines are equal" % n)


def times(lib):
    # the blank picture's interrupt, HALT, EI's delay, the timer, DIV, LY, the buttons and the banks
    irq = {0x40: b"\x04\xD9", 0x48: b"\x14\xD9", 0x50: b"\x0C\xD9"}         # INC B, INC D, INC C; RETI
    code = bytes.fromhex("010000 110000 3E05 E0FF 3EF0 E006 E005 3E05 E007 AF E00F FB 76 18FD".replace(" ", ""))
    g = machine(lib, rom_of(code, at=irq))
    for _ in range(60):
        lib.gb_frame(g, LINE(), None)
    assert g.now == 60 * 17556 or g.now - 60 * 17556 < 8, g.now
    assert g.bc >> 8 == 60, "blank pictures: %d" % (g.bc >> 8)
    want = 60 * 17556 // (16 * 4)                        # (from 0xF0 on, a count each 4 cycles)
    assert abs((g.bc & 255) - want % 256) < 3, "timer: %d, not %d" % (g.bc & 255, want % 256)
    g = machine(lib, rom_of(bytes.fromhex("0600 3E40 E045 3E40 E041 3E02 E0FF AF E00F FB 76 F044 57 18FA".replace(" ", "")), at={0x48: b"\x04\xD9"}))
    for _ in range(10):
        lib.gb_frame(g, LINE(), None)
    assert (g.bc >> 8, g.de >> 8) == (10, 0x40), "LYC: %d times, LY %d" % (g.bc >> 8, g.de >> 8)
    # EI, then DI: never on. EI, then a counter: one instruction later
    g = machine(lib, rom_of(bytes.fromhex("0600 3E01 E0FF E00F FB F3 04 04 FB 04 04 18FE".replace(" ", "")), at={0x40: b"\x78\x76"}))
    lib.gb_frame(g, LINE(), None)
    assert g.a == 3 and g.halted, "EI: %d" % g.a
    g = machine(lib, rom_of(bytes.fromhex("3E20 E000 F000 47 3E10 E000 F000 4F 18FE".replace(" ", ""))))
    g.keys = 0x81                                       # right, start
    lib.gb_frame(g, LINE(), None)
    assert g.bc == 0xEED7 or g.bc == 0xEE00 | 0xD7, hex(g.bc)
    # banks: the number of each one is in its first byte; RAM keeps its own
    for kind, banks in ((3, 64), (0x13, 128), (0x1B, 256)):
        code, want = b"\x3E\x0A\xEA\x00\x00\x21\x00\xC0", []
        for k in (1, 2, 17, 31, 0x21, 63):
            code += bytes([0x3E, k & 31 if kind == 3 else k, 0xEA, 0x00, 0x20]) + (bytes([0x3E, k >> 5, 0xEA, 0x00, 0x40]) if kind == 3 else b"")
            code += b"\xFA\x00\x40\x22"
            want.append(k)
        code += b"\x3E\x01\xEA\x00\x60" * (kind == 3)
        for k in (0, 1, 2, 3):
            code += bytes([0x3E, k, 0xEA, 0, 0x40, 0x3E, 0x90 + k, 0xEA, 5, 0xA0])
        for k in (0, 1, 2, 3):
            code += bytes([0x3E, k, 0xEA, 0, 0x40, 0xFA, 5, 0xA0, 0x22])
            want.append(0x90 + k)
        code += b"\xAF\xEA\x00\x00\xFA\x05\xA0\x22\x18\xFE"
        want.append(255)                                # (switched off)
        g = machine(lib, rom_of(code, kind, banks * 0x4000, 3, {0x4000 * k: bytes([k & 255]) for k in range(1, banks)}))
        # (a large MBC1 changes the first half, too, when it switches the RAM: the program is in each of them)
        for k in range(32, banks if kind == 3 else 0, 32):
            c.memmove(c.addressof(g.keep[0]) + 0x4000 * k + 0x150, code, len(code))
        lib.gb_frame(g, LINE(), None)
        assert list(g.wram[:len(want)]) == want, (kind, list(g.wram[:len(want)]), want)
    # MBC2: 512 half bytes of its own, 16 banks; the address says which of the two is meant
    code = b"\x3E\x0A\xEA\x00\x00\x3E\x07\xEA\x00\x21\xFA\x00\x40\xEA\x00\xC0\x3E\x35\xEA\x03\xA0\xFA\x03\xA2\xEA\x01\xC0\xAF\xEA\x00\x00\xFA\x03\xA0\xEA\x02\xC0\x18\xFE"
    g = machine(lib, rom_of(code, 6, 16 * 0x4000, 0, {0x4000 * k: bytes([k]) for k in range(1, 16)}))
    lib.gb_frame(g, LINE(), None)
    assert (list(g.wram[:3]), g.ram_size) == ([7, 0xF5, 255], 512), list(g.wram[:3])
    # HALT until a button's interrupt; the cable with nobody there: 255 and an interrupt after 1,024 cycles; what is not there reads as ones
    g = machine(lib, rom_of(bytes.fromhex("0600 3E10 E000 3E10 E0FF AF E00F FB 76 18FD".replace(" ", "")), at={0x60: b"\x04\xD9"}))
    for k, n in ((0, 0), (1, 0), (16, 1), (16, 1), (0, 1), (16, 2)):                  # (the arrows are not asked for)
        g.keys = k
        lib.gb_frame(g, LINE(), None)
        assert g.bc >> 8 == n, (k, n, g.bc >> 8)
    g = machine(lib, rom_of(bytes.fromhex("0E00 3E08 E0FF AF E00F E001 FB 3E81 E002 0C F002 07 38FA F001 57 F04D 5F F015 67 F026 6F 18FE".replace(" ", "")), at={0x58: b"\x04\xD9"}))
    lib.gb_frame(g, LINE(), None)
    assert (g.de, g.hl, g.io[2]) == (0xFFFF, 0xFFF0, 1) and abs((g.bc & 255) - 1024 // 8) < 4, (hex(g.de), hex(g.hl), g.bc & 255)
    # the timer goes on DIV's beat: DIV written at 0, TIMA at 3, read at 9: it counted at 4 and 8. DIV again at 14: counted at 12, and once more
    # as the write takes the bit away (14 has it); read 3 later, before the next beat
    g = machine(lib, rom_of(bytes.fromhex("3E05 E007 AF E004 E005 00 00 00 F005 57 AF E004 F005 5F 18FE".replace(" ", ""))))
    lib.gb_frame(g, LINE(), None)
    assert g.de == 0x0204, hex(g.de)
    # HALT with an interrupt that waits, but is not let in: the next byte counts twice
    g = machine(lib, rom_of(bytes.fromhex("F3 0600 3E01 E0FF E00F 76 04 18FE".replace(" ", ""))))
    lib.gb_frame(g, LINE(), None)
    assert g.bc >> 8 == 2, g.bc >> 8
    # the window begins when LY is WY, and then stays; a WY that is already over: not in this picture
    for wy, want in ((40, 104), (200, 0)):
        g = machine(lib, rom_of(b"\x18\xFE"))
        for i in range(16):
            g.vram[16 + i] = 255
        for i in range(0x400):
            g.vram[0x1C00 + i] = 1
        g.io[0x40], g.io[0x47], g.io[0x4A], g.io[0x4B] = 0xF1, 0xE4, wy, 7
        dark = []

        def seen(_, y, d):
            dark.append(d[80] == 3)
            if y == 50:
                g.io[0x4A] = 20                     # (at 40 it was reached, 200 never)
            if y == 60:
                g.io[0x4A] = 143
        lib.gb_frame(g, LINE(seen), None)
        assert sum(dark) == want + (wy == 200), (wy, sum(dark))
    # a picture begins at its first line when the screen is switched on
    g = machine(lib, rom_of(bytes.fromhex("F044 FE50 20FA AF E040 0600 05 20FD 3E91 E040 F044 57 18FE".replace(" ", ""))))
    lib.gb_frame(g, LINE(), None)
    assert g.de >> 8 == 0 and g.ly == 153, (g.de >> 8, g.ly)
    print("time, interrupts, buttons, banks, cable, window: ok")


def demo(lib):
    # our own program (demo.py): the square goes where the arrows say, the starts are counted in the battery RAM
    import demo as D
    g, dots = machine(lib, D.rom()), {}
    ram = g.keep[1]
    ram[0] = 4
    show = LINE(lambda _, y, d: dots.__setitem__(y, bytes(d[:160])))

    def run(keys, n):
        g.keys = keys
        for _ in range(n):
            lib.gb_frame(g, show, None)
        return g.wram[1], g.wram[0], g.io[0x47]
    x, y, _ = run(0, 20)
    assert (x, y, ram.raw[0]) == (80, 80, 5) and not g.bad
    assert dots[12][8:20] == b"\3" * 8 + dots[12][16:20] and sum(dots[12][8 + 12 * i:16 + 12 * i] == b"\3" * 8 for i in range(12)) == 5
    assert run(1, 10)[:2] == (90, 80) and run(2, 20)[:2] == (70, 80) and run(4 | 1, 5)[:2] == (75, 75) and run(8, 30)[:2] == (75, 105)
    assert run(16, 2)[2] == 0x1B and run(0, 2)[2] == 0xE4
    assert dots[89][67:75] == dots[96][67:75] == b"\3" * 8
    print("our own program: ok")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        lib = library(d)
        times(lib)
        demo(lib)
        pictures(lib)
        processor(lib)
    print("PASS")
    sys.exit(0)
