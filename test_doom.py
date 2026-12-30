#!/usr/bin/env python3
"""native/doom/trimwad.py with a small made-up game file (nothing of Doom's data is in this repository)."""
import struct
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "native/doom"))
import trimwad as T

INFO = """const state_t states[NUMSTATES] = {
    {SPR_TROO,0,-1,S_NULL,0,0,0},	// S_NULL
    {SPR_PLAY,0,-1,S_NULL,0,0,0},	// S_PLAY
    {SPR_POSS,0,10,S_POSS2,0,0,AI_A_Look},	// S_POSS
    {SPR_GORE,0,-1,S_NULL,0,0,0},	// S_POSS2
    {SPR_SARG,0,-1,S_NULL,0,0,0},	// S_SARG
    {SPR_CLIP,0,-1,S_NULL,0,0,0},	// S_CLIP
};
const mobjinfo_t mobjinfo[NUMMOBJTYPES] = {
"""
for name, number, state in (("PLAYER", -1, "PLAY"), ("POSSESSED", 3004, "POSS"), ("SERGEANT", 3002, "SARG"), ("CLIP", 2007, "CLIP"), ("PUFF", -1, "NULL"),
                            ("BLOOD", -1, "NULL"), ("TFOG", -1, "NULL"), ("IFOG", -1, "NULL"), ("ROCKET", -1, "NULL")):
    INFO += "    {		// MT_%s\n	%d,		// doomednum\n	S_%s,		// spawnstate\n	S_NULL		// raisestate\n    },\n\n" % (name, number, state)


def picture(cols):
    d, body = struct.pack("<4h", len(cols), len(cols[0]), 0, 0), b""
    at = []
    for c in cols:
        at.append(8 + 4 * len(cols) + len(body))
        body += bytes([0, len(c), 0, *c, 0, 255])
    return d + struct.pack("<%dI" % len(at), *at) + body


def level(thing, wall, flat):
    side = struct.pack("<hh8s8s8sH", 0, 0, b"-", b"-", wall, 0)
    rows = {"THINGS": struct.pack("<5h", 0, 0, 0, thing, 7), "SIDEDEFS": side, "SECTORS": struct.pack("<hh8s8shhh", 0, 99, flat, flat, 0, 0, 0)}
    return [[n, rows.get(n, b"x")] for n in "THINGS LINEDEFS SIDEDEFS VERTEXES SEGS SSECTORS NODES SECTORS REJECT BLOCKMAP".split()]


def texture(name, patch):
    return struct.pack("<8sihhih5h", name, 0, 8, 8, 0, 1, 0, 0, patch, 1, 0)


def wad():
    walls = [texture(b"SKY1", 0), texture(b"SW1A", 1), texture(b"SW2A", 2), texture(b"BRICK", 3)]
    table = struct.pack("<I4I", 4, *(20 + 32 * i for i in range(4))) + b"".join(walls)
    one = picture([[1] * 8] * 8)
    out = [["PLAYPAL", bytes(v for i in range(256) for v in (i, i, i))], ["DEMO1", bytes([109, 2, 1, 2, 0])], ["DEMO2", bytes([109, 2, 1, 1, 5])],
           ["TITLEPIC", b"title"], ["CREDIT", b"names"], ["E1M1", b""], *level(3004, b"SW1A", b"F1"), ["E1M2", b""], *level(3002, b"BRICK", b"F2"),
           ["TEXTURE1", table], ["PNAMES", struct.pack("<I", 4) + b"".join(n.ljust(8, b"\0") for n in (b"PSKY", b"PA", b"PB", b"PC"))], ["S_START", b""]]
    out += [[n, one + n.encode()] for n in ("PLAYA1", "PLAYN0", "POSSA1", "GOREA0", "SARGA1", "CLIPA0", "PISGA0")]
    out += [["S_END", b""], ["P_START", b""], *([n, picture([[10 + i] * 8, [11 + i] * 8, [200] * 8])] for i, n in enumerate(("PSKY", "PA", "PB", "PC"))),
            ["P_END", b""], ["F_START", b""], ["F_SKY1", b"s" * 64], ["F1", b"1" * 64], ["F2", b"2" * 64], ["F_END", b""]]
    return T.write(out)


class Trim(unittest.TestCase):
    def setUp(self):
        self.out = T.read(T.trim(wad(), [1], INFO)[0])
        self.d = dict(map(tuple, self.out))

    def test_reads_what_it_writes(self):
        self.assertEqual(T.write(T.read(wad())), wad())

    def test_only_the_level_and_its_monsters(self):
        names = [n for n, _ in self.out]
        self.assertIn("E1M1", names)
        self.assertNotIn("E1M2", names)
        self.assertEqual(names.count("THINGS"), 1)
        # its monster, what that turns into and what it drops; the weapon in the hand
        self.assertEqual([n for n in names[names.index("S_START") + 1:names.index("S_END")]],
                         ["PLAYA1", "PLAYN0", "POSSA1", "GOREA0", "CLIPA0", "PISGA0"])
        self.assertEqual(self.d["PLAYA1"], self.d["PLAYN0"])

    def test_flats_and_textures_keep_their_numbers(self):
        old = [n for n, _ in T.read(wad())]
        names = [n for n, _ in self.out]
        for a, b in (("F_START", "F_END"), ("P_START", "P_END")):
            self.assertEqual(names[names.index(a):names.index(b)], old[old.index(a):old.index(b)])
        self.assertEqual((self.d["F1"], self.d["F2"], self.d["PC"]), (b"1" * 64, b"", b""))
        rows = T.textures(self.d["TEXTURE1"])
        self.assertEqual([n for n, _ in rows], ["SKY1", "SW1A", "SW2A", "BRICK"])
        self.assertEqual([p for _, p in rows][:3], [[0], [1], [2]])     # (both sides of the switch)
        self.assertTrue(self.d[["PSKY", "PA", "PB", "PC"][rows[3][1][0]]])     # the one not used: a picture that is there

    def test_demos_only_of_levels_that_are_there(self):
        self.assertEqual(self.d["DEMO1"], self.d["DEMO2"])
        self.assertEqual(self.d["DEMO1"][3], 1)
        self.assertEqual(self.d["CREDIT"], b"title")

    def test_refuses_levels_that_cannot_work(self):
        for maps in ([2], [3]):         # no level 1
            self.assertRaises(ValueError, T.trim, wad(), maps, INFO)
        other = [[n, bytes([109, 2, 1, 2, 0]) if n[:4] == "DEMO" else d] for n, d in T.read(wad())]
        self.assertRaises(ValueError, T.trim, T.write(other), [1], INFO)        # no demo of a level that is there
        T.trim(T.write(other), [1, 2], INFO)

    def test_columns_that_look_alike(self):
        grey = [(i, i, i) for i in range(256)]
        p = picture([[10] * 8, [12] * 8, [12] * 8, [200] * 8])
        self.assertEqual(T.soften(p, grey, 0), p)
        two = T.columns(T.soften(p, grey, 12, 2))
        self.assertEqual([c[3] for c in two], [10, 10, 12, 200])        # never more than 2 in a row
        self.assertEqual([c[3] for c in T.columns(T.soften(p, grey, 12, 4))], [10, 10, 10, 200])
        self.assertEqual([c[3] for c in T.columns(T.soften(p, grey, 11, 4))], [10, 12, 12, 200])
        holes = picture([[10] * 8, [10] * 7])                           # another shape: stays
        self.assertEqual(len(set(T.columns(T.soften(holes, grey, 999, 4)))), 2)


if __name__ == "__main__":
    unittest.main()
