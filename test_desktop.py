#!/usr/bin/env python3
"""startx: the launcher, its programs, the console and back."""
import os
import types
import unittest
from unittest import mock

import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "emu"))
from emu import CLEAR, DOWN, ENTER, LEFT, RIGHT, UP, keys_for_text as T
from test_editor import shell
from test_packages import SRC, install


def start(line, *keys, setup=()):
    flat = []
    for k in keys:
        flat += T(k) if isinstance(k, str) else [k]
    sh, term, ti = shell(flat, True)
    install(sh, "files", "calc", "snake", "quest", "notes", "cmatrix")
    td = term.td
    term.texts = texts = []
    real = td.draw_text
    td.draw_text = lambda x, y, s: (texts.append(s), real(x, y, s))
    rect = td.fill_rect

    def fill(x, y, w, h):
        assert w > 1 and h > 1 and x >= 0 and y >= 0 and x + w <= 320 and y < 240, (x, y, w, h)
        rect(x, y, w, h)
    td.fill_rect = fill
    ran = sh.ran = []
    execute = sh.execute

    def note(s, *a):
        ran.append(s)
        return execute(s, *a)
    for s in setup:
        sh.execute(s)
    sh.execute = note
    sh._esink = sh.errors = [""]
    try:
        sh.execute(line)
        sh.flush_out()
    finally:
        td.draw_text = real
        td.fill_rect = rect
    return sh, term


