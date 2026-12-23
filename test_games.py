"""The program packages run through Arch84's own `python` on a pretend colour screen."""
import os
import unittest

from test_editor import FakeTD, shell

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo", "src")


class GameTests(unittest.TestCase):
    def play(self, name, polled, waited=(), gfx=True):
        sh, term, ti = shell([], gfx)
        with open(os.path.join(SRC, name, "root/usr/bin", name)) as f:
            sh.vfs.write("/usr/bin/" + name, f.read())
        polled, waited = list(polled), list(waited)
        ti.get_key = lambda w: (waited.pop(0) if w else polled.pop(0) if polled else 0)
        sh._esink = err = [""]
        sh.execute(name + " 9")
        sh.flush_out()
        return sh, term, "".join(err)

    def test_snake_hits_the_wall_then_quits(self):
        sh, term, err = self.play("snake", [0, 25], [26, 105, 45])
        self.assertEqual((sh.status, err), (0, ""))
        self.assertTrue(any("GAME OVER" in t[2] for t in term.td.texts))
        self.assertTrue(any("score" in l and "best" in l for l in term.lines))

    def test_snake_clear_quits_at_once(self):
        sh, term, err = self.play("snake", [], [45])
        self.assertEqual((sh.status, err), (0, ""))

    def test_cmatrix_stops_at_a_key(self):
        sh, term, err = self.play("cmatrix", [0] * 80 + [105])
        self.assertEqual((sh.status, err), (0, ""))
        self.assertGreater(len(term.td.texts), 200)

    def test_without_the_colour_screen_they_say_so(self):
        for name in ("snake", "cmatrix"):
            self.assertEqual(self.play(name, [], gfx=False)[0].status, 1)


if __name__ == "__main__":
    unittest.main()
