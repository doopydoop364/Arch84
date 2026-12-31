#!/usr/bin/env python3
"""chip8 (A84QC), the assembler and our game. The machine itself is C: native/mpflash/tools/test_chip8_c.py compares it with the one used here."""
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import A84QC
from test_arch84 import mk, run
sys.path[:0] = ["tools", "native/mpflash/tools"]
import c8asm
import test_chip8_c as C

FONT = bytes.fromhex("F0909090F02060202070F010F080F0F010F010F09090F01010F080F010F0F080F090F0F010204040F090F090F0F090F010F0F090F09090E090E090E0F0808080F0E0909090E0F080F080F0F080F08080")
GAME = Path("repo/src/bricks/root/usr/share/chip8/bricks").read_text()


class Assembler(unittest.TestCase):
    def test_every_instruction(self):
        text = """a: cls
            ret
            jp a
            call b      ; forward
            se v1 0x12
            sne v1 v2
            se v1 v2
            ld i b
            add i v3
            ld va vb
            ld va 200
            ld va dt
            ld dt va
            ld st va
            ld va key
            shl va vb
            drw v1 v2 15
            sknp vf
            jp v0 b
            save v3
            b: db 1 0xFF 0b11
            db 9"""
        self.assertEqual(c8asm.assemble(text).hex(), "00e000ee1200222831129120 5120a228f31e8ab06ac8fa07fa15fa18fa0a8abed12fefa1b228f35501ff0309".replace(" ", ""))

    def test_mistakes_name_the_line(self):
        for text, what in (("cls\nld v1 256", "line 2"), ("jp nowhere", "line 1"), ("db 1\ncls", "odd"), ("fly v1", "no such"), ("a: cls\na: cls", "twice")):
            with self.assertRaisesRegex(ValueError, what):
                c8asm.assemble(text)