class DesktopTests(unittest.TestCase):
    def test_shows_the_installed_programs(self):
        sh, t = start("startx", CLEAR)
        self.assertEqual((sh.status, sh.errors), (0, [""]))
        for n in ("Arch84", "Console", "Calc", "Files", "Matrix", "Notes", "Quest", "Snake", "Todo"):
            self.assertIn(n, t.texts)
        self.assertNotIn("Quit", t.texts)
        sh, t = start("startx", DOWN, DOWN, CLEAR)
        self.assertIn("Quit", t.texts)

    def test_opens_by_arrow_number_and_letter(self):
        for keys in ((RIGHT, RIGHT, LEFT, ENTER), ("2",), ("c", ENTER)):
            sh, t = start("startx", *keys, CLEAR, CLEAR, CLEAR)
            self.assertEqual(sh.ran[1:2], ["calc"], keys)
            self.assertTrue(sh.running)

    def test_says_what_it_is_doing(self):
        # the calculator needs seconds to load a program; and none of it stays on the screen or in the output
        sh, t = start("startx", "2", CLEAR, CLEAR, CLEAR)
        self.assertIn("opening calc ...", t.texts)
        self.assertLess(t.texts.index("opening calc ..."), t.texts.index("back to the desktop ..."))
        self.assertNotIn("...", "".join(t.lines))
        self.assertEqual(sh.errors, [""])

    def test_edges(self):
        for keys in ((LEFT, UP), (DOWN,) * 9, (RIGHT,) * 30, (DOWN, RIGHT, DOWN, UP, UP, UP)):
            sh, t = start("startx", *keys, CLEAR)
            self.assertEqual((sh.status, sh.errors), (0, [""]))

    def test_the_clock_goes_on(self):
        # the first look at the timer says 0 ms: that is not "no timer"
        import A84A2
        real = A84A2.ms_since, A84A2.mono_s
        now = [0]

        def since(t0):
            now[0] += 20
            return now[0] * 1000 - 20000
        A84A2.ms_since, A84A2.mono_s = since, lambda: now[0]
        try:
            sh, term, ti = shell([CLEAR], True)
            sh.vfs.clk = 12 * 3600
            texts = []
            term.td.draw_text = lambda x, y, s: texts.append(s)
            self.assertEqual(A84A2.pick(sh, 0), (None, 0))
        finally:
            A84A2.ms_since, A84A2.mono_s = real
        self.assertIn("12:00", texts)
        self.assertIn("12:01", texts)

    def test_system_shows_facts_and_saves(self):
        import A84A2
        sh, term, ti = shell([CLEAR], True)
        texts = []
        term.td.draw_text = lambda x, y, s: texts.append(s)
        sh.vfs.dirty = False
        self.assertIsNone(A84A2.system(sh))
        for want in ("Memory", "Files", "Apps", "yes, everything"):
            self.assertIn(want, texts)
        for key, cmd in (("s", "sync"), ("r", "reboot")):
            sh, term, ti = shell(T(key), True)
            term.td.draw_text = lambda x, y, s: texts.append(s)
            sh.vfs.dirty = True
            self.assertEqual(A84A2.system(sh), cmd)
        self.assertIn("no: press S", texts)
        for x in texts:
            self.assertLessEqual(len(x), 31)
        self.assertNotIn("Battery", texts)

        level = []
        with mock.patch.object(A84A2, "TI", types.SimpleNamespace(part=1)), mock.patch.dict(sys.modules, ti_system=types.SimpleNamespace(bar=lambda: level[0])):
            for level[:], says in (([3], "about 40%"), ([9], "charging"), ([None], None)):
                sh, term, ti = shell([CLEAR], True)
                texts = []
                term.td.draw_text = lambda x, y, s: texts.append(s)
                A84A2.system(sh)
                self.assertEqual(says in texts, says is not None)

    def test_update_from_system(self):
        # pacman gets the memory after the desktop has gone; then System is back
        import A84A2
        picks = [("system", 1), (None, 1)]
        with mock.patch.object(A84A2, "pick", lambda sh, i: picks.pop(0)):
            sh, t = start("startx", "u")
        self.assertEqual((sh.then, sh.again), ("pacman -Syu; startx -k", "system"))

    def test_much_memory_fits(self):
        import A84A2
        sh, term, ti = shell([], True)
        sh.vfs.dirty = True
        for free, says in ((300 << 10, "* 300K"), (9999 << 10, "* 9999K"), (32000 << 10, "* 31M")):
            texts = []
            with mock.patch.object(A84A2.gc, "mem_free", lambda: free, create=True):
                A84A2.bar(sh, types.SimpleNamespace(set_color=lambda *a: 0, fill_rect=lambda *a: 0, draw_text=lambda x, y, s: texts.append(s)))
            self.assertIn(says, texts)

    def test_algebra_when_it_is_installed(self):
        import A84A2
        import A84SF
        sh = start("echo")[0]
        self.assertNotIn("Algebra", [x[0] for x in A84A2.apps(sh)])
        with mock.patch.object(A84A2, "TI", types.SimpleNamespace(part=1)):
            for there in (True, False):
                with mock.patch.object(A84SF, "there", lambda n: there):
                    names = [x[0] for x in A84A2.apps(sh)]
                self.assertEqual(["Algebra" in names, names[0], names[-3:]], [there, "Console", ["Store", "System", "Quit"]])

    def test_system_is_back_after_saving(self):
        import A84A2
        pages = []
        picks = [("system", 1), (None, 1)]
        with mock.patch.object(A84A2, "pick", lambda sh, i: picks.pop(0)), mock.patch.object(A84A2, "system", lambda sh: pages.append(1) or ("sync" if len(pages) == 1 else None)), mock.patch("time.sleep"):
            sh, t = start("startx")
        self.assertIn("sync", sh.ran)
        self.assertEqual((len(pages), sh.status, sh.errors), (2, 0, [""]))

    def test_a_program_leaves_the_launcher_loaded(self):
        # (loading it again takes ten seconds); in one program with the loop, dropping it takes its names
        import types
        import A84CD
        m = types.ModuleType("both")
        m.pick = m.cmd_startx = 1
        m._once = {"A84ZZ": ("pick",)}
        sys.modules["A84ZZ"] = m
        A84CD.empty("A84ZZ")
        self.assertFalse(hasattr(m, "pick"))
        self.assertTrue(hasattr(m, "cmd_startx"))
        self.assertNotIn("A84ZZ", sys.modules)

    def test_evict_keeps_what_it_cannot_free(self):
        import types
        import A84CD
        m = types.ModuleType("both")
        m._on = 1             # the desktop is running
        old = sys.modules.get("A84A1"), A84CD.COMMANDS.get("python")
        try:
            sys.modules["A84A1"] = m
            A84CD.COMMANDS["python"] = 1
            A84CD.evict()
            self.assertIs(sys.modules.get("A84A1"), m)
            self.assertEqual(A84CD.COMMANDS.get("python"), 1)
            m._on = 0
            A84CD.evict()
            self.assertNotIn("A84A1", sys.modules)
        finally:
            A84CD.COMMANDS.pop("python", None)
            sys.modules.pop("A84A1", None)
            if old[0] is not None:
                sys.modules["A84A1"] = old[0]
            if old[1] is not None:
                A84CD.COMMANDS["python"] = old[1]

    def test_console_and_back(self):
        sh, t = start("startx", ENTER)
        self.assertEqual(sh.desktop, 0)
        self.assertTrue(sh.running)
        t.ti.keys = [CLEAR]
        sh.execute("exit")
        self.assertTrue(sh.running)             # the desktop again, left with CLEAR
        self.assertIsNone(sh.desktop)
        sh.execute("exit")
        self.assertFalse(sh.running)

    def test_quit_ends_arch84(self):
        sh, t = start("startx", DOWN, DOWN, RIGHT, RIGHT, ENTER)
        self.assertEqual(sh.ran[1:2], ["poweroff"])
        self.assertFalse(sh.running)

    def test_a_broken_program_comes_back(self):
        f = "mkdir -p ~/.local/share/applications; printf 'Name=Aaa\\nExec=nosuch\\n' > ~/.local/share/applications/a.desktop"
        g = "printf 'junk\\nIcon=\\n' > ~/.local/share/applications/b.desktop"
        sh, t = start("startx", "a", ENTER, ENTER, CLEAR, setup=[f, g])
        self.assertIn("Aaa", t.texts)
        self.assertIn("command not found: nosuch", sh.errors[0])
        self.assertTrue(sh.running)

    def test_not_in_a_pipe_or_script(self):
        sh, t = start("startx | cat")
        self.assertIn("colour screen", sh.errors[0])

    def test_every_icon_is_well_formed(self):
        import A84A2
        icons = [x.split("|")[2] for x in A84A2.SYSTEM.split("\n")]
        for d, _, fs in os.walk(SRC):
            for f in fs:
                if f.endswith(".desktop"):
                    with open(os.path.join(d, f)) as h:
                        e = dict(ln.rstrip("\n").split("=", 1) for ln in h)
                    self.assertLessEqual(len(e["Name"]), 7)
                    icons.append(e["Icon"])
        self.assertGreater(len(icons), 8)
        for s in icons:
            self.assertEqual(len(s) % 5, 1, s)
            self.assertIn(s[0], A84A2.COL)
            for i in range(1, len(s), 5):
                x, y, w, h = [int(c, 36) for c in s[i + 1:i + 5]]
                self.assertIn(s[i], A84A2.COL)
                self.assertTrue(w > 1 and h > 1 and x + w <= 40 and y + h <= 38, s[i:i + 5])


if __name__ == "__main__":
    unittest.main()
