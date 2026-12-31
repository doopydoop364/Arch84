# The calculator's firewall (native/netmod/wall.c), compiled for the PC, and the same list on the computer's side (tools/a84link.py)
import ctypes
import ipaddress
import os
import random
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import a84link

NET = os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
ME, HOST, FAR, NEAR = (bytes(int(x) for x in a.split(".")) for a in ("10.84.0.2", "10.84.0.1", "1.1.1.1", "192.168.1.10"))
ICMP, TCP, UDP = 1, 6, 17
SYN, ACK, RST = 2, 16, 4


def ip(a, b, proto, body, first=0x45, piece=0, length=None):
    return struct.pack(">BBHHHBBH", first, 0, 20 + len(body) if length is None else length, 7, piece, 64, proto, 0) + a + b + body


def tcp(a, b, port, to, flags=ACK):
    return ip(a, b, TCP, struct.pack(">HHIIBBHHH", port, to, 1, 1, 0x50, flags, 1000, 0, 0))


def udp(a, b, port, to, data=b"hello"):
    return ip(a, b, UDP, struct.pack(">HHHH", port, to, 8 + len(data), 0) + data)


def echo(a, b, kind=8, ident=5):
    return ip(a, b, ICMP, struct.pack(">BBHHH", kind, 0, 0, ident, 1) + b"data")


