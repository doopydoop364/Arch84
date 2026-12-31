"""Packages with a program of EVOKER (A84EP.py, tools/mkevapp.py): it comes into the Archive, is checked, and goes with its package."""
import os
import sys
import tempfile
import time
import unittest
import zlib
from unittest import mock

from test_arch84 import mk
import A84EP
import A84SF

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import mkevapp

PROGRAM = bytes(range(256)) * 40


class Archive:
    """ti_system.part, as port/arch84_store.c has it"""
    def __init__(self):
        self.files = {}

    def part(self, name, at=None, b=None):
        if b is not None:
            f = self.files[name]
            assert f[at:at + len(b)] == b"\xff" * len(b), "written twice"
            f[at:at + len(b)] = b
        elif at is None:
            return memoryview(bytes(self.files[name])) if name in self.files else None
        elif at == 0:
            self.files.pop(name, None)
        else:
            self.files[name] = bytearray(b"\xff" * at)

    @staticmethod
    def adler(a, b, data):
        s = zlib.adler32(bytes(data), b << 16 | a)
        return s & 65535, s >> 16

    @staticmethod
    def archive_free():
        return 900000


class Programs(unittest.TestCase):
    def setUp(self):
        self.ar = Archive()
        self.said = []
        self.asked = []
        self.sh, self.term = mk()
        self.vfs = self.sh.vfs
        self.vfs.uid = 0
        self.sh.out = self.sh.err = self.said.append
        self.net = PROGRAM
        for m, n, v in ((A84EP, "TI", self.ar), (A84SF, "TI", self.ar), (A84EP, "load", self.load), (time, "apps", lambda *a: [])):
            p = mock.patch.object(m, n, v, create=True)
            p.start()
            self.addCleanup(p.stop)

    def load(self, sh, url, name, n):
        self.asked.append(url)
        for k in range(4096, n, 4096):
            self.ar.part(name, k, self.net[k:min(k + 4096, n)])
        return self.net[:4096]

    def want(self, version="1.0", data=PROGRAM):
        for d in ("/usr", "/usr/lib", "/usr/lib/evoker"):
            if not self.vfs.isdir(d):
                self.vfs.mkdir(d)
        self.vfs.write("/usr/lib/evoker/toy", mkevapp.row("toy-%s.evapp" % version, data))

    def test_it_comes_once_and_goes_with_its_package(self):
        self.want()
        self.assertEqual(A84EP.sync(self.sh), 0, self.said)
        self.assertEqual(bytes(self.ar.files["TOY"]), PROGRAM)
        self.assertTrue(self.asked[0].endswith("/toy-1.0.evapp"), self.asked)
        self.assertEqual(A84EP.sync(self.sh), 0)
        self.assertEqual(len(self.asked), 1)            # (it is there)
        self.vfs.remove("/usr/lib/evoker/toy")
        self.assertEqual(A84EP.sync(self.sh), 0)
        self.assertEqual((self.ar.files, self.vfs.isfile(A84EP.HAVE)), ({}, False))

    def test_a_new_version_takes_its_place(self):
        self.want()
        A84EP.sync(self.sh)
        self.net = PROGRAM[::-1]
        self.want("1.1", self.net)
        self.assertEqual(A84EP.sync(self.sh), 0, self.said)
        self.assertEqual(bytes(self.ar.files["TOY"]), self.net)

    def test_a_changed_program_does_not_stay(self):
        self.want()
        self.net = PROGRAM[:5000] + b"!" + PROGRAM[5001:]
        self.assertEqual(A84EP.sync(self.sh), 1)
        self.assertEqual(self.ar.files, {})
        self.assertIn("not the one that Arch84 signed", self.said[-1])

    def test_without_evoker_2_nothing_is_downloaded(self):
        self.want()
        with mock.patch.object(time, "apps", lambda *a: None):
            self.assertEqual(A84EP.sync(self.sh), 1)
        self.assertEqual((self.asked, self.ar.files), ([], {}))

    def test_what_the_user_sent_stays(self):
        self.ar.files["OTHER"] = bytearray(PROGRAM)
        self.want()
        A84EP.sync(self.sh)
        self.vfs.remove("/usr/lib/evoker/toy")
        A84EP.sync(self.sh)
        self.assertEqual(list(self.ar.files), ["OTHER"])

    def test_each_package_names_the_file_that_lies_beside_it(self):
        here = os.path.dirname(os.path.abspath(__file__))
        n = 0
        for d in sorted(os.listdir(here + "/repo/src")):
            p = here + "/repo/src/%s/root/usr/lib/evoker/%s" % (d, d)
            if os.path.isfile(p):
                n += 1
                with open(p) as f:
                    text = f.read()
                with open(here + "/repo/pkgs/" + text.split()[0], "rb") as f:
                    self.assertEqual(text, mkevapp.row(text.split()[0], f.read()))
        self.assertGreater(n, 0)


if __name__ == "__main__":
    unittest.main()
