#!/usr/bin/env python3
"""port/arch84_chip8.c on the PC. The same random programs run in it and in a second machine, written here from the description of
the instructions and not from the C code: after every step all of both must be equal. python3 test_chip8_c.py"""
import ctypes
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def library(d):
    so = Path(d) / "c8.so"
    subprocess.run(["cc", "-O1", "-fsanitize=undefined,bounds", "-fno-sanitize-recover", "-shared", "-fPIC", "-DHOST", "-Wall", "-Wextra", "-o", so,
                    HERE.parent / "port/arch84_chip8.c"], check=True)
    return ctypes.CDLL(str(so))


class Model:
    """dots are a set of (x, y)"""
    def __init__(self, program, dice, new):
        self.m = [0] * 512 + list(program) + [0] * (3584 - len(program))
        self.v, self.i, self.pc, self.stack, self.dt, self.st, self.dots = [0] * 16, 0, 512, [], 0, 0, set()
        self.dice, self.new, self.why, self.held = dice, new, 0, None

    def step(self, keys):
        o = "%02X%02X" % (self.m[self.pc], self.m[(self.pc + 1) % 4096])
        here, v = self.pc, self.v
        x, y, nn, nnn = int(o[1], 16), int(o[2], 16), int(o[2:], 16), int(o[1:], 16)
        go = here + 2
        kind = o[0] + (o[3] if o[0] in "589" else o[2:] if o[0] in "EF" else "")
        if o == "00E0":
            self.dots = set()
        elif o == "00EE":
            if self.stack:
                go = self.stack.pop()
            else:
                self.why = 3
        elif o == "00FD":
            self.why = 1
        elif kind == "1":
            go, self.why = nnn, 1 if nnn == here else 0
        elif kind == "2":
            if len(self.stack) == 16:
                self.why = 3
            else:
                self.stack.append(go % 4096)
                go = nnn
        elif kind in ("3", "4", "50", "90"):
            same = v[x] == (nn if kind in "34" else v[y])
            go += 2 * (same == (kind in ("3", "50")))
        elif kind == "6":
            v[x] = nn
        elif kind == "7":
            v[x] = (v[x] + nn) % 256
        elif kind == "80":
            v[x] = v[y]
        elif kind in ("81", "82", "83"):
            v[x] = {"81": v[x] | v[y], "82": v[x] & v[y], "83": v[x] ^ v[y]}[kind]
            if not self.new:
                v[15] = 0
        elif kind in ("84", "85", "87"):
            r, f = {"84": (v[x] + v[y], v[x] + v[y] > 255), "85": (v[x] - v[y], v[x] >= v[y]), "87": (v[y] - v[x], v[y] >= v[x])}[kind]
            v[x] = r % 256
            v[15] = int(f)
        elif kind in ("86", "8E"):
            s = v[x if self.new else y]
            v[x] = s // 2 if kind == "86" else s * 2 % 256
            v[15] = s % 2 if kind == "86" else s // 128
        elif kind == "A":
            self.i = nnn
        elif kind == "B":
            go = nnn + v[x if self.new else 0]
        elif kind == "C":
            d = self.dice
            d ^= d << 13 & 0xFFFFFFFF
            d ^= d >> 17
            d ^= d << 5 & 0xFFFFFFFF
            self.dice = d
            v[x] = d // 256 % 256 & nn
        elif kind == "D":
            left, top = v[x] % 64, v[y] % 32
            new = {(left + b, top + r) for r in range(int(o[3], 16)) for b in range(8) if self.m[(self.i + r) % 4096] >> (7 - b) & 1}
            new = {p for p in new if p[0] < 64 and p[1] < 32}
            v[15] = int(bool(new & self.dots))
            self.dots ^= new
        elif kind in ("E9E", "EA1"):
            go += 2 * ((v[x] % 16 in keys) == (kind == "E9E"))
        elif kind == "F07":
            v[x] = self.dt
        elif kind == "F0A":
            if self.held is not None and self.held not in keys:
                v[x], self.held = self.held, None
            else:
                if self.held is None and keys:
                    self.held = min(keys)
                go = here
        elif kind == "F15":
            self.dt = v[x]
        elif kind == "F18":
            self.st = v[x]
        elif kind == "F1E":
            self.i = (self.i + v[x]) % 4096
        elif kind == "F29":
            self.i = v[x] % 16 * 5
        elif kind == "F33":
            for k, d in enumerate("%03d" % v[x]):
                self.m[(self.i + k) % 4096] = int(d)
        elif kind in ("F55", "F65"):
            for k in range(x + 1):
                if kind == "F55":
                    self.m[(self.i + k) % 4096] = v[k]
                else:
                    v[k] = self.m[(self.i + k) % 4096]
            if not self.new:
                self.i = (self.i + x + 1) % 4096
        else:
            self.why = 2
        self.pc = go % 4096

    def frame(self, keys, steps):
        for _ in range(steps):
            if not self.why:
                self.step(keys)
        self.dt, self.st = max(0, self.dt - 1), max(0, self.st - 1)


