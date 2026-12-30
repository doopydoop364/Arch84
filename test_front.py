#!/usr/bin/env python3
"""Several prompts and the cards of 2nd + mode (A84E2). time.front, time.cards and time.screen are the flash build's
(native/mpflash/port/arch84_front.c); here they are imitated on top of the threads of test_jobs."""
import sys
import time
import unittest

import A84E2
import A84GX
import A84PJ
from A84CD import BUSY, COMMANDS, JOBS
from A84FS import StorageError
from test_arch84 import mk
from test_jobs import Turns, sleep

UP, DOWN, ENTER, CLEAR, DEL, SECOND, MODE = 25, 34, 105, 45, 23, 21, 22


class Calc:
    """keys, screen and time.* of the calculator: the script is a list of keys, texts and functions"""
    def __init__(self, turns):
        self.t = turns
        self.front_ = 0
        self.from_ = {}
        self.hook = None
        self.open = self.want = self.second = self.off = self.odd = False
        self.script = []
        self.shown = ""
        self.wrong = None       # (the shell would catch it: kept for the end, and everything switches off)

    def front(self, n=None):
        if n is not None:
            n = self.t.now if n < 0 else n
            if n not in self.t.on:
                raise ValueError()
            if n != self.front_:
                self.from_[n] = self.front_
            self.front_ = n
            self.open = self.want = self.second = False
            self.park()
        return self.front_

    def park(self):
        while self.t.now != self.front_ and not self.off:
            if self.front_ not in self.t.on:
                self.front_ = self.from_.get(self.front_, 0)        # (that one has ended)
                self.open = False
                continue
            self.t.turn()

    def turn(self):
        if self.want and not self.open and self.t.now == self.front_:
            self.want, self.open = False, True
            try:
                self.hook()
            finally:
                self.open = False
            return 32

    def screen(self, pic=None):
        if pic is None:
            return self.shown
        self.shown = pic

    # ti_system
    def get_key(self, wait):
        if not wait:
            self.odd = not self.odd
            return CLEAR if self.off and self.odd else 0
        while True:
            self.park()
            if self.turn():
                return 32
            if self.off:
                return CLEAR
            if not self.script:
                self.wrong = AssertionError("no more keys, the screen shows: " + self.shown)
                self.off = True
                continue
            k = self.script.pop(0)
            if callable(k):
                try:
                    k()
                except Exception as e:
                    self.wrong = e
                    self.off = True
                continue
            if self.open or self.t.now != self.front_:
                return k
            if k == MODE and self.second:
                self.second, self.want = False, True
                continue
            self.second = k == SECOND and not self.second
            return k

    def power(self, *a):
        return self.off

    def disp_clr(self):
        pass

    # ti_draw
    def set_color(self, *a):
        pass

    def fill_rect(self, x, y, w, h):
        if h == 240:
            self.shown = ""

    def draw_text(self, x, y, s):
        self.shown += s + "\n"


def typed(s):
    from A84UI import ACT, NORM, ALPHA, SEC
    out = []
    for c in s:
        if c == "\n":
            out.append(ENTER)
        elif c in NORM.values():
            out.append([k for k in NORM if NORM[k] == c][0])
        elif c in SEC.values():
            out += [SECOND, [k for k in SEC if SEC[k] == c][0]]
        else:
            out += [31, [k for k in ALPHA if ALPHA[k] == c][0]]
    return out


CARDS = [SECOND, MODE]


