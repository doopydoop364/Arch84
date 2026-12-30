#!/usr/bin/env python3
"""A CHIP-8 assembler for our own games.   python3 tools/c8asm.py GAME.s > GAME     (hex digits, as chip8 on the calculator reads them)
A game of somebody else's, from a file of bytes: xxd -p GAME.ch8 > GAME

One instruction per line, ; begins a comment, NAME: gives a place a name. Numbers: 12, 0x1F, 0b1010.
  cls  ret  exit  jp A  jp v0 A  call A  se/sne X N|Y  ld X N|Y  add X N|Y  or/and/xor/sub/subn/shr/shl X Y  rnd X N  drw X Y N  skp/sknp X
  ld i A   add i X   ld X dt   ld dt X   ld st X   ld X key   digit X   bcd X   save X   load X      db N ...  (bytes)"""
import re
import sys

REG = r"v([0-9a-f])"
OPS = [(r"cls", "00E0"), (r"ret", "00ee"), (r"exit", "00FD"), (r"jp v0 A", "BAAA"), (r"jp A", "1AAA"), (r"call A", "2AAA"), (r"se X Y", "5XY0"), (r"se X N", "3XNN"),
       (r"sne X Y", "9XY0"), (r"sne X N", "4XNN"), (r"ld i A", "AAAA"), (r"add i X", "FX1E"), (r"ld X dt", "FX07"), (r"ld dt X", "FX15"),
       (r"ld st X", "FX18"), (r"ld X key", "FX0A"), (r"digit X", "FX29"), (r"bcd X", "FX33"), (r"save X", "FX55"), (r"load X", "FX65"),
       (r"ld X Y", "8XY0"), (r"or X Y", "8XY1"), (r"and X Y", "8XY2"), (r"xor X Y", "8XY3"), (r"add X Y", "8XY4"), (r"sub X Y", "8XY5"),
       (r"shr X Y", "8XY6"), (r"subn X Y", "8XY7"), (r"shl X Y", "8XYE"), (r"ld X N", "6XNN"), (r"add X N", "7XNN"), (r"rnd X N", "CXNN"),
       (r"drw X Y S", "DXYS"), (r"skp X", "EX9E"), (r"sknp X", "EXA1")]


def assemble(text):
    lines, names, at = [], {}, 0x200
    for no, ln in enumerate(text.split("\n"), 1):
        ln = " ".join(re.sub(r";.*", "", ln).replace(",", " ").lower().split())
        m = re.match(r"(\w+):\s*(.*)", ln)
        if m:
            if m[1] in names:
                raise ValueError("line %d: %s is there twice" % (no, m[1]))
            names[m[1]] = at
            ln = m[2]
        if ln:
            lines.append((no, ln, at))
            at += len(ln.split()) - 1 if ln[:3] == "db " else 2

    def number(w, most):
        n = names[w] if w in names else int(w, 0)
        if not 0 <= n <= most:
            raise ValueError
        return n

    out = b""
    for no, ln, at in lines:
        try:
            if ln[:3] == "db ":
                out += bytes(number(w, 255) for w in ln.split()[1:])
                continue
            if at & 1:
                raise ValueError("an odd place")
            w = ln.split()
            for pat, code in OPS:
                p = pat.split()
                if len(p) != len(w):
                    continue
                for a, b in zip(p, w):
                    reg = re.fullmatch(REG, b)
                    if a in "XY" and reg:
                        code = code.replace(a, reg[1].upper())
                    elif a in "ANS" and not reg and b not in ("i", "dt", "st", "key"):
                        d = {"A": 3, "N": 2, "S": 1}[a]
                        # (AAAA: "ld i A" is Annn, so only the last three)
                        code = code[:4 - d] + "%0*X" % (d, number(b, 16 ** d - 1))
                    elif a != b:
                        break
                else:
                    out += bytes.fromhex(code)
                    break
            else:
                raise ValueError("no such instruction")
        except ValueError as e:
            raise ValueError("line %d: %s (%s)" % (no, ln, e)) from None
    return out


def hexed(name, data):
    h = data.hex()
    return "# %s, %d bytes\n" % (name, len(data)) + "".join(h[i:i + 60] + "\n" for i in range(0, len(h), 60))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    from pathlib import Path
    p = Path(sys.argv[1])
    print(hexed(p.stem, assemble(p.read_text())), end="")