@unittest.skipUnless(CC, "needs a C compiler")
class WallTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so, stub = (os.path.join(cls.dir.name, n) for n in ("wall.so", "stub.c"))
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nvoid wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-Wall", "-Wextra", "-Werror", "-I", NET, "-o", so, stub, os.path.join(NET, "wall.c")], check=True)
        cls.c = ctypes.CDLL(so)
        cls.c.wall_public.argtypes = [ctypes.c_uint32]

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        self.ms = 2 ** 32 - 5000                # (the clock goes round once in 49 days: it does so in each of these tests)
        self.c.wall_up(ME, HOST)

    def out(self, p):
        return self.c.wall_out(p[:40], len(p), ctypes.c_uint32(self.ms))

    def in_(self, p):
        return self.c.wall_in(p, len(p), ctypes.c_uint32(self.ms))

    def test_addresses(self):
        rnd = random.Random(1)
        edges = [int(n[i]) + d for n in a84link.SHUT for i in (0, -1) for d in (-1, 0, 1)]
        for a in [x % 2 ** 32 for x in edges] + [rnd.randrange(2 ** 32) for i in range(20000)]:
            b, both = ipaddress.IPv4Address(a), a84link.public(a.to_bytes(4, "big"))
            self.assertEqual(self.c.wall_public(a), both, b)
            if both:                            # (Python's own list lets a few through that are closed here, never the other way)
                self.assertTrue(b.is_global, b)
        self.assertTrue(a84link.public(FAR))
        self.assertFalse(a84link.public(FAR, own=(FAR,)))

    def test_the_computer_is_not_another_one(self):
        self.assertEqual([self.c.wall_up(*a) for a in ((ME, HOST), (ME, NEAR), (NEAR, HOST), (HOST, ME))], [1, 0, 0, 0])
        self.c.wall_up(ME, NEAR)
        self.assertEqual((self.out(echo(ME, NEAR)), self.out(tcp(ME, NEAR, 4000, 84, SYN))), (0, 0))

    def test_out(self):
        for p in (tcp(ME, FAR, 4000, 443, SYN), udp(ME, FAR, 4000, 53), echo(ME, FAR), echo(ME, HOST), echo(ME, HOST, 0), udp(ME, HOST, 4000, 53), tcp(ME, HOST, 4000, 84, SYN)):
            self.assertEqual(self.out(p), 1, p)
        for to in (NEAR, bytes((10, 84, 0, 3)), bytes((10, 0, 0, 68)), bytes((100, 100, 1, 1)), bytes((127, 0, 0, 1)), bytes((169, 254, 169, 254)), b"\xff" * 4, bytes(4)):
            for p in (tcp(ME, to, 4000, 80, SYN), udp(ME, to, 4000, 53), echo(ME, to), echo(ME, to, 0)):
                self.assertEqual(self.out(p), 0, p)
        for p in (tcp(ME, HOST, 4000, 22, SYN), udp(ME, HOST, 4000, 5353), tcp(ME, HOST, 4000, 53, SYN),        # not everything of the computer
                  tcp(NEAR, FAR, 4000, 443), udp(HOST, FAR, 4000, 53),                                          # not in the name of others
                  echo(ME, FAR, 0), echo(ME, FAR, 5), ip(ME, FAR, 41, bytes(40)), ip(ME, FAR, 2, bytes(40))):
            self.assertEqual(self.out(p), 0, p)

    def test_in_only_answers(self):
        self.assertEqual((self.in_(tcp(FAR, ME, 443, 4000)), self.in_(udp(FAR, ME, 53, 4001)), self.in_(echo(FAR, ME, 0))), (0, 0, 0))
        self.out(tcp(ME, FAR, 4000, 443, SYN)), self.out(udp(ME, FAR, 4001, 53)), self.out(echo(ME, FAR))
        self.assertEqual((self.in_(tcp(FAR, ME, 443, 4000, SYN | ACK)), self.in_(udp(FAR, ME, 53, 4001)), self.in_(echo(FAR, ME, 0))), (1, 1, 1))
        other = bytes((1, 1, 1, 2))
        for p in (tcp(other, ME, 443, 4000), tcp(FAR, ME, 444, 4000), tcp(FAR, ME, 443, 4001), udp(FAR, ME, 443, 4000), udp(other, ME, 53, 4001),
                  echo(other, ME, 0), echo(FAR, ME, 0, ident=6), tcp(FAR, HOST, 443, 4000), tcp(FAR, ME, 443, 4000, SYN), echo(FAR, ME), ip(FAR, ME, 2, bytes(40))):
            self.assertEqual(self.in_(p), 0, p)
        self.assertEqual((self.in_(echo(HOST, ME)), self.in_(tcp(HOST, ME, 84, 4000)), self.in_(echo(NEAR, ME))), (1, 0, 0))

    def test_what_a_refused_packet_leaves(self):
        self.out(udp(ME, NEAR, 4000, 53))
        self.assertEqual(self.in_(udp(NEAR, ME, 53, 4000)), 0)
        self.in_(udp(FAR, ME, 53, 4000))
        self.assertEqual(self.in_(udp(FAR, ME, 53, 4000)), 0)

    def test_errors_from_the_way(self):
        sent = udp(ME, FAR, 4001, 53)
        router = bytes((5, 5, 5, 5))
        said = lambda p, kind=3, who=router: ip(who, ME, ICMP, bytes((kind, 1, 0, 0, 0, 0, 0, 0)) + p[:28])
        self.assertEqual(self.in_(said(sent)), 0)
        self.out(sent), self.out(echo(ME, FAR))
        self.assertEqual((self.in_(said(sent)), self.in_(said(sent, 11)), self.in_(said(echo(ME, FAR)))), (1, 1, 1))
        for p in (said(sent, 5), said(sent, 12), said(sent, who=NEAR), said(udp(ME, FAR, 4002, 53)), said(udp(FAR, ME, 4001, 53)), said(sent)[:50], said(b"\x46" + sent[1:])):
            self.assertEqual(self.in_(p), 0)

    def test_time_and_room(self):
        self.out(udp(ME, FAR, 4001, 53)), self.out(tcp(ME, FAR, 4000, 443, SYN))
        self.ms += 119000
        self.assertEqual(self.in_(udp(FAR, ME, 53, 4001)), 1)
        self.ms += 2000
        self.assertEqual((self.in_(udp(FAR, ME, 53, 4001)), self.in_(tcp(FAR, ME, 443, 4000))), (0, 1))
        for i in range(15):                     # new ones push out the longest unused, not one that is used
            self.ms += 10
            self.out(tcp(ME, FAR, 4000, 443))
            self.ms += 10
            self.out(udp(ME, FAR, 5000 + i, 53))
        self.assertEqual((self.in_(tcp(FAR, ME, 443, 4000)), self.in_(udp(FAR, ME, 53, 5000)), self.in_(udp(FAR, ME, 53, 5014))), (1, 1, 1))
        self.out(udp(ME, FAR, 6000, 53))
        self.assertEqual((self.in_(tcp(FAR, ME, 443, 4000)), self.in_(udp(FAR, ME, 53, 5000))), (1, 0))

    def test_odd_packets(self):
        self.out(udp(ME, FAR, 4001, 53)), self.out(tcp(ME, FAR, 4000, 443, SYN))
        body = udp(FAR, ME, 53, 4001)[20:]
        good = ip(FAR, ME, UDP, body)
        self.assertEqual((self.in_(good), self.in_(ip(FAR, ME, UDP, body, piece=0x4000))), (1, 1))
        for p in (ip(FAR, ME, UDP, body, first=0x46), ip(FAR, ME, UDP, body, first=0x65), ip(FAR, ME, UDP, body, piece=0x2000), ip(FAR, ME, UDP, body, piece=1),
                  ip(FAR, ME, UDP, body, length=28), good + b"!", tcp(FAR, ME, 443, 4000)[:39]):
            self.assertEqual(self.in_(p), 0, p)
        for i in range(len(good)):
            self.assertEqual(self.in_(good[:i]), 0)
        rnd = random.Random(2)
        passed = 0
        for i in range(30000):
            q = bytearray(rnd.choice((good, tcp(FAR, ME, 443, 4000), echo(HOST, ME))))
            for k in range(rnd.randrange(1, 4)):
                q[rnd.randrange(24)] = rnd.randrange(256)
            if self.in_(bytes(q)):              # what gets through is still from somebody we wrote to, and to us
                passed += 1
                self.assertIn((bytes(q[12:16]), bytes(q[16:20])), ((FAR, ME), (HOST, ME)))
        self.assertGreater(passed, 100)


if __name__ == "__main__":
    unittest.main()