class Front(unittest.TestCase):
    def setUp(self):
        self.turns = Turns()
        self.c = Calc(self.turns)
        time.job, time.sleep = self.turns.job, self.turns.sleep
        time.front, time.screen = self.c.front, self.c.screen
        time.cards = lambda f: setattr(self.c, "hook", f)
        self.sh, t = mk()
        self.sh.term = A84GX.GfxTerm(self.c, self.c)
        A84E2.LAST[0] = 0

    def tearDown(self):
        BUSY.clear()
        A84PJ.stop(JOBS)
        JOBS.clear()
        A84PJ.live()
        A84E2.OPEN.clear()
        for n in ("job", "front", "screen", "cards"):
            delattr(time, n)
        time.sleep = sleep

    def go(self, *script):
        for x in script:
            self.c.script += typed(x) if isinstance(x, str) else [x] if callable(x) else x
        self.sh.run()
        if self.c.wrong:
            raise self.c.wrong

    def lines(self, i):
        return "\n".join(A84E2.OPEN[i].term.lines)

    def see(self, what, there=True):
        def look():
            (self.assertIn if there else self.assertNotIn)(what, self.c.shown)
        return look

    def read(self, f):
        return self.sh.vfs.read(f)

    def test_two_prompts_have_their_own_folder_and_variables(self):
        self.go("a=1\n", "cd /etc\n", CARDS, [ENTER],
                "echo x$a > /tmp/a\n", "pwd > /tmp/b\n", "a=2\n", CARDS, self.see("Prompt 2  *"), self.see("at the prompt, /etc"), [ENTER],
                "echo $a > /tmp/c\n", "pwd > /tmp/d\n", CARDS, [ENTER], "echo $a > /tmp/e\n", "exit\n", "exit\n")
        self.assertEqual([self.read("/tmp/" + f) for f in "abcde"], ["x\n", "/home/evo\n", "1\n", "/etc\n", "2\n"])
        self.assertFalse(self.sh.running)

    def test_a_program_stays_where_it_is(self):
        self.go("seq 50 | less\n", [DOWN, DOWN], CARDS, self.see("seq 50"), [ENTER], "echo hi > /tmp/a\n", "exit\n",
                self.see("3\n"), [DOWN], [CLEAR], "echo $? > /tmp/b\n", "exit\n")
        self.assertEqual((self.read("/tmp/a"), self.read("/tmp/b")), ("hi\n", "0\n"))

    def test_the_screen_comes_back(self):
        shown = []
        self.go("echo one\n", lambda: shown.append(self.c.shown), CARDS, self.see("New prompt"), [CLEAR],
                lambda: shown.append((self.c.shown, self.sh.term.prev[-1])), "exit\n")
        self.assertIn(shown[0], shown[1][0])
        self.assertEqual(shown[1][1], A84GX.mode_segs("", False))

    def test_trouble_with_the_cards_does_not_end_the_program(self):
        def broken(*a):
            raise MemoryError()

        def runs():
            self.assertEqual(self.sh.line, "seq 50 | less")

        def no_memory():
            time.screen = broken

        def not_installed():
            time.screen = self.c.screen
            self.sh.helper = lambda name: broken() if name != "A84E2" else __import__("A84E2_is_not_here")
        self.go("seq 50 | less\n", no_memory, CARDS, [DOWN], runs, not_installed, CARDS, [DOWN], runs,
                lambda: delattr(self.sh, "helper"), [CLEAR], "echo $? > a\n", CARDS, self.see("New prompt"), [CLEAR], "exit\n")
        self.assertEqual(self.read("/home/evo/a"), "0\n")

    def test_second_twice_is_no_second(self):
        self.go([SECOND, SECOND, MODE], self.see("New prompt", False), [CLEAR], "exit\n")

    def test_exit_waits_for_the_others(self):
        self.go("openvt\n", "chvt 1\n", "exit\n", lambda: self.assertIn("other prompts are open", "\n".join(self.sh.term.lines)),
                "reboot\n", lambda: self.assertTrue(self.sh.running), "chvt 2\n", "exit\n", "exit\n")
        self.assertFalse(self.sh.running)

    def test_a_shell_of_its_own_may_end(self):
        # the self-test's: other prompts are none of its business
        other = mk()[0]
        self.go("openvt\n", lambda: self.assertTrue(other.shutdown("exit")), "exit\n", "exit\n")

    def test_only_the_first_one_reboots(self):
        self.go("openvt\n", "reboot\n", lambda: self.assertIn("only in the first prompt", self.lines(1)), "exit\n", "exit\n")
        self.assertFalse(self.sh.reboot)

    def test_a_new_prompt_is_the_login_user(self):
        self.go("su\n", "whoami > /tmp/a\n", CARDS, [ENTER], "whoami > /tmp/b\n", "exit\n", "whoami > /tmp/c\n", "exit\n", "exit\n")
        self.assertEqual([self.read("/tmp/" + f) for f in "abc"], ["root\n", "evo\n", "root\n"])

    def test_not_while_something_is_locked(self):
        self.go(lambda: BUSY.append("pacman"), CARDS, [ENTER], self.see("pacman is busy"), [CLEAR], "openvt\n",
                lambda: self.assertIn("pacman is busy", "\n".join(self.sh.term.lines)), BUSY.clear, "exit\n")

    def test_jobs_and_fg_know_what_stands_still(self):
        self.go("seq 50 | less\n", [DOWN, DOWN], CARDS, [ENTER], "jobs > /tmp/a\n", "jobs -r > /tmp/r\n", "bg p1 2> /tmp/b\n", "fg\n",
                self.see("3\n"), [DOWN], [CLEAR], "echo $? > /tmp/c\n", "jobs > /tmp/d\n", "chvt 2\n", "exit\n", "exit\n")
        self.assertEqual([self.read("/tmp/" + f) for f in "arcd"], ["[p1] Stopped  seq 50 | less\n", "", "0\n", ""])
        self.assertIn("only in front", self.read("/tmp/b"))

    def test_fg_takes_the_last_one_or_the_named_one(self):
        self.go("seq 50 | less\n", CARDS, [ENTER], "seq 60 | less\n", CARDS, [DOWN] * 2, self.see("New prompt"), [ENTER], "jobs > /tmp/a\n",
                "fg\n", lambda: self.assertEqual(self.c.front_, 1), [CLEAR], "fg %p1\n", lambda: self.assertEqual(self.c.front_, 0), [CLEAR],
                "chvt 3\n", "exit\n", "chvt 2\n", "exit\n", "exit\n")
        self.assertEqual(self.read("/tmp/a"), "[p2] Stopped  seq 60 | less\n[p1] Stopped  seq 50 | less\n")

    def test_prompts_are_not_jobs(self):
        self.go("openvt\n", "jobs > /tmp/a\n", "wait\n", "fg 2> /tmp/b\n", "exit\n", "exit\n")
        self.assertEqual(self.read("/tmp/a"), "")
        self.assertIn("no such job", self.read("/tmp/b"))

    def test_del_asks_and_ends_one(self):
        self.go("openvt\n", "seq 50 | less\n", "" , CARDS, [DOWN], [UP], [CLEAR], CARDS, [ENTER], CARDS, [DEL], self.see("unsaved too"),
                [DEL], self.see("Prompt 2", False), [CLEAR], "echo ok > /tmp/a\n", "exit\n")
        self.assertEqual(self.read("/tmp/a"), "ok\n")
        self.assertEqual(self.turns.on.keys(), {0})

    def test_power_off_ends_all(self):
        self.go("seq 50 | less\n", CARDS, [ENTER], "echo kept > note\n", lambda: setattr(self.c, "off", True))
        self.assertFalse(self.sh.running)
        self.assertEqual(self.read("/home/evo/note"), "kept\n")
        self.assertFalse(self.sh.vfs.dirty)

    def test_power_off_keeps_the_text_of_an_editor_behind(self):
        self.go("echo old > a\n", "edit a\n", "new ", CARDS, [ENTER], "edit b\n", "text", CARDS, [UP], [ENTER], "pwd > c\n",
                lambda: setattr(self.c, "off", True))
        self.assertFalse(self.sh.running)
        self.assertEqual([self.read("/home/evo/" + f) for f in ("a", "a.save", "b", "c")], ["old\n", "new old\n", "text\n", "/home/evo\n"])
        self.assertFalse(self.sh.vfs.dirty)

    def test_after_how_many_minutes(self):
        import A84BT
        got = []
        self.c.power = lambda *n: got.append(n)
        self.sh.vfs.mkdir("/etc/systemd")
        for text in ("# IdleActionSec=9\n[Login]\nIdleActionSec=10min\n", "IdleActionSec = 7\nIdleActionSec=0\n", "IdleActionSec=soon\n"):
            self.sh.vfs.write("/etc/systemd/logind.conf", text)
            A84BT.idle(self.sh)
        self.assertEqual(got, [(10,), (0,)])
        self.assertIn("IdleActionSec=5min, for example", "\n".join(self.sh.term.lines))

    def test_nobody_there_and_the_files_cannot_be_saved(self):
        # it wanted to switch off by itself (arch84_gfx.c, no_key): then it stays on, and nothing is thrown away
        asked, tried = [], []
        for d in (sys.modules, COMMANDS):       # (to make room it unloads: the next test needs them as they were)
            self.addCleanup(d.update, dict(d))

        def power(*n):
            asked.append(n)
            if n == (-3,):
                self.c.off = False
            return self.c.off

        def sync(*a):
            tried.append(1)
            raise StorageError("Archive full")

        def nobody():
            self.c.power, self.real, self.sh.k.sync = power, self.sh.k.sync, sync
            self.c.off = True

        def back():
            self.assertTrue(self.sh.running)
            self.sh.k.sync = self.real
        self.go("echo kept > note\n", nobody, back, "echo more >> note\n", "exit\n")
        self.assertEqual(len(tried), 1)
        self.assertIn((-3,), asked)
        self.assertEqual(self.read("/home/evo/note"), "kept\nmore\n")

    def test_exit_goes_back_to_the_one_before(self):
        self.go("openvt\n", "openvt\n", "exit\n", lambda: self.assertEqual(self.c.front_, 1), "exit\n", "exit\n")

    def test_all_slots_full(self):
        self.go("openvt\n", "openvt\n", "openvt\n", "openvt\n", "openvt\n", lambda: self.assertIn("too many", self.lines(4)),
                *["exit\n"] * 5)
        self.assertFalse(self.sh.running)

    def test_without_the_flash_build(self):
        for n in ("front", "screen", "cards"):
            delattr(time, n)
        try:
            self.go("openvt\n", lambda: self.assertIn("openvt: not here", "\n".join(self.sh.term.lines)), "exit\n")
        finally:
            time.front = time.screen = time.cards = None


if __name__ == "__main__":
    unittest.main()
