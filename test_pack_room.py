"""How mk_xip.py fills the packs: to the last bytes, since an Arch84 from before 1798629825 cannot update to more than eight."""
import importlib.util
import os
import random
import struct
import sys
import tempfile
import unittest
import zlib
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def tool():
    # (it loads MicroPython's mpy-tool.py, which is not needed here)
    with tempfile.TemporaryDirectory() as d:
        os.mkdir(d + "/tools")
        with open(d + "/tools/mpy-tool.py", "w") as f:
            f.write("class config:\n    pass\n")
        with mock.patch.dict(os.environ, MICROPYTHON=d), mock.patch("sys.path", list(sys.path)):
            os.environ.pop("PACK_LIMIT", None)
            spec = importlib.util.spec_from_file_location("mk_xip_here", HERE + "/native/mpflash/tools/mk_xip.py")
            m = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(m)
    return m


class PackRoomTests(unittest.TestCase):
    def setUp(self):
        self.m = tool()

    def real(self, entries):
        return len(self.m.pack([("#id", struct.pack("<5I", 0, 0, 0, 0, 0))] + entries))

    def test_optional_pack(self):
        blobs = [("CAS84C.mpy", bytes(range(200)) * 7), ("X.mpy", b"abc")]
        b = self.m.optional(0x1234, "C", blobs)
        at = {b[o:o + n].decode(): (d, l) for o, n, d, l in struct.iter_unpack("<4I", b[8:8 + 16 * 3])}
        for name, data in blobs:
            self.assertEqual(b[at[name][0]:][:at[name][1]], data)
        d, l = at["#id"]
        self.assertEqual((d + l, d % 4), (len(b), 0))           # the last, so that the sum is of all before it (port/pack.c, whole())
        self.assertEqual(struct.unpack("<3I", b[d:]), (0x1234, ord("C"), zlib.crc32(b[:d])))

    def test_letters_the_loader_does_not_take(self):
        # M: interpreter, X: header, P to W: packs, Y and Z: packs 9 and 10
        self.assertEqual(set(self.m.OPTIONAL) & set("MXPQRSTUVWYZ"), set())
        with open(HERE + "/native/mpflash/port/pack.c") as f:
            used = f.read().split('#define OPTIONAL   "')[1].split('"')[0]
        self.assertLessEqual(set(used), set(self.m.OPTIONAL))
        with open(HERE + "/native/mpflash/tools/build_flash.sh") as f:
            opt = f.read().split('\nOPT="')[1].split('"')[0]
        self.assertEqual({p.split("=")[0] for p in opt.split(";")}, set(used))

    def test_never_too_large(self):
        r = random.Random(2)
        for n in range(60):
            blobs = [("A84%02d.mpy" % (i % 90), bytes(r.choice((r.randrange(1, 60), r.randrange(1, 9000))))) for i in range(150)]
            packs, room = self.m.spread(bytes(r.randrange(20000, 30000)), blobs)
            self.assertEqual(sorted(len(b) for p in packs for k, b in p if k != "#qs"), sorted(len(b) for k, b in blobs))
            for p in packs:
                self.assertLessEqual(self.real(p), self.m.LIMIT)

    def test_little_is_left_over(self):
        # one pack with 100 modules: what is said to be free is what really is free, but for the 100 bytes kept back
        packs, room = self.m.spread(bytes(20000), [("A84%02d.mpy" % i, bytes(300 + i)) for i in range(100)])
        self.assertEqual(len(packs), 1)
        self.assertLess(self.m.LIMIT - self.real(packs[0]) - room[0], 100)


if __name__ == "__main__":
    unittest.main()
