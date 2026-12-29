"""Random numbers: /dev/urandom, pwgen, uuidgen (A84PF.rand; on the calculator they come from the chip, tested by the emulator check).
Run: python3 test_random.py"""
import os
import re
import time
import unittest
from unittest import mock

from test_packages import ours


class Random(unittest.TestCase):
    def setUp(self):
        # Python on a PC has no time.urandom: the flash build has it
        p = mock.patch.object(time, "urandom", os.urandom, create=True)
        p.start()
        self.addCleanup(p.stop)

    def test_device_files(self):
        o, st, err = ours("ls /dev; cat /dev/urandom | wc -m; echo x > /dev/null")
        self.assertEqual((o.split(), err), (["null", "random", "urandom", "512"], ""))
        a, b = ours("cat /dev/urandom")[0], ours("cat /dev/random")[0]
        self.assertNotEqual(a, b)
        self.assertGreater(len(set(a)), 150)

    def test_two_reads_in_one_shell_differ(self):
        self.assertEqual(ours('[ "$(head -c 20 /dev/urandom | md5sum)" = "$(head -c 20 /dev/urandom | md5sum)" ]; echo $?')[0], "1\n")

    def test_uuidgen(self):
        seen = {ours("uuidgen")[0] for i in range(20)}
        self.assertEqual(len(seen), 20)
        for u in seen:
            self.assertRegex(u, r"\A[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}\n\Z")

    def test_pwgen(self):
        p = ours("pwgen 12 40")[0].split("\n")[:-1]
        self.assertEqual((len(set(p)), {len(x) for x in p}), (40, {12}))
        for x in p:
            self.assertTrue(re.search("[a-z]", x) and re.search("[A-Z]", x) and re.search("[0-9]", x) and x.isalnum(), x)
        self.assertRegex(ours("pwgen -0A 20")[0], r"\A[a-z]{20}\n\Z")
        self.assertRegex(ours("pwgen -y 30")[0], r"\A(?=.*[^\w\s])\S{30}\n\Z")
        self.assertRegex(ours("pwgen 1")[0], r"\A\w\n\Z")
        for bad in ("pwgen 0", "pwgen x", "pwgen 8 1 1"):
            self.assertEqual(ours(bad)[:2], ("", 1))

    def test_every_letter_comes_as_often(self):
        # 62 letters from bytes: without the second try the first 8 would come a quarter more often
        t = "".join(ours("pwgen 200 40")[0].split())
        first = sum(t.count(c) for c in "abcdefgh") / len(t)
        self.assertAlmostEqual(first, 8 / 62, delta=0.02)

    def test_without_a_generator(self):
        with mock.patch.object(time, "urandom", lambda n: b""):
            self.assertEqual(ours("ls /dev")[0], "null\n")
            self.assertEqual(ours("cat /dev/urandom")[1], 1)
            del time.urandom
            self.assertEqual(ours("ls /dev")[0], "null\n")
            time.urandom = lambda n: b""
            for c in ("pwgen", "uuidgen"):
                o, st, err = ours(c)
                self.assertEqual((o, st), ("", 1))
                self.assertIn("no random numbers", err)


if __name__ == "__main__":
    unittest.main()
