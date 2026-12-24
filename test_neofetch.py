import unittest
import A84BT

import test_arch84 as T
from A84FS import BLK, CLR, ERR
from A84UI import strip
from A84GX import line_segs, COL


class NeofetchTests(unittest.TestCase):
    def test_strip_removes_colour_markers_and_error_mark(self):
        self.assertEqual(strip(CLR + "bOS " + CLR + "wArch84"), "OS Arch84")
        self.assertEqual(strip(ERR + "oops"), "oops")
        self.assertEqual(strip("plain"), "plain")

    def test_line_segs_colours(self):
        segs = line_segs(CLR + "bOS " + CLR + "wArch84")
        self.assertEqual(segs, [("OS ", "b"), ("Arch84", "w")])
        self.assertEqual(line_segs("x" + CLR + "gy"), [("x", "w"), ("y", "g")])
        self.assertEqual(line_segs(CLR + "?z"), [("z", "w")])       # unknown colour: white
        for _, c in line_segs(CLR + "rA" + CLR + "yB"):
            self.assertIn(c, COL)

    def test_command_prints_the_arch_logo_and_facts_that_fit_the_screen(self):
        sh, t = T.mk()
        out = T.run(sh, t, "neofetch")
        lines = [l for l in out.split("\n") if l != ""]
        text = strip(out)
        self.assertIn("OS Arch84", text)
        self.assertIn("Host TI-84 Evo", text)
        self.assertIn("/_-''    ''-_\\", text)         # the classic Arch base
        self.assertIn("|84|", text)                    # the bite holds the 84
        self.assertLessEqual(len(lines), 8)            # leaves a row for the prompt
        for l in lines:
            self.assertLessEqual(len(strip(l)), 31, l)

    def test_facts_start_in_one_column_after_the_logo(self):
        sh, t = T.mk()
        rows = [strip(l) for l in T.run(sh, t, "neofetch").split("\n") if l != ""]
        for r in rows[:6]:
            self.assertEqual(r[14], " ", r)            # the gap after the 14-wide logo
            self.assertNotEqual(r[15], " ", r)         # the facts all start in column 15

    def test_palette_is_the_terminals_own_colours_as_solid_blocks(self):
        sh, t = T.mk()
        self.assertNotIn(BLK, T.run(sh, t, "neofetch"))        # a terminal without colour: no palette row
        t.palette = "rgbd"                             # a terminal that reports its colours
        out = T.run(sh, t, "neofetch")
        last = out.split("\n")[-2]
        self.assertEqual(last, " " * 15 + CLR + "r" + BLK * 2 + CLR + "g" + BLK * 2
                         + CLR + "b" + BLK * 2 + CLR + "d" + BLK * 2)
        t.palette = "rgybmnwdddd"                      # more colours than fit: the first 7
        last = T.run(sh, t, "neofetch").split("\n")[-2]
        self.assertEqual(last.count(BLK), 14)
        self.assertLessEqual(len(strip(last)), 31)

    def test_the_colour_screen_draws_the_logo(self):
        import A84NF
        from A84GX import GfxTerm
        rects = []
        texts = []

        class Td:
            set_color = staticmethod(lambda *c: None)
            fill_rect = staticmethod(lambda *a: rects.append(a))
            draw_text = staticmethod(lambda *a: texts.append(a))
        sh, t = T.mk()
        t.palette = "r"
        out = T.run(sh, t, "neofetch").split("\n")
        g = GfxTerm(None, Td)
        for i, row in enumerate(out[:7]):
            self.assertEqual(len(A84NF.SOLID[i]), A84NF.W)
            self.assertEqual(strip(row)[:15], " " * 15)          # leaving Arch84 prints the lines as text
            g.draw_row(i * 18, line_segs(row))
        on = {(x + dx, y + dy) for x, y, w, h in rects for dx in range(w) for dy in range(h)}
        self.assertTrue(all(w > 1 for x, y, w, h in rects))        # (the calculator refuses 1)
        self.assertTrue(all(0 <= x < 140 and 0 <= y < 126 for x, y in on))
        self.assertEqual(on, {(139 - x, y) for x, y in on})      # symmetric
        (x, y, s), = [a for a in texts if a[2] == "84"]
        box = {(x + dx, y - 18 + dy) for dx in range(20) for dy in range(11)}
        self.assertFalse(box & on)                               # the 84 stands free ...
        self.assertEqual(x + 10, 70)
        self.assertIn((70, 72), on)                              # ... in the arch
        self.assertNotIn(CLR + "^", T.run(sh, t, "neofetch | cat"))

    def test_real_terminal_palette_is_its_colour_table(self):
        from A84GX import GfxTerm, COL
        t = GfxTerm(None, None)
        self.assertEqual(t.palette, "rgybmnw")
        for c in t.palette:
            self.assertIn(c, COL)

    def test_disk_shows_the_saved_copy(self):
        sh, t = T.mk()
        self.assertIn("Disk unsaved", strip(T.run(sh, t, "neofetch")))
        sh.k.sync()
        out = strip(T.run(sh, t, "neofetch"))
        self.assertRegex(out, r"Disk \d+B 1blk")

    def test_greeting_runs_at_login_and_hushlogin_turns_it_off(self):
        import sys
        from A84CD import COMMANDS
        sh, t = T.mk()
        t.raw = ""
        A84BT.greet(sh)
        self.assertIn("Arch84", strip(t.raw))
        self.assertNotIn("A84NF", sys.modules)
        self.assertNotIn("neofetch", COMMANDS)
        self.assertIn("Arch84", strip(T.run(sh, t, "neofetch")))
        sh2, t2 = T.mk()
        sh2.vfs.write("/home/evo/.hushlogin", "")
        t2.raw = ""
        A84BT.greet(sh2)
        self.assertEqual(t2.raw, "")

    def test_greeting_that_cannot_load_is_silent(self):
        import A84CD
        sh, t = T.mk()
        t.raw = ""
        real = A84CD.load_command
        def boom(name):
            raise MemoryError()
        A84CD.load_command = boom
        try:
            A84BT.greet(sh)
        finally:
            A84CD.load_command = real
        self.assertEqual(t.raw, "")


class StartupMemoryTests(unittest.TestCase):
    def test_startup_files_do_not_drop_what_is_used_next(self):
        # with less than 26 KB free, feed() dropped neofetch and alias, and both loaded a second time (3.8 KB, two programs)
        import sys
        from unittest import mock
        import A84EX
        import test_arch84 as T
        sh, t = T.mk()
        with mock.patch.object(A84EX, "room") as room:
            with mock.patch.dict(sys.modules, {"A84BT": A84BT}):
                sh.feed(["alias a=b"])
            self.assertEqual(room.call_count, 0)
            gone = {k: v for k, v in sys.modules.items() if k != "A84BT"}
            with mock.patch.dict(sys.modules, gone, clear=True):
                sh.feed(["alias a=c"])
            self.assertEqual(room.call_count, 1)        # a script after the start still makes room
        self.assertEqual(sh.k.aliases["a"], "c")


if __name__ == "__main__":
    unittest.main()
