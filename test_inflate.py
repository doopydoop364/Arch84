"""ti_system.inflate (native/mpflash/port/arch84_inflate.c), compiled for the PC and compared with Python's zlib."""
import ctypes
import os
import random
import shutil
import subprocess
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")


@unittest.skipUnless(CC, "needs a C compiler")
class InflateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so = os.path.join(cls.dir.name, "x.so")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-o", so, os.path.join(HERE, "native/mpflash/port/arch84_inflate.c")], check=True)
        cls.c = ctypes.CDLL(so)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def un(self, data, at, size):
        a = ctypes.c_uint32(at)
        out = ctypes.create_string_buffer(size + 16)
        ok = self.c.arch84_inflate(data, len(data), ctypes.byref(a), out, size)
        self.assertEqual(out.raw[size:], bytes(16))         # (nothing behind the end)
        return (out.raw[:size], a.value) if ok else None

    def test_as_zlib(self):
        rnd = random.Random(1)
        with open(__file__, "rb") as f:
            me = f.read()
        texts = [b"", b"a", b"a" * 5000, me, bytes(range(256)) * 9, rnd.randbytes(70000), b"".join(rnd.choice((b"ab", b"xyz ", b"\n")) for _ in range(9000)), me * 12]
        for t in texts:
            for level in (0, 1, 6, 9):
                for how in (zlib.Z_DEFAULT_STRATEGY, zlib.Z_FIXED, zlib.Z_HUFFMAN_ONLY, zlib.Z_RLE):
                    z = zlib.compressobj(level, strategy=how)
                    z = z.compress(t) + z.flush()
                    self.assertEqual(self.un(b"123" + z + b"next", 3, len(t)), (t, 3 + len(z)), (len(t), level, how))

    def test_wrong_ones(self):
        rnd = random.Random(2)
        t = b"some text, some more text and some " * 20
        z = zlib.compress(t)
        self.assertIsNone(self.un(z, 0, len(t) - 1))
        self.assertIsNone(self.un(z, 0, len(t) + 1))
        for n in range(len(z)):
            self.assertIsNone(self.un(z[:n], 0, len(t)), n)
        for _ in range(4000):
            b = bytearray(z)
            for _ in range(rnd.randrange(1, 4)):
                b[rnd.randrange(len(b))] = rnd.randrange(256)
            got = self.un(bytes(b), 0, len(t))
            if got is not None:
                self.assertEqual(got[0], t)


if __name__ == "__main__":
    unittest.main()
