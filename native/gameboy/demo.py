#!/usr/bin/env python3
"""demo.py OUT.gb: a small Game Boy program of our own. The arrows move a square, A turns the colours round, and the row at the top says how
often it was started (ten at most): that number is in the cartridge's battery RAM."""
import sys

SOURCE = """
        F044 FE90 jr_c:start            ; wait for the blank part of the picture, then the screen off
        AF E040
        3E0A EA0000                     ; the cartridge's RAM on, one start more
        2100A0 34 7E EA10C0
        210080 010020                   ; the picture's memory: empty
clear:  AF 22 0B 78 B1 jr_nz:clear
        2100FE 0EA0
hide:   AF 22 0D jr_nz:hide
        211080 0610 3EFF                ; tile 1: full, tile 2: lines
one:    22 05 jr_nz:one
        0608
two:    3E55 22 AF 22 05 jr_nz:two
        210098 010004                   ; the ground: tiles 0 and 2 by turns
ground: 7D CB37 0F AD E601 87 22 0B 78 B1 jr_nz:ground
        FA10C0 FE0B jr_c:few
        3E0A
few:    47 2104FE 0E10                  ; that many sprites, 12 dots apart
row:    3E18 22 79 22 C60C 4F 3E01 22 AF 22 05 jr_nz:row
        3E50 EA00C0 EA01C0
        3EE4 E048 3E93 E040
        AF E00F 3E01 E0FF FB
loop:   76
        2100FE FA00C0 22 FA01C0 22 3601
        3E10 E000 F000 1F 3EE4 jr_c:same    ; A is down: bit 0 is 0
        3E1B
same:   E047
        3E20 E000 F000 2F 47
        FA01C0 CB40 jr_z:left
        3C
left:   CB48 jr_z:keepx
        3D
keepx:  EA01C0 FA00C0 CB50 jr_z:down
        3D
down:   CB58 jr_z:keepy
        3C
keepy:  EA00C0 jr:loop
"""
JR = {"jr": 0x18, "jr_nz": 0x20, "jr_z": 0x28, "jr_c": 0x38}


def code(source, at=0x150):
    out, names, jumps = bytearray(), {"start": at}, []
    for ln in source.split("\n"):
        for w in ln.split(";")[0].split():
            if w[-1] == ":":
                names[w[:-1]] = at + len(out)
            elif w[:2] == "jr":
                k, to = w.split(":")
                jumps.append((len(out) + 1, to))
                out += bytes([JR[k], 0])
            else:
                out += bytes.fromhex(w)
    for i, to in jumps:
        d = names[to] - (at + i + 1)
        assert -128 <= d < 128, to
        out[i] = d & 255
    return bytes(out)


def rom():
    b = bytearray(0x8000)
    b[0x40] = 0xD9
    b[0x100:0x104] = b"\0\xC3\x50\x01"
    b[0x134:0x13E] = b"ARCH84DEMO"
    b[0x147], b[0x149] = 3, 2                           # MBC1, 8 KB with a battery
    c = code(SOURCE)
    b[0x150:0x150 + len(c)] = c
    b[0x14D] = sum(-x - 1 for x in b[0x134:0x14D]) & 255
    return bytes(b)


if __name__ == "__main__":
    with open(sys.argv[1], "wb") as f:
        f.write(rom())
