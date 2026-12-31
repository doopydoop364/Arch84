#!/usr/bin/env python3
"""The bar at the top of the screen: Python only gets shades of grey there, so the violet bar of the pairing's question cannot be drawn by a program
(docs/NETWORK_PLAN.md). The functions of native/mpflash/port/arch84_gfx.c, compiled for this computer."""
import ctypes
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

PORT = Path(__file__).resolve().parent / "native/mpflash/port"
VIOLET = 160 >> 3 << 11 | 255 >> 3


@unittest.skipUnless(shutil.which("gcc"), "no gcc")
class TopBar(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        s = (PORT / "arch84_gfx.c").read_text()

        def part(a, b):
            i = s.index(a)
            return s[i:s.index(b, i)]
        c = """#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define W 320
#define H 240
#define FONT_H 1
#define API(off) ((void *)picture)
uint16_t picture[W * H];
static uint16_t color;
static int d0 = H, d1;
static void flush(void) { }
static void text(const char *s, size_t n, int x, int y) { (void)s; (void)n; (void)x; (void)y; }
"""
        c += part("/* The bar, 30 rows, is ours", "static void text(") + part("#define RGB(", "static void bar(") + part("/* the bar of a question", "void arch84_gfx_init(")
        c += "void python(uint16_t c, int x, int y, int w, int h) { color = c; fill(x, y, w, h); }\n"
        cls.d = tempfile.TemporaryDirectory()
        Path(cls.d.name, "t.c").write_text(c)
        subprocess.run(["gcc", "-shared", "-fPIC", "-w", "-o", cls.d.name + "/t.so", cls.d.name + "/t.c"], check=True)
        cls.c = ctypes.CDLL(cls.d.name + "/t.so")
        cls.c.arch84_top.restype = ctypes.c_uint16
        cls.picture = (ctypes.c_uint16 * (320 * 240)).in_dll(cls.c, "picture")

    @classmethod
    def tearDownClass(cls):
        cls.d.cleanup()

    def row(self, y):
        return set(self.picture[320 * y:320 * y + 320])

    def grey(self, y):
        return all(p >> 11 == p >> 6 & 31 == p & 31 for p in self.row(y))

    def test_every_color_becomes_grey(self):
        for c in range(65536):
            t = self.c.arch84_top(c)
            self.assertTrue(t >> 11 == t >> 6 & 31 == t & 31, c)
            if c >> 11 == c >> 6 & 31 == c & 31:
                self.assertEqual(t, c)              # (what is grey stays: t_bar knows the bar by its color)

    def test_a_program_cannot_draw_the_bar(self):
        self.c.python(VIOLET, 0, 0, 320, 40)
        self.assertEqual([self.grey(y) for y in (0, 29, 30)], [True, True, False])
        self.assertEqual(self.row(30), {VIOLET})
        for y in range(30):                         # red and blue by turns look violet
            for x in range(320):
                self.c.python(0xF800 if (x + y) & 1 else 0x001F, x, y, 1, 1)
        self.assertTrue(all(self.grey(y) for y in range(30)))

    def test_the_question_can(self):
        self.c.arch84_asks(b"ARCH84 ASKS")
        self.assertTrue(all(self.row(y) == {VIOLET} for y in range(30)))
        self.c.python(VIOLET, 0, 0, 320, 30)        # and a program after it cannot
        self.assertTrue(self.grey(0))
        self.c.arch84_asks(None)
        self.assertTrue(all(self.grey(y) for y in range(30)))

    def test_nobody_else_writes_there(self):
        # whoever writes to the picture without fill() must know of this: a new one comes into this list after a look at its rows
        known = {"arch84_gfx.c", "arch84_front.c", "arch84_chip8.c", "arch84_net.c", "arch84_evapp.c", "embed.c"}
        self.assertEqual({p.name for p in PORT.glob("*.c") if re.search(r"\bfb\b|API\(0\)|SCREEN", p.read_text())}, known)
        self.assertIn("fb[i] = arch84_top(fb[i])", (PORT / "arch84_front.c").read_text())


if __name__ == "__main__":
    unittest.main()
