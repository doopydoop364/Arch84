# The loader (native/mploader/clean.h): when does it offer to clean the Archive? Compiled for the PC, on an Archive made here
import ctypes
import os
import shutil
import struct
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
SIZE = 0x4000


@unittest.skipUnless(CC, "needs a C compiler")
class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        src, so = os.path.join(cls.dir.name, "t.c"), os.path.join(cls.dir.name, "t.so")
        with open(os.path.join(HERE, "native/mploader/clean.h")) as f:
            head = f.read().replace("#define AR_U32(a) (*(volatile u32 *)(a))", "#define AR_U32(a) at(a)").replace("((u32 (*)(void))0x103BB1u)", "room")
        with open(src, "w") as f:
            f.write("typedef unsigned int u32;\nunsigned char mem[%d]; u32 space, level, cable;\nstatic u32 room(void) { return space; }\n"
                    "static u32 at(u32 a) { switch (a) { case 0x20014898: return 0x10000; case 0x200136E0: return sizeof mem; case 0x380000: return 0x96F3B83D;"
                    " case 0x380014: return 0x107; case 0x380018: return 0x1145;"
                    " case 0x20013600: return 0xABCD00 | level; case 0x20014858: return 0xFE | cable; } return *(u32 *)(mem + a - 0x10000); }\n" % SIZE + head
                    + "int full(void) { return ar_full(); }\nint power(int l, int c) { level = l; cable = c; return ar_power(); }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-w", "-o", so, src], check=True)
        cls.c = ctypes.CDLL(so)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def ask(self, records, left=2000000):
        m = bytearray(b"\xff" * SIZE)
        p = SIZE - 44
        for live, data in records:                      # as the OS has them: the header, below it the contents
            n = len(data) + 8
            m[p:p + 28] = struct.pack("<IIIIIII", 0x23455432, 0xFF if live else 0, 0, 0x11, n, 0, 0)
            at = p - (n + 3 & ~3)
            m[at:at + n] = bytes(8) + data
            p -= n + 47 & ~3
        ctypes.memmove(ctypes.addressof((ctypes.c_char * SIZE).in_dll(self.c, "mem")), bytes(m), SIZE)
        ctypes.c_uint.in_dll(self.c, "space").value = left
        return self.c.full()

    def test_readable_copies_of_encrypted_files(self):
        clear, hidden, pack = b"A8\0\1" + bytes(33), b"A9\0\1" + bytes(33), b"APK1" + bytes(500)
        self.assertEqual(self.ask([(1, pack), (0, clear), (1, clear)]), 0)                  # never encrypted
        self.assertEqual(self.ask([(1, pack), (0, clear), (1, hidden), (1, clear)]), 2)
        self.assertEqual(self.ask([(1, pack), (1, clear), (0, hidden), (1, hidden)]), 0)    # after the cleaning. (A84 and A84K are clear)
        self.assertEqual(self.ask([(0, clear), (0, hidden), (1, clear)]), 0)                # decrypted again
        self.assertEqual(self.ask([(0, b"x"), (1, b""), (0, clear), (1, hidden)]), 2)       # other programs, tiny ones too

    def test_only_with_enough_in_the_battery_by_itself(self):
        self.assertEqual([self.c.power(i, 0) for i in range(8)], [1, 1, 1, 0, 0, 0, 0, 0])
        self.assertEqual([self.c.power(i, 1) for i in range(8)], [1, 1, 1, 1, 1, 0, 0, 0])

    def test_little_is_left(self):
        self.assertEqual(self.ask([(0, b"APK1" + bytes(9000)), (1, b"A8")], 10000), 1)
        self.assertEqual(self.ask([(0, b"APK1" + bytes(500)), (1, b"A8")], 10000), 0)       # not worth it


if __name__ == "__main__":
    unittest.main()
