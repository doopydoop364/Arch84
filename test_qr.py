"""qr (repo/src/qr): read back from the screen by zbarimg if it is there, and compared with codes that it has read."""
import os
import random
import shutil
import subprocess
import tempfile
import types
import unittest
import zlib

from test_packages import install
from test_pipes import mk
from test_timer import Quick

LONG = "Arch84 on a calculator, 0123456789. "
# the text -> size in squares, sum of the picture. Each was read by zbarimg (2026-12-30): new ones only after test_a_reader_reads_them
KNOWN = (
    ('a', 21, 483165958),
    ('https://example.org/a?b=c&d=1', 25, 3944023803),
    ('caf\xe9 \u20ac', 21, 1812878538),
    (LONG * 4, 45, 2847453708),
    (LONG * 7, 57, 603411692),
)


class QrTests(unittest.TestCase):
    def setUp(self):
        self.sh, self.t = mk()
        install(self.sh, "qr")

    def qr(self, text, line=None):
        keys = [32, 45]
        self.s = self.t.td = Quick()
        self.t.ti = types.SimpleNamespace(get_key=lambda w: keys.pop(0))
        self.t.reset = lambda: None
        self.t.text = ""
        self.sh.execute(line or "qr '" + text + "'")
        if not self.s.p:
            return None
        self.assertEqual((self.t.text, keys), ("", []))
        return bytes(0 if self.s.p[x, y] == (0, 0, 0) else 255 for y in range(210) for x in range(320))

    def size(self, pic):
        x = [i % 320 for i in range(len(pic)) if not pic[i]]
        y = [i // 320 for i in range(len(pic)) if not pic[i]]
        w = max(x) + 1 - min(x)
        self.assertEqual(w, max(y) + 1 - min(y))
        top = pic[min(y) * 320 + min(x):]
        p = (top.index(255)) // 7               # the corner's mark is 7 squares wide
        self.assertGreaterEqual(min(min(x), min(y), 320 - max(x) - 1, 210 - max(y) - 1), 4 * p)     # the white around it
        return w // p, p

    def read(self, pic):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "q.pgm"), "wb") as f:
                f.write(b"P5 320 210 255\n" + pic)
            r = subprocess.run(["zbarimg", "--raw", "-q", "-Sdisable", "-Sqrcode.enable", f.name], capture_output=True)
        return r.stdout[:-1].decode()

    @unittest.skipUnless(shutil.which("zbarimg"), "needs zbarimg")
    def test_a_reader_reads_them(self):
        r = random.Random(4)
        texts = ["a", "https://example.org/a?b=c&d=1", "caf\u00e9 \u20ac", LONG * 7 + "0123456789 1234567", "x" * 271, "\u00e9" * 8, "\u00e9" * 135]
        texts += ["".join(r.choice("abcXYZ 0189.:/-+") for i in range(n)).strip() or "a" for n in range(5, 270, 9)]
        sizes = set()
        for t in texts:
            pic = self.qr(t)
            self.assertEqual(self.read(pic), t)
            sizes.add(self.size(pic)[0])
        self.assertEqual(sizes, set(range(21, 58, 4)))

    def test_the_same_as_before(self):
        for t, size, crc in KNOWN:
            pic = self.qr(t)
            self.assertEqual((self.size(pic)[0], zlib.crc32(pic)), (size, crc), t)

    def test_the_smallest_that_fits(self):
        for n, size in ((17, 21), (18, 25), (32, 25), (33, 29), (106, 37), (107, 41), (230, 53), (231, 57), (271, 57)):
            self.assertEqual(self.size(self.qr("q" * n))[0], size, n)

    def test_from_a_pipe(self):
        self.assertEqual(self.qr("", "printf 'one\\ntwo\\n' | qr"), self.qr("one\ntwo"))

    def test_too_long_or_nothing(self):
        self.assertIsNone(self.qr("x" * 272))
        self.assertIn("272 bytes, 271 fit", self.t.text)
        self.assertEqual(self.sh.status, 1)
        self.assertIsNone(self.qr("", "qr"))
        self.assertIn("usage: qr", self.t.text)
        self.assertEqual(self.sh.status, 2)


if __name__ == "__main__":
    unittest.main()
