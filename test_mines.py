#!/usr/bin/env python3
"""mines (repo/src/mines): played with key presses, by somebody who can see through the field."""
import os
import types
import unittest

from test_packages import install
from test_pipes import mk
from test_plot import CLEAR, PLUS, Screen

ENTER, LEFT, UP, RIGHT, DOWN = 105, 24, 25, 26, 34
SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo/src/mines/root/usr/bin/mines")


def rules():
    # the class Field alone
    with open(SRC) as f:
        s = f.read()
    m = {}
    exec(s[:s.index("class Game")], m)
    return m["Field"]


class Rules(unittest.TestCase):
    def field(self, text):
        f = rules()(len(text[0]), len(text), "".join(text).count("*"))
        f.mine = bytearray(c == "*" for c in "".join(text))
        return f

    def test_an_empty_cell_opens_its_neighbours(self):
        f = self.field(["...*.", "...*.", "...*."])
        self.assertEqual([f.near(i) for i in range(5)], [0, 0, 2, 1, 2])
        self.assertEqual(sorted(f.open(0)), [0, 1, 2, 5, 6, 7, 10, 11, 12])      # up to the numbers, not behind the mines
        self.assertEqual((f.left, f.lost), (3, False))

    def test_flags(self):
        f = self.field(["*..", "...", "..*"])
        f.flag(0)
        self.assertEqual(f.open(0), [])                 # a flag protects
        self.assertEqual(f.open(4), [4])
        self.assertEqual(f.open(4), [])                 # a 2 with one flag: nothing
        f.flag(8)
        self.assertEqual(sorted(f.open(4)), [1, 2, 3, 5, 6, 7])
        self.assertEqual((f.left, f.lost, f.flags()), (0, False, 2))
        f.flag(8)
        self.assertEqual(f.flags(), 1)
        f.flag(1)
        self.assertEqual(f.at[1], 1)                    # an open one takes none

    def test_a_wrong_flag_loses(self):
        f = self.field(["*..", "...", "..."])
        f.open(4)
        f.flag(1)
        f.open(4)
        self.assertTrue(f.lost)

    def test_the_first_is_never_a_mine(self):
        F = rules()
        for w, h, n in ((9, 9, 10), (14, 9, 22), (17, 10, 34)):
            for i in (0, w - 1, w * h // 2, w * h - 1):
                f = F(w, h, n)
                self.assertGreater(len(f.open(i)), 3)
                self.assertEqual((sum(f.mine), f.lost), (n, False))


class Played(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "mines")

    def play(self, line, keys):
        # keys: a generator; it sees the running game through the frames of the program
        import sys

        def key(wait):
            self.assertEqual(wait, 1)                   # (never waits by looking again and again: Arch84 may switch off)
            f = sys._getframe(1)
            while f and "g" not in f.f_locals:
                f = f.f_back
            self.game = f.f_locals["g"] if f else None
            return next(it)
        it = keys()
        self.s = self.t.td = Screen()
        self.t.ti = types.SimpleNamespace(get_key=key)
        self.t.reset = lambda: self.s.p.clear()
        self.t.text = ""
        self.sh.execute(line)
        return self.t.text

    def go(self, a, b):
        w = self.game.f.w
        yield from [RIGHT if b % w > a % w else LEFT] * abs(b % w - a % w)
        yield from [DOWN if b > a else UP] * abs(b // w - a // w)

    def win(self):
        f = self.game.f
        i = f.h // 2 * f.w + f.w // 2
        yield ENTER
        for j in range(f.w * f.h):
            if not f.mine[j] and f.at[j] == 0:
                yield from self.go(i, j)
                i = j
                yield ENTER

    def test_won_in_each_size(self):
        for n in "123":
            def keys():
                yield UP                                # (now there is a game to look at)
                yield DOWN
                yield from self.win()
                yield CLEAR
            self.assertEqual(self.play("mines " + n, keys), "")
            self.assertEqual((self.sh.status, self.game.f.left, self.game.f.lost), (0, 0, False))
            self.assertIn("Won: 1 s, the best!", self.s.texts)
        self.assertEqual(self.sh.vfs.read("/home/evo/.mines"), "1 1 1\n")

    def test_lost_and_again(self):
        def keys():
            yield 92                                    # the small one
            yield PLUS                                  # a flag, and away with it
            self.assertEqual(self.game.f.flags(), 1)
            yield ENTER                                 # (does nothing on a flag)
            self.assertIsNone(self.game.f.mine)
            yield PLUS
            yield ENTER
            f = self.game.f
            yield from self.go(f.h // 2 * f.w + f.w // 2, bytes(f.mine).index(1))
            yield ENTER
            self.assertTrue(f.lost)
            yield ENTER
            self.assertIsNot(self.game.f, f)
            yield CLEAR
        self.play("mines", keys)
        self.assertIn("Boom!  ENTER again", self.s.texts)
        self.assertFalse(self.sh.vfs.isfile("/home/evo/.mines"))

    def test_wrong_words(self):
        self.assertIn("usage: mines", self.play("mines 4", lambda: iter(())))
        self.assertEqual(self.sh.status, 2)


if __name__ == "__main__":
    unittest.main()
