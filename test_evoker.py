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

        self.lent = None
        self.large = False

        def apps(i=None, lend=0):
            if lend:
                if self.large:
                    raise MemoryError()
                self.lent = None if i < 0 else i
                return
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

    def test_gets_all_the_memory(self):
        self.fail = MemoryError()
        self.sh.ask = lambda q: ""
        self.r("echo new > note")
        out = self.r("2048")
        self.assertIn("Reached target Reboot", out)
        self.assertEqual((self.ran, self.lent, self.sh.running, self.sh.reboot, self.sh.vfs.dirty), ([0], 0, False, True, False))

    def test_from_a_script_right_after_it(self):
        # the packages doom and gameboy are scripts, and a script must not end Arch84
        self.fail = MemoryError()
        asked = []
        self.sh.ask = lambda q: asked.append(q) or ""
        self.sh.vfs.write("/tmp/game", "#!/bin/sh\nevoker connect 4\necho after\n")
        out = self.r("sh /tmp/game")
        self.assertIn("after", out)
        self.assertNotIn("not allowed", out)
        self.assertEqual((asked, self.lent, self.sh.then, self.sh.running, self.sh.status), ([], None, "evoker connect 4", True, 0))
        self.r(self.sh.then)
        self.assertEqual((len(asked), self.lent, self.sh.reboot), (1, 1, True))

    def test_not_when_the_user_says_no(self):
        self.fail = MemoryError()
        for answer in ("n", None):
            self.sh.ask = lambda q: answer
            self.r("2048")
            self.assertEqual((self.lent, self.sh.running, self.sh.reboot, self.sh.status), (None, True, False, 1))

    def test_not_when_saving_or_other_prompts_forbid_it(self):
        self.fail = MemoryError()
        self.sh.ask = lambda q: "y"
        self.sh.shutdown = lambda kind: False
        self.r("2048")
        self.assertEqual((self.lent, self.sh.running, self.sh.status), (None, True, 1))

    def test_out_of_memory_runs_once(self):
        self.fail = MemoryError()
        self.large = True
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
