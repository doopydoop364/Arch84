"""Suggestions at the prompt while typing (A84FZ, A84LE): old commands and files, from a few letters."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "emu"))
import A84FZ
import A84SH
from emu import BS, CLEAR, DOWN, ENTER, RIGHT, UP, keys_for_text as T
from test_editor import shell

HISTORY = ["ls", "cd homework", "edit notes.txt", "cat homework/math.txt | grep x", "echo hi", "pacman -S git", "sudo pacman -Syu", "ls -l"]


def keys(*a):
    out = []
    for k in a:
        out += T(k) if isinstance(k, str) else [k]
    return out


class SuggestTests(unittest.TestCase):
    def setUp(self):
        q = mock.patch.object(A84FZ, "WAIT", 0)
        q.start()
        self.addCleanup(q.stop)

    def test_not_while_typing_goes_on(self):
        class Term:
            keys = []

            class ti:
                get_key = staticmethod(lambda w, k=[0, 0, 7]: k.pop(0))
        with mock.patch.object(A84FZ, "WAIT", 5000):
            self.assertFalse(A84FZ.quiet(Term))
        self.assertEqual(Term.keys, [7])

    def prompt(self, *a, setup=(), native=True, env=None):
        # -> what ENTER would run; every picture in self.pages, one after each key and one more when there are suggestions
        sh, t, ti = shell(keys(*a), True)
        for s in setup:
            sh.execute(s)
        sh.k.history[:] = HISTORY
        sh.k.env.update(env or {})
        self.pages = []
        real = t.paint

        def paint(rows):
            self.pages.append("\n".join("".join(x[0] for x in r).rstrip() for r in rows[:-2]).rstrip("\n"))
            return real(rows)
        t.paint = paint
        with mock.patch.object(A84SH, "TI", type("TI", (), {"part": None} if native else {})):
            ed = sh.new_editor()
            return t.readline("$ ", ed)

    def test_an_old_command_by_letters_from_its_middle(self):
        self.assertEqual(self.prompt("math", DOWN, ENTER), "cat homework/math.txt | grep x")
        self.assertIn("$ math\n  cat homework/math.txt | grep", self.pages[-3])
        self.assertIn("\n> cat homework/math.txt | grep", self.pages[-1])

    def test_the_best_first_and_no_more_than_three(self):
        self.prompt("pac", ENTER)
        self.assertEqual(self.pages[-1], "$ pac man -S git\n  sudo pacman -Syu")       # (the first one is in the line, in grey after the cursor)
        self.assertLessEqual(len(self.pages[-1].split("\n")), 4)

    def test_through_the_list_and_back(self):
        self.assertEqual(self.prompt("ho", DOWN, DOWN, DOWN, DOWN, UP, UP, UP, "x", ENTER), "hox")
        self.assertEqual(self.prompt("ho", DOWN, "z", ENTER)[-1], "z")

    def test_what_is_typed_counts(self):
        self.assertEqual(self.prompt("math", ENTER), "math")
        self.assertEqual(self.prompt("m", DOWN, ENTER), "m")
        self.assertEqual(self.prompt("math", CLEAR, "e", ENTER), "e")
        self.assertNotIn("\n", self.pages[-1])
        self.assertEqual(self.prompt("edit", RIGHT, ENTER), "edit notes.txt")

    def test_up_is_still_the_last_command(self):
        self.assertEqual(self.prompt(UP, ENTER), "ls -l")
        self.assertEqual(self.prompt("c", UP, UP, DOWN, ENTER), "cat homework/math.txt | grep x")

    def test_files(self):
        setup = ["mkdir -p school/bio 'a b'; echo x > school/bio/cells.txt; echo x > 'a b/my cell'; echo x > .cell"]
        self.assertEqual(self.prompt("cat cel", DOWN, ENTER, setup=setup), "cat 'a b/my cell'")
        self.assertIn("  cat school/bio/cells.txt", self.pages[-3])
        self.prompt("cat ma", ENTER, setup=["mkdir d; echo x > d/ma.c"])
        self.assertIn("\n  cat d/ma.c\n", self.pages[-1])         # (shorter than the old command)
        self.assertEqual(self.prompt("cat bio", DOWN, ENTER, setup=setup), "cat school/bio/")

    def test_off(self):
        for how in ({"native": False}, {"env": {"SUGGEST": "0"}}):
            self.assertEqual(self.prompt("math", DOWN, ENTER, **how), "math")
            self.assertNotIn("\n", "".join(self.pages))

    def test_too_little_memory(self):
        with mock.patch.object(A84FZ, "look", side_effect=MemoryError):
            self.assertEqual(self.prompt("math", DOWN, ENTER), "math")

    def test_letters_far_apart_are_chance(self):
        self.assertIsNone(A84FZ.fits(["cx"], "cat homework/math.txt | grep x"))
        self.assertEqual(A84FZ.fits(["cel"], "x/my cell")[1], [5, 6, 7])
        self.assertEqual(A84FZ.places("nts", "notes"), [0, 2, 4])


if __name__ == "__main__":
    unittest.main()
