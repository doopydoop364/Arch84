import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import type as T
from A84UI import TiTerm
from A84LE import LineEditor


class FakeTi:
    pass


def typed(text):
    term = TiTerm(FakeTi())
    ed = LineEditor([], None)
    for k in T.plan(text):
        a = term.translate(k)
        if a is not None:
            ed.feed(a)
    return ed.buf


class ScreenTests(unittest.TestCase):
    @staticmethod
    def screen(paper, text, bar=(80, 84, 80)):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (320, 240), paper)
        d = ImageDraw.Draw(im)
        d.rectangle((0, 0, 320, 29), fill=bar)
        for y in range(32, 230, 18):
            d.text((2, y), "some words on a full line of text 1234567890", fill=text)
        return im

    def test_only_arch84_is_typed_into(self):
        from unittest import mock
        arch = self.screen((0, 0, 0), (224, 224, 224))
        others = [self.screen((248, 252, 248), (0, 0, 0)), self.screen((240, 240, 240), (60, 60, 60), (248, 252, 248)),
                  self.screen((0, 0, 0), (224, 224, 224), (248, 252, 248))]
        self.assertTrue(T.is_arch(arch))
        self.assertEqual([T.is_arch(x) for x in others], [False] * 3)
        for im, sent in ((arch, 1), (others[1], 0)):
            with mock.patch.object(T, "shot", lambda p: im.save(p)), mock.patch.object(T, "inject") as inject, mock.patch.object(T.time, "sleep"):
                if sent:
                    T.main(["ls"])
                else:
                    self.assertRaises(SystemExit, T.main, ["ls"])
            self.assertEqual(inject.call_count, sent)


class TypeTests(unittest.TestCase):
    def test_round_trip(self):
        samples = ["ls -l", "echo Hi > a.txt", "true && echo yes", "sed 's/a/b/'",
                   "echo b a b | tr ' ' '\\n' | sort | uniq -c", "A=1; echo $A", "cat \"x y\" ~ _ ^ < = ;",
                   "ABC def GHI", "x", "X", "a1B2", "pacman -Syu", "echo {{ok}"]
        for s in samples:
            want = s.replace("{{", "{")
            self.assertEqual(typed(s), want, s)

    def test_every_printable_ascii(self):
        for c in range(32, 127):
            ch = chr(c)
            if ch in "{":
                continue
            try:
                got = typed(ch)
            except ValueError:
                continue
            self.assertEqual(got, ch, repr(ch))

    def test_scancodes_exist(self):
        for s in ["ls -l", "echo Hi & ok"]:
            for c in T.plan(s):
                self.assertIn(c, T.GK2CSC)


class IdleTests(unittest.TestCase):
    def test_cursor_blink_is_not_a_change_but_new_text_is(self):
        blank = bytes(2000)
        cursor = bytearray(blank)
        for i in range(300):
            cursor[i] = 7
        text = bytes([5]) * 2000
        self.assertFalse(T._changed(blank, bytes(cursor)))
        self.assertTrue(T._changed(blank, text))
        self.assertTrue(T._changed(None, blank))

    def test_wait_idle_returns_when_only_the_cursor_blinks(self):
        frames = [bytes(2000)]
        blink = bytearray(2000)
        for i in range(300):
            blink[i] = 7
        n = [0]
        def fake():
            n[0] += 1
            return bytes(blink) if n[0] % 2 else frames[0]
        real = T.screen_bytes
        T.screen_bytes = fake
        shown = T.cursor_shown
        T.cursor_shown = lambda: True       # never look at a connected calculator
        try:
            self.assertTrue(T.wait_idle(quiet=0.05, timeout=5, poll=0.01))
        finally:
            T.screen_bytes = real
            T.cursor_shown = shown

    def test_a_still_screen_with_a_running_command_is_not_idle(self):
        real, shown = T.screen_bytes, T.cursor_shown
        T.screen_bytes = lambda: bytes(2000)
        T.cursor_shown = lambda: "running"
        try:
            self.assertFalse(T.wait_idle(quiet=0.05, timeout=0.3, poll=0.01))
        finally:
            T.screen_bytes, T.cursor_shown = real, shown

    def test_wait_idle_times_out_while_the_screen_keeps_changing(self):
        n = [0]
        def fake():
            n[0] += 1
            return bytes([n[0] % 200]) * 2000
        real = T.screen_bytes
        T.screen_bytes = fake
        try:
            self.assertFalse(T.wait_idle(quiet=0.05, timeout=0.3, poll=0.01))
        finally:
            T.screen_bytes = real


if __name__ == "__main__":
    unittest.main()
