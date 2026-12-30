"""The Game Boy core (native/gameboy) against its models."""
import os
import shutil
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "native", "gameboy")


class GameBoy(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "no C compiler")
    def test_core(self):
        r = subprocess.run([sys.executable, os.path.join(DIR, "test_gb.py")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
        self.assertEqual((r.returncode, r.stdout.strip().split("\n")[-1]), (0, "PASS"), r.stdout[-2000:])

    def test_demo_is_a_game(self):
        sys.path.insert(0, DIR)
        try:
            import demo
        finally:
            sys.path.remove(DIR)
        b = demo.rom()
        self.assertEqual(len(b), 0x8000)
        self.assertEqual(sum(-x - 1 for x in b[0x134:0x14D]) & 255, b[0x14D])


if __name__ == "__main__":
    unittest.main()