class Bricks(unittest.TestCase):
    def test_the_package_is_made_from_the_source(self):
        self.assertEqual(GAME, c8asm.hexed("bricks", c8asm.assemble(Path("repo/chip8/bricks.s").read_text())))

    def play(self, new, bot, frames):
        b = A84QC.program(GAME)
        m = C.Model(b[512:4096], 77, new)
        m.m[:80] = list(FONT)
        for t in range(frames):
            x = m.v[10] - m.v[14]
            m.frame(({4} if x < 3 else {6} if x > 4 else set()) if bot else set(), 11)
            self.assertEqual(m.why, 0)
        return m

    def test_somebody_who_follows_the_ball_gets_points(self):
        for new in (0, 1):
            m = self.play(new, True, 2400)
            self.assertGreater(m.v[7], 15)
            while m.m[m.pc:m.pc + 2] != [0xF1, 7]:      # (not in the middle of a hit, which takes some frames)
                m.step(set())
            self.assertEqual(m.v[6] + m.v[7], 64)
            bricks = {(x // 4, y) for x, y in m.dots if 8 <= y < 16 and y % 2 == 0 and (x, y) != (m.v[10], m.v[11])}
            self.assertEqual(len(bricks), m.v[6])

    def test_somebody_who_does_nothing_loses(self):
        m = self.play(0, False, 1500)
        self.assertEqual(m.v[8], 0)
        self.assertIsNone(m.held)           # (it waits for a key)


class Command(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        for d in ("/usr/share", "/usr/share/chip8"):
            if not self.sh.vfs.isdir(d):
                self.sh.vfs.mkdir(d)

    def play(self, args, ends=0, keys=()):
        """-> what the machine was given, texts, status, errors"""
        calls, texts, err, clock = [], [], [], [0]
        keys = list(keys)

        def chip8(b, steps, frames):
            calls.append((bytes(b), steps, frames))
            return ends if len(calls) == 3 else 0

        def key(wait):
            return keys.pop(0) if keys else 45 if wait or len(calls) == 5 else 0
        td = types.SimpleNamespace(set_color=lambda *a: None, fill_rect=lambda *a: None, draw_text=lambda x, y, s: texts.append(s))
        term = types.SimpleNamespace(td=td, ti=types.SimpleNamespace(get_key=key), reset=lambda: texts.append("reset"))
        g = types.ModuleType("ti_graphics")
        g.chip8 = chip8
        import A84FS
        with mock.patch.dict(sys.modules, ti_graphics=g), mock.patch.object(self.sh, "term", term), mock.patch.object(self.sh, "err", err.append), \
                mock.patch("time.sleep", lambda s: clock.__setitem__(0, clock[0] + 4)), \
                mock.patch.object(A84FS, "now_ms", lambda: 0x01020304 + clock[0]), mock.patch.object(A84FS, "ms_since", lambda t: 0x01020304 + clock[0] - t):
            st = A84QC.cmd_chip8(self.sh, args)
        return calls, texts, st, "".join(err)

    def test_a_game(self):
        self.sh.vfs.write("/usr/share/chip8/x", "# x\n00e0 12\n00 # end\n")
        calls, texts, st, err = self.play(["x"])
        self.assertEqual((st, err, len(calls), texts), (0, "", 5, ["CLEAR ends", "reset"]))
        b, steps, frames = calls[0]
        self.assertEqual((b[:5], b[512:517], len(b), steps, frames), (bytes([4, 3, 2, 1, 0]), b"\x00\xe0\x12\x00\x00", 4672, 11, 1))
        self.assertEqual(self.play(["-m", "-s", "30", "x"])[0][0][0][4], 1)
        self.assertEqual(self.play(["-m", "-s", "30", "x"])[0][0][1], 30)

    def test_how_it_ends(self):
        self.sh.vfs.write("/usr/share/chip8/x", "1200")
        self.assertEqual(self.play(["x"], 1)[1:], (["CLEAR ends", "- it has ended", "reset"], 0, ""))
        self.assertEqual(self.play(["x"], 2)[2:], (1, "chip8: stopped: an instruction that does not exist"))

    def test_files_that_are_no_games(self):
        for text in ("", "12 3", "hello!", "00" * 3585):
            self.sh.vfs.write("/tmp/x", text)
            self.assertEqual(self.play(["/tmp/x"])[2:], (1, "chip8: /tmp/x: not hex digits, or more than 3584 bytes"))
        self.assertEqual(self.play(["y"])[2:], (1, "chip8: y: no such game"))
        for args in (["-x"], ["-s", "0", "x"], ["a", "b"]):
            self.assertEqual(self.play(args)[2:], (2, A84QC.USAGE))

    def test_the_list_on_the_screen(self):
        # the icon on the desktop: choose, play, choose again, CLEAR
        import A84A2
        import A84TK
        sh, t = mk()
        t.rows, t.cols, t.reset = 12, 30, lambda: None
        self.assertNotIn("CHIP-8", [x[0] for x in A84A2.apps(sh)])
        sh.vfs.mkdir("/usr/share/chip8")
        for n in ("ball", "worm"):
            sh.vfs.write("/usr/share/chip8/" + n, "00E0")
        self.assertIn(["CHIP-8", "chip8 -l"], [x[:2] for x in A84A2.apps(sh)])
        seen, keys = [], [("enter", 1), ("enter", 0), ("clear", 0)]

        def choose(ui, rows, i=0, foot="", keys_="clear"):
            seen.append((list(rows), i, ui.msg))
            return keys.pop(0)
        real, played = A84QC.cmd_chip8, []

        def game(sh, args):
            if "-l" in args:
                return real(sh, args)
            played.append(args)
            return len(played) - 1
        with mock.patch.object(A84TK.App, "choose", choose), mock.patch.object(A84TK.App, "ok", lambda ui: True), \
                mock.patch.object(A84QC, "cmd_chip8", game):
            self.assertEqual(real(sh, ["-m", "-l"]), 0)
        self.assertEqual(played, [["-m", "/usr/share/chip8/worm"], ["-m", "/usr/share/chip8/ball"]])
        self.assertEqual([x[:2] for x in seen], [(["ball", "worm"], i) for i in (0, 1, 0)])
        self.assertIn("ball", seen[2][2])

    def test_the_list(self):
        self.assertIn("pacman -S bricks", run(self.sh, self.t, "chip8"))
        self.sh.vfs.write("/usr/share/chip8/b", "1200")
        self.sh.vfs.write("/usr/share/chip8/a", "1200")
        self.assertEqual(run(self.sh, self.t, "chip8"), "a\nb\n")
        self.assertIn("only in the native build", run(self.sh, self.t, "chip8 a"))


if __name__ == "__main__":
    unittest.main()
