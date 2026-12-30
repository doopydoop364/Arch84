"""2nd + ON: from then on the calculator answers every question for a key with CLEAR (for who only looks: CLEAR and nothing by turns), and
ti_system.power() is true. Arch84 must save and end by itself. The C side (arch84_gfx.c, raw_key) was tried in the emulator.
Run: python3 test_power_off.py"""
import unittest

from A84KN import Kernel
from A84LE import LineEditor
from A84MS import MemStorage
from A84SH import Shell
from A84UI import TiTerm


class Calculator:
    def __init__(self, keys=()):
        self.keys, self.n = list(keys), 0

    def disp_at(self, row, text, align):
        pass

    def disp_clr(self):
        pass

    def power(self):
        return self.n > 0

    def get_key(self, wait):
        if self.keys:
            return self.keys.pop(0)
        self.n += 1
        assert self.n < 500, "it does not end"
        return 45 if wait or self.n % 2 else 0


class PowerOff(unittest.TestCase):
    def test_the_prompt_saves_and_ends(self):
        store = MemStorage()
        ti = Calculator()
        sh = Shell(Kernel(store), TiTerm(ti))
        sh.execute("echo kept > f")
        while sh.running:
            sh.execute(sh.term.readline("$ ", sh.new_editor()))
        self.assertFalse(sh.vfs.dirty)
        self.assertEqual(Kernel(store).vfs.read("/home/evo/f"), "kept\n")

    def test_an_editor_keeps_its_text(self):
        store = MemStorage()
        sh = Shell(Kernel(store), TiTerm(Calculator([82, 0, 92, 0])))
        sh.execute("edit f")
        self.assertEqual(sh.vfs.read("/home/evo/f"), "41\n")
        sh.execute("echo old > g")
        sh.term = TiTerm(Calculator([92, 0]))
        sh.execute("edit g")
        self.assertEqual((sh.vfs.read("/home/evo/g"), sh.vfs.read("/home/evo/g.save")), ("old\n", "1old\n"))

    def test_what_was_typed_is_not_run(self):
        ti = Calculator([82])
        self.assertEqual(TiTerm(ti).readline("$ ", LineEditor([], None)), "poweroff")

    def test_questions_are_given_up(self):
        sh = Shell(Kernel(MemStorage()), TiTerm(Calculator()))
        self.assertIsNone(sh.ask("Sure? "))

    def test_a_running_loop_is_stopped(self):
        self.assertTrue(TiTerm(Calculator()).cancelled())

    def test_clear_itself_only_empties_the_line(self):
        class Plain(Calculator):
            power = None
        ti = Plain([82, 0, 45, 0, 83, 0, 105, 0])
        ti.power = lambda: False
        self.assertEqual(TiTerm(ti).readline("$ ", LineEditor([], None)), "5")


if __name__ == "__main__":
    unittest.main()