class Real:
    def __init__(self, lib, program, dice, new):
        self.lib, self.n = lib, lib.arch84_chip8_size()
        self.b = ctypes.create_string_buffer(struct.pack("<IB", dice, new).ljust(512, b"\0") + bytes(program), self.n + 16)
        self.b[self.n:] = b"\x5A" * 16

    def frame(self, keys, steps):
        return self.lib.arch84_chip8_run(self.b, sum(1 << k for k in keys), steps, 1)

    def all(self):
        r = self.b.raw
        assert r[self.n:] == b"\x5A" * 16, "wrote behind its end"
        scr, v = r[4096:4352], r[4608:4624]
        i, pc, sp, dt, st = struct.unpack("<HHBBB", r[4656:4663])
        dots = {(8 * b + k, y) for y in range(32) for b in range(8) for k in range(8) if scr[8 * y + b] >> (7 - k) & 1}
        return list(r[:4096]), list(v), i, pc, list(struct.unpack("<16H", r[4624:4656])[:sp]), dt, st, dots


def program(r):
    # mostly instructions that exist, and jumps that stay in the program
    out = []
    for _ in range(300):
        k = r.choice("0123456666777778888888899AAABCCDDDDDDEEFFFFFFFFFF")
        x, y, n = r.randrange(16), r.randrange(16), r.randrange(256)
        at = 0x200 + 2 * r.randrange(300)
        op = {"0": r.choice((0x00E0, 0x00EE)), "1": 0x1000 + at, "2": 0x2000 + at, "A": 0xA000 + r.choice((at, r.randrange(4096))), "B": 0xB000 + at,
              "5": 0x5000 + x * 256 + y * 16, "9": 0x9000 + x * 256 + y * 16, "8": 0x8000 + x * 256 + y * 16 + r.choice((0, 1, 2, 3, 4, 5, 6, 7, 14)),
              "E": 0xE000 + x * 256 + r.choice((0x9E, 0xA1)),
              "F": 0xF000 + x * 256 + r.choice((7, 0x0A, 0x15, 0x18, 0x1E, 0x29, 0x33, 0x55, 0x65))}.get(k, int(k, 16) * 4096 + x * 256 + n)
        if r.random() < .002:
            op = r.randrange(65536)
        out += [op >> 8, op & 255]
    return out


def main():
    with tempfile.TemporaryDirectory() as d:
        lib = library(d)
        seen, steps = set(), 0
        for seed in range(1500):
            r = random.Random(seed)
            p, dice, new = program(r), r.randrange(1, 1 << 32), seed & 1
            a, b = Model(p, dice, new), Real(lib, p, dice, new)
            b.frame(set(), 0)
            a.m[:80] = list(b.b.raw[:80])               # (the digits: looked at below)
            keys = set()
            for t in range(400):
                if r.random() < .2:
                    keys = {r.randrange(16) for _ in range(r.randrange(3))}
                op = a.m[a.pc] << 8 | a.m[(a.pc + 1) % 4096]
                seen.add((op >> 12, op & (15 if op >> 12 in (5, 8, 9) else 255 if op >> 12 in (0, 14, 15) else 0)))
                a.frame(keys, 1)
                why = b.frame(keys, 1)
                steps += 1
                assert (why, b.all()) == (a.why, (a.m, a.v, a.i, a.pc, a.stack, a.dt, a.st, a.dots)), "seed %d step %d: %04X" % (seed, t, op)
                if why:
                    break
        good = [s for s in seen if s[0] not in (0, 5, 8, 9, 14, 15) or s in {(0, 0xE0), (0, 0xEE), (5, 0), (9, 0), (14, 0x9E), (14, 0xA1)}
                or s[0] == 8 and s[1] in (0, 1, 2, 3, 4, 5, 6, 7, 14) or s[0] == 15 and s[1] in (7, 10, 0x15, 0x18, 0x1E, 0x29, 0x33, 0x55, 0x65)]
        assert len(good) == 34, len(good)
        rows = bytes(a.m[:80])
        print("\n".join("".join(format(rows[5 * k + y] >> 4, "04b").replace("0", " ").replace("1", "#") + " " for k in range(16)) for y in range(5)))
        print("%d steps of 1500 programs are equal, all 34 instructions" % steps)
    print("PASS")


if __name__ == "__main__":
    sys.exit(main())
