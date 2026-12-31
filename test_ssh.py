#!/usr/bin/env python3
"""SSH's client side (native/netmod/ssh.c, compiled for the PC) with a real sshd. That one is started here, for one connection through a pair of sockets (sshd -i), with
a folder and keys of its own: it never listens, and nobody's ~/.ssh is read."""
import base64
import ctypes
import glob
import hashlib
import os
import random
import shutil
import socket
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NET = os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
SSHD = next((os.path.realpath(p) for p in ("/usr/bin/sshd", "/usr/sbin/sshd") if os.path.exists(p)), None)     # (it wants its whole path)
NONE, HELLO, KEYS, ASKS, OPENS, READY, OVER = range(7)
FINE, NOT_SSH, OLD, FORGED, ODD, LONG, LEFT, REFUSED = range(8)


@unittest.skipUnless(CC, "needs a C compiler")
class Ssh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so, stub = os.path.join(cls.dir.name, "ssh.so"), os.path.join(cls.dir.name, "stub.c")
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nint (*r)(void *, uint32_t); int link_random(uint8_t *to, uint32_t n) { return r(to, n); }\n"
                    "void wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }\n"
                    "int same(const uint8_t *a, const uint8_t *b, uint32_t n) { uint8_t x = 0; while (n--) x |= *a++ ^ *b++; return !x; }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-I", NET, "-o", so, stub, os.path.join(NET, "ssh.c"), os.path.join(NET, "sha256.c"),
                        *glob.glob(os.path.join(NET, "monocypher", "*.c"))], check=True)
        cls.c = ctypes.CDLL(so)

        def give(to, n):
            b = cls.rnd.randbytes(n)
            ctypes.memmove(to, b, n)
            return 1
        cls.keep = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)(give)
        ctypes.c_void_p.in_dll(cls.c, "r").value = ctypes.cast(cls.keep, ctypes.c_void_p).value

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        self.begin()

    def begin(self, seed=1):
        type(self).rnd = random.Random(seed)
        self.c.ssh_begin()
        self.rest = b""             # came already, not taken yet

    def out(self):
        p = ctypes.c_void_p()
        n = self.c.ssh_out(ctypes.byref(p))
        b = ctypes.string_at(p, n)
        self.c.ssh_sent(n)
        return b

    def feed(self, b, step=0):
        """-> what was not taken"""
        while b:
            part = b[:step or len(b)]
            n = self.c.ssh_in(part, len(part))
            b = b[n:]
            if n < len(part):
                break
        return b

    def how(self):
        return self.c.ssh_state(), self.c.ssh_why()

    def server(self, *more, key="ed25519"):
        d = os.path.join(self.dir.name, "key-" + key)
        if not os.path.exists(d):
            subprocess.run(["ssh-keygen", "-q", "-t", key, "-N", "", "-C", "", "-f", d], check=True)
        conf = os.path.join(self.dir.name, "conf")
        with open(conf, "w") as f:
            f.write("HostKey %s\nUsePAM no\nPidFile none\nStrictModes no\n" % d + "".join([x + "\n" for x in more]))
        a, b = socket.socketpair()
        p = subprocess.Popen([SSHD, "-i", "-e", "-f", conf], stdin=b, stdout=b, stderr=subprocess.DEVNULL)
        b.close()
        a.settimeout(10)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.addCleanup(a.close)
        return a, d

    def until(self, s, want, step=0, trust=1):
        """talks to the server until the state is `want` or it is over; -> all it said"""
        said, rest, self.rest = b"", self.rest, b""
        while self.c.ssh_state() not in (want, OVER):
            if self.c.ssh_state() == ASKS:
                self.c.ssh_trust(trust)
            b = self.out()
            if b:
                s.sendall(b)
            if not rest:
                rest = s.recv(4096)
                if not rest:
                    break
                said += rest
            rest = self.feed(rest, step)
        self.rest = rest
        return said

    def test_sha256(self):
        class H(ctypes.Structure):
            _fields_ = [("h", ctypes.c_uint32 * 8), ("n", ctypes.c_uint32), ("b", ctypes.c_uint8 * 64)]
        rnd = random.Random(3)
        for n in list(range(130)) + [1000, 5000]:
            b, h, to = rnd.randbytes(n), H(), ctypes.create_string_buffer(32)
            self.c.sha256_begin(ctypes.byref(h))
            at = rnd.randrange(n + 1)
            self.c.sha256_add(ctypes.byref(h), b[:at], at)
            self.c.sha256_add(ctypes.byref(h), b[at:], n - at)
            self.c.sha256_end(ctypes.byref(h), to)
            self.assertEqual(to.raw, hashlib.sha256(b).digest())

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_a_real_server(self):
        # to the point where it answers over the encrypted connection: both keys, both sums and both counters are right. In whole pieces and byte by byte; the
        # secret begins with a zero or a high bit for some of the seeds
        for seed in range(12):
            self.begin(seed)
            s, key = self.server()
            self.until(s, ASKS, seed % 3)
            self.assertEqual(self.how(), (ASKS, FINE))
            to = ctypes.create_string_buffer(32)
            self.c.ssh_print(to)
            shown = subprocess.run(["ssh-keygen", "-l", "-f", key + ".pub"], capture_output=True, text=True, check=True).stdout.split()[1]
            self.assertEqual("SHA256:" + base64.b64encode(to.raw).decode().rstrip("="), shown)
            self.until(s, READY, seed % 3)
            self.assertEqual(self.how(), (READY, FINE))

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_nothing_goes_out_before_the_yes(self):
        s, _ = self.server()
        self.until(s, ASKS)
        self.assertEqual((self.out(), self.feed(b"more")), (b"", b"more"))
        self.c.ssh_trust(0)
        self.assertEqual((self.how(), self.out()), ((OVER, REFUSED), b""))

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_servers_without_ours(self):
        for more, key in (("Ciphers aes256-ctr",), "ed25519"), (("KexAlgorithms ecdh-sha2-nistp256",), "ed25519"), ((), "ecdsa"):
            self.begin()
            s, _ = self.server(*more, key=key)
            self.until(s, READY)
            self.assertEqual(self.how(), (OVER, OLD))

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_every_byte_counts(self):
        # what a real server said, played again (our random numbers are the same ones) with one byte changed: only the padding of messages that are not encrypted may differ
        s, _ = self.server()
        said = self.until(s, READY)
        self.assertEqual(self.how(), (READY, FINE))
        at, free = said.index(b"\n") + 1, set()
        while said[at + 5] != 21:
            n = int.from_bytes(said[at:at + 4], "big")
            free |= set(range(at + 4 + n - said[at + 4], at + 4 + n))
            at += 4 + n
        n = int.from_bytes(said[at:at + 4], "big")
        free |= set(range(at + 4 + n - said[at + 4], at + 4 + n))

        def play(b):
            self.begin()
            for i in range(4):
                self.out()
                b = self.feed(b)
                if self.c.ssh_state() == ASKS:
                    self.c.ssh_trust(1)
            return self.c.ssh_state()
        self.assertEqual(play(said), READY)
        for i in range(len(said)):
            for bit in 1, 128:
                r = play(said[:i] + bytes((said[i] ^ bit,)) + said[i + 1:])
                self.assertEqual(r == READY, i in free, (i, bit))
        for i in range(0, len(said), 7):                # and cut off, or a byte more
            self.assertNotEqual(play(said[:i]), READY)
            self.assertNotEqual(play(said[:i] + b"\0" + said[i:]), READY, i)

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_nothing_slips_in(self):
        # Terrapin: a message before the keys, which nobody has signed, and one of the encrypted ones is missing afterwards
        s, _ = self.server()
        said = self.until(s, READY)
        at = said.index(b"\n") + 1
        ignore = bytes((0, 0, 0, 12, 6, 2, 0, 0, 0, 0)) + bytes(6)
        self.begin()
        self.feed(said[:at] + ignore + said[at:])
        self.assertEqual(self.how(), (OVER, ODD))
        n = 4 + int.from_bytes(said[at:at + 4], "big")
        self.begin()
        self.feed(said[:at + n] + ignore + said[at + n:])
        self.assertEqual(self.how(), (OVER, ODD))

    def test_first_lines(self):
        for b, want in ((b"HTTP/1.1 400 Bad Request\r\n" * 60, NOT_SSH), (b"x" * 300, NOT_SSH), (b"SSH-1.5-old\r\n", NOT_SSH), (b"SSH-\n", NOT_SSH)):
            self.begin()
            self.feed(b)
            self.assertEqual(self.how(), (OVER, want), b[:12])
        self.begin()
        self.feed(b"hello\r\n\r\nSSH-1.99-both\n")
        self.assertEqual(self.how(), (KEYS, FINE))

    def test_rubbish(self):
        rnd = random.Random(9)
        for i in range(3000):
            self.begin(i)
            n = rnd.choice((12, 20, 100, 1000, 4000, 4076, 4077, 70000))
            m = bytes((rnd.choice((4, 5, 200, 255)), rnd.choice((1, 2, 20, 20, 21, 30, 31, 50, 90)))) + (rnd.randbytes(5000) if i & 1 else bytes(16) + b"\0\0\0\1" * 1300)
            self.feed(b"SSH-2.0-x\r\n")
            self.feed((n.to_bytes(4, "big") + m[:n].ljust(min(n, 5000), b"\0")) * 2)
            self.assertIn(self.c.ssh_state(), (KEYS, OVER))


if __name__ == "__main__":
    unittest.main()
