"""What the login files print is to be seen above the first prompt, and they run as the user."""
import unittest

import A84BT
from test_pipes import mk


class LoginTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        self.t.safe_key = lambda tick=None: False
        self.t.post = lambda text, pending=False: None if pending else self.t.write(text)

    def login(self):
        self.t.text = ""
        A84BT.login(self.sh)
        self.assertEqual("".join(self.sh._out), "")      # (nothing waits for the next command)
        return self.t.text

    def test_the_output_comes_after_the_greeting(self):
        v = self.sh.vfs
        v.write("/etc/profile", "echo one\n")
        v.write("/home/evo/.profile", "echo two\n")
        v.write("/home/evo/.ashrc", "echo three\n")
        out = self.login()
        self.assertTrue(out.endswith("one\ntwo\nthree\n"), out[-200:])
        self.assertLess(out.index("Arch84"), out.index("one\n"))
        self.assertLess(out.index("Reached target Shell"), out.index("Arch84"))

    def test_an_error_is_told(self):
        self.sh.vfs.write("/home/evo/.ashrc", "nosuchcommand\n")
        out = self.login()
        self.assertIn("command not found: nosuchcommand", out)
        self.assertIn("[ WARN ] /home/evo/.ashrc: 1 errors\n", out[out.index("command not found"):])

    def test_they_have_the_rights_of_the_user(self):
        # permissions count from the second user on (A84US)
        self.sh.execute("useradd ann")
        self.sh.vfs.uid = 0                 # as after a start
        self.sh.vfs.write("/home/evo/.profile", "echo x > /etc/x; id -u > /home/evo/me\n")
        self.assertIn("Permission denied", self.login())
        self.assertFalse(self.sh.vfs.isfile("/etc/x"))
        self.assertEqual(self.sh.vfs.read("/home/evo/me"), "1000\n")

    def test_a_bad_folder(self):
        self.sh.cwd = "/gone"
        self.assertIn("bad cwd, using /", self.login())
        self.assertEqual(self.sh.cwd, "/")


if __name__ == "__main__":
    unittest.main()
