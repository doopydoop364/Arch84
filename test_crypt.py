# The encryption of the stored lists (native/mpflash/port/arch84_crypt.c), compiled for the PC and compared with published examples
import ctypes
import hashlib
import hmac
import os
import shutil
import subprocess
import tempfile
import unittest

PORT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", "mpflash", "port")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")


@unittest.skipUnless(CC, "needs a C compiler")
class CryptTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so = os.path.join(cls.dir.name, "crypt.so")
        stub = os.path.join(cls.dir.name, "stub.c")
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nint (*cb)(const void *, uint32_t, uint8_t *);\n"
                    "int arch84_sha(const void *p, uint32_t n, uint8_t *to) { return cb(p, n, to); }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-Wall", "-Werror", "-I", PORT, "-o", so, stub, os.path.join(PORT, "arch84_crypt.c")], check=True)
        cls.c = ctypes.CDLL(so)
        cls.works = True

        def sha(p, n, to):
            ctypes.memmove(to, hashlib.sha256(ctypes.string_at(p, n)).digest(), 32)
            return int(cls.works)
        kind = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)
        cls.cb = kind(sha)
        ctypes.c_void_p.in_dll(cls.c, "cb").value = ctypes.cast(cls.cb, ctypes.c_void_p).value

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def seal(self, name, clear, data):
        b = ctypes.create_string_buffer(clear + data + bytes(16), len(clear) + len(data) + 16)
        self.assertEqual(self.c.arch84_seal(name, len(name), b, len(clear), len(data)), 1)
        return b.raw

    def open(self, name, b, clear):
        n = len(b) - clear - 16
        out = ctypes.create_string_buffer(b"\xee" * n, n)
        return out.raw if self.c.arch84_open(name, len(name), b, clear, n, out) else (None, out.raw)

    def test_chacha20_as_in_rfc_8439(self):
        text = (b"Ladies and Gentlemen of the class of '99: If I could offer you only one tip for the future, sunscreen would be it.")
        b = ctypes.create_string_buffer(text, len(text))
        self.c.arch84_chacha(b, len(text), bytes(range(32)), bytes.fromhex("000000000000004a00000000"), 1)
        self.assertEqual(b.raw.hex(), "6e2e359a2568f98041ba0728dd0d6981e97e7aec1d4360c20a27afccfd9fae0bf91b65c5524733ab8f593dabcd62b3571639d624e65152ab8f530c359f0861d8"
                         "07ca0dbf500d6a6156a38e088a22b65e52bc514d16ccf806818ce91ab77937365af90bbf74a35be6b40b8eedf2785e42874d")

    def test_sha1_as_python_has_it(self):
        out = ctypes.create_string_buffer(20)
        for n in list(range(0, 130)) + [1000, 4096, 70001]:
            p = os.urandom(n)
            self.c.arch84_sha1(p, n, out)
            self.assertEqual(out.raw, hashlib.sha1(p).digest(), n)

    def test_hmac_as_python_has_it(self):
        out = ctypes.create_string_buffer(32)
        for n, m in ((0, 0), (13, 0), (16, 500), (44, 500)):
            k, p, q = os.urandom(32), os.urandom(n), os.urandom(m)
            self.assertEqual(self.c.arch84_hmac(k, p, n, q, m, out), 1)
            self.assertEqual(out.raw, hmac.new(k, p + q, "sha256").digest())
        self.assertEqual(self.c.arch84_hmac(k, p, 45, q, 500, out), 0)

    def test_only_what_was_stored_opens(self):
        self.assertEqual(self.c.arch84_key(b"k" * 32), 1)
        for n in (5, 60, 64, 65, 500):
            clear, data = b"A9\x07\x01" + os.urandom(12), os.urandom(n)
            b = self.seal(b"S0001", clear, data)
            self.assertEqual(b[:16], clear)
            self.assertNotIn(data, b)
            self.assertEqual(self.open(b"S0001", b, 16), data)
            self.assertEqual(self.open(b"S0002", b, 16), (None, b"\xee" * n))
            for i in (0, 2, 3, 4, 15, 16, 15 + n, 16 + n, 31 + n):
                bad = bytearray(b)
                bad[i] ^= 1
                self.assertEqual(self.open(b"S0001", bytes(bad), 16), (None, b"\xee" * n), i)
        self.c.arch84_key(b"K" * 32)
        self.assertEqual(self.open(b"S0001", b, 16)[0], None)

    def test_without_the_hash_there_is_no_key(self):
        type(self).works = False
        try:
            self.assertEqual(self.c.arch84_key(b"k" * 32), 0)
            self.assertEqual(self.c.arch84_seal(b"S", 1, ctypes.create_string_buffer(64), 16, 5), 0)
        finally:
            type(self).works = True


if __name__ == "__main__":
    unittest.main()
