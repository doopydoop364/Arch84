#!/usr/bin/env python3
"""evoker (A84E1): other programs of EVOKER 2, with a stand-in for time.apps of the flash build."""
import time
import unittest

from test_arch84 import mk, run
from A84FS import StorageError


class Evoker(unittest.TestCase):
    def setUp(self):
        self.ran = []
        self.fail = None

        def apps(i=None):
            if i is None:
                return [("2048", "Slide and merge"), ("CONNECT 4", "Four in a row")]
            self.ran.append(i)
            if self.fail:
                raise self.fail
            return 0
        time.apps = apps
        self.addCleanup(lambda: hasattr(time, "apps") and delattr(time, "apps"))
        self.sh, self.t = mk()

    def r(self, line):
        return run(self.sh, self.t, line)

    def test_list(self):
        out = self.r("evoker")
        self.assertIn("2048            Slide and merge\n", out)
        self.assertEqual(out.split("evoker\n")[-1], self.r("evoker list").split("list\n")[-1])
        self.assertEqual(self.ran, [])

    def test_runs_by_name(self):
        for line, i in (("evoker 2048", 0), ("2048", 0), ("evoker connect 4", 1), ("connect4", 1), ("Connect4", 1)):
            self.ran.clear()
            self.r(line)
            self.assertEqual((self.ran, self.sh.status), ([i], 0), line)

    def test_unknown(self):
        self.assertIn("no such program", self.r("evoker chess"))
        self.assertEqual(self.sh.status, 127)
        self.assertIn("command not found: chess", self.r("chess"))
        self.assertEqual((self.ran, self.sh.status), ([], 127))

    def test_saves_first(self):
        order = []
        self.sh.k.sync = lambda: order.append(len(self.ran))
        self.r("2048")
        self.assertEqual((order, self.ran), ([0], [0]))

    def test_not_started_when_saving_fails(self):
        def sync():
            raise StorageError("No space left on device")
        self.sh.k.sync = sync
        self.assertIn("No space left", self.r("2048"))
        self.assertEqual((self.ran, self.sh.status), ([], 1))

    def test_out_of_memory_runs_once(self):
        self.fail = MemoryError()
        self.assertIn("needs more memory", self.r("2048"))
        self.assertEqual((self.ran, self.sh.status), ([0], 1))

    def test_not_in_a_job(self):
        self.sh.term.job = 1
        self.assertIn("not in the background", self.r("evoker 2048"))
        self.assertEqual(self.ran, [])

    def test_a_command_or_function_goes_first(self):
        self.r("2048() { echo mine; }")
        self.assertIn("mine", self.r("2048"))
        self.assertEqual(self.ran, [])

    def test_without_this_module(self):
        import A84CD
        mods = A84CD.MODS
        self.addCleanup(setattr, A84CD, "MODS", mods)
        A84CD.MODS = mods.replace("E1 evoker \n", "")
        self.assertIn("command not found", self.r("2048"))
        self.assertEqual(self.ran, [])

    def test_without_evoker_2(self):
        time.apps = lambda: None
        self.assertIn("needs EVOKER 2", self.r("evoker"))
        self.assertIn("command not found", self.r("2048"))
        del time.apps
        self.assertIn("needs EVOKER 2", self.r("evoker 2048"))


if __name__ == "__main__":
    unittest.main()
