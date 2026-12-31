#!/usr/bin/env python3
"""SSH's client side (native/netmod/ssh.c, compiled for the PC) with a real sshd. That one is started here, for one connection through a pair of sockets (sshd -i), with
a folder and keys of its own: it never listens, and nobody's ~/.ssh is read."""
import base64
import ctypes
import glob
import hashlib
import os
import pwd
import random
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
NET = os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
SSHD = next((os.path.realpath(p) for p in ("/usr/bin/sshd", "/usr/sbin/sshd") if os.path.exists(p)), None)     # (it wants its whole path)
NONE, HELLO, KEYS, ASKS, OPENS, READY, SIGNS, IN, STARTS, RUNS, DONE, OVER = range(12)
FINE, NOT_SSH, OLD, FORGED, ODD, LONG, LEFT, REFUSED, CHANGED, CANNOT = range(10)
ME = pwd.getpwuid(os.getuid()).pw_name


@unittest.skipUnless(CC, "needs a C compiler")
class Ssh(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so, stub = os.path.join(cls.dir.name, "ssh.so"), os.path.join(cls.dir.name, "stub.c")
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nint (*r)(void *, uint32_t); int link_random(uint8_t *to, uint32_t n) { return r(to, n); }\n"
                    "void wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }\n"
                    "int same(const uint8_t *a, const uint8_t *b, uint32_t n) { uint8_t x = 0; while (n--) x |= *a++ ^ *b++; return !x; }\n"
                    # a message as if it had come over the encrypted connection, in any state: only the server itself could send these
                    '#include "ssh.c"\nvoid as_if(int state, int known, uint32_t room) { S.state = (uint8_t)state; S.known = (uint8_t)known; S.up.on = S.down.on = (uint8_t)known; '
                    "S.window = S.piece = room; S.mine_left = WINDOW; }\n"
                    "void begun(void) { S.talks = 1; }\n"
                    "int inject(const uint8_t *p, uint32_t n) { memcpy(S.in + 5, p, n); message(S.in + 5, n);\n"
                    "  return S.wait <= sizeof S.out && S.at + S.many <= ROOM && S.mine_left <= WINDOW; }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-I", NET, "-o", so, stub, os.path.join(NET, "sha256.c"),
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

    def server(self, *more, key="ed25519", env=None):
        d = os.path.join(self.dir.name, "key-" + key)
        if not os.path.exists(d):
            subprocess.run(["ssh-keygen", "-q", "-t", key, "-N", "", "-C", "", "-f", d], check=True)
        conf = os.path.join(self.dir.name, "conf")
        with open(conf, "w") as f:
            f.write("HostKey %s\nUsePAM no\nPidFile none\nStrictModes no\n" % d + "".join([x + "\n" for x in more]))
        a, b = socket.socketpair()
        self.log = os.path.join(self.dir.name, "log")
        log = open(self.log, "w")
        p = subprocess.Popen([SSHD, "-i", "-e", "-f", conf], env=dict(os.environ, **env or {}), stdin=b, stdout=b, stderr=log)
        b.close()
        log.close()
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

    def signed_in(self, *more, seed=1):
        """-> the server, where our key is known"""
        u = os.path.join(self.dir.name, "user")
        if not os.path.exists(u):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", u], check=True)
        self.begin(seed)
        s, _ = self.server("AuthorizedKeysFile %s.pub" % u, "PasswordAuthentication no", "PermitUserRC no", *more)
        self.until(s, READY)
        with open(u) as f:
            raw = base64.b64decode("".join(f.read().split("\n")[1:-2]))
        with open(u + ".pub") as f:
            pub = base64.b64decode(f.read().split()[1])[-32:]
        i = raw.rindex(b"\0\0\0\x40") + 4
        self.key = raw[i:i + 64]
        self.assertEqual(self.key[32:], pub)
        self.assertEqual(self.c.ssh_key(ME.encode(), self.key), 1)
        self.until(s, IN)
        self.assertEqual(self.how(), (IN, FINE))
        return s

    def run_there(self, s, command, given=b"", tty=0, step=0, slow=0):
        """-> output, errors, the number at the end"""
        self.assertEqual(self.c.ssh_run(command, tty, 10 if tty else 0), 1)
        got, kind, buf, ended = [b"", b""], ctypes.c_int(), ctypes.create_string_buffer(700), False
        rest, self.rest = self.rest, b""
        t = time.time()
        while self.c.ssh_state() not in (DONE, OVER) and time.time() < t + 30:
            n = self.c.ssh_read(buf, slow or 700, ctypes.byref(kind))
            got[kind.value] += buf.raw[:n]
            if given:
                given = given[self.c.ssh_write(given, len(given)):]
            elif not ended:
                ended = bool(self.c.ssh_eof())
            b = self.out()
            if b:
                s.sendall(b)
            if n:
                continue
            if not rest:
                try:
                    s.settimeout(0.02)
                    rest = s.recv(3000)
                except TimeoutError:
                    continue
                self.assertTrue(rest, "the server has gone")
            rest = self.feed(rest, step)
        b = self.out()
        if b:
            s.sendall(b)
        return got[0], got[1], self.c.ssh_exit()

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_a_command(self):
        self.assertEqual(self.run_there(self.signed_in(), b"echo hello; echo oh >&2; exit 7"), (b"hello\n", b"oh\n", 7))
        self.assertEqual(self.how(), (DONE, FINE))
        self.assertEqual(self.run_there(self.signed_in(), b"tr a-z A-Z", b"from here\n", 0, 1), (b"FROM HERE\n", b"", 0))
        self.assertEqual(self.run_there(self.signed_in(), b"exec sh -c 'kill -9 $$'")[2], -1)
        out = self.run_there(self.signed_in(), b"stty size; tty -s && echo yes", b"", 32)[0]
        self.assertEqual(out, b"10 32\r\nyes\r\n")

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_much_both_ways(self):
        # more than the window, slowly read; and sshd changes the keys all the time (each 16 KB)
        n = 120000
        given = random.Random(4).randbytes(n)
        for more, slow in ((), 0), ((), 100), (("RekeyLimit 16K", "LogLevel DEBUG1"), 0):
            out, err, no = self.run_there(self.signed_in(*more), b"cat", given, 0, 0, slow)
            self.assertEqual((len(out), out == given, err, no, self.how()), (n, True, b"", 0, (DONE, FINE)), (more, slow))
        with open(self.log) as f:
            self.assertGreater(f.read().count("SSH2_MSG_NEWKEYS received"), 5)

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_keys_that_are_not_known(self):
        s = self.signed_in()
        good = self.key
        self.begin()
        s, _ = self.server("AuthorizedKeysFile none", "PasswordAuthentication yes")
        self.until(s, READY)
        self.assertEqual(self.c.ssh_ways(), 0)
        self.assertEqual(self.c.ssh_run(b"id", 0, 0), 0)            # (not before somebody has signed in)
        self.c.ssh_key(ME.encode(), good)
        self.assertEqual((self.c.ssh_state(), self.c.ssh_key(ME.encode(), good)), (SIGNS, 0))
        self.until(s, READY)
        self.assertEqual((self.how(), self.c.ssh_ways()), ((READY, FINE), 15))
        self.assertEqual((self.c.ssh_password(b"x" * 65, b""), self.c.ssh_password(b"x", b"y" * 129)), (0, 0))

    @unittest.skipUnless(SSHD and shutil.which("openssl"), "needs sshd and openssl")
    def test_a_password(self):
        # sshd may only read the passwords of the system as root: it gets a list with one that is made up
        h = subprocess.run(["openssl", "passwd", "-6", "blue sky"], capture_output=True, text=True, check=True).stdout.strip()
        c, so = os.path.join(self.dir.name, "pw.c"), os.path.join(self.dir.name, "pw.so")
        with open(c, "w") as f:
            f.write('#include <shadow.h>\nstruct spwd *getspnam(const char *n) { static struct spwd s = {.sp_pwdp = "%s", .sp_lstchg = 20000, .sp_max = -1, .sp_warn = -1, .sp_inact = -1, '
                    '.sp_expire = -1}; s.sp_namp = (char *)n; return &s; }\n' % h)
        subprocess.run([CC, "-shared", "-fPIC", "-o", so, c], check=True)
        s, _ = self.server("PasswordAuthentication yes", "PubkeyAuthentication no", env={"LD_PRELOAD": so})
        self.until(s, READY)
        self.assertEqual(self.c.ssh_password(ME.encode(), b"red sky"), 1)
        self.until(s, READY)
        self.assertEqual((self.how(), self.c.ssh_ways()), ((READY, FINE), 14))
        self.assertEqual(self.c.ssh_password(ME.encode(), b"blue sky"), 1)
        self.until(s, IN)
        self.assertEqual(self.how(), (IN, FINE))
        self.assertEqual(self.run_there(s, b"echo in"), (b"in\n", b"", 0))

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


    def test_a_bad_server(self):
        # after signing in: messages that are nearly right, with lengths that lie
        rnd = random.Random(11)
        words = [b"session", b"exit-status", b"exit-signal", b"pty-req", b"publickey,password", b"", b"x" * 300, b"hostkeys-00@openssh.com"]
        kind, buf, seen = ctypes.c_int(), ctypes.create_string_buffer(5000), set()
        for i in range(20000):
            self.begin(i)
            state = rnd.choice((READY, SIGNS, IN, STARTS, RUNS))
            self.c.as_if(state, 1, rnd.choice((0, 1, 100, 0xFFFFFFFF)))
            for j in range(4):
                m = bytes((rnd.choice((1, 2, 5, 7, 20, 21, 31, 50, 51, 52, 53, 60, 80, 81, 90, 91, 92, 93, 94, 94, 95, 96, 97, 98, 98, 99, 100, 200)),))
                for k in range(rnd.randrange(6)):
                    w = rnd.choice(words)
                    m += rnd.choice((bytes(4), rnd.choice((0, 1, 5, 17, 299, 4000, 0x7FFFFFFF, 0xFFFFFFFB, 0xFFFFFFFF)).to_bytes(4, "big"), len(w).to_bytes(4, "big") + w, rnd.randbytes(3), b"\0", b"\1"))
                self.assertEqual(self.c.inject(m, len(m)), 1, m)
                n = self.c.ssh_read(buf, 5000, ctypes.byref(kind))
                self.assertLessEqual(n, len(m))
                self.c.ssh_write(b"y" * 600, 600)
                self.assertLessEqual(len(self.out()), 1536)
                seen.add(self.c.ssh_state())
                if self.c.ssh_state() in (DONE, OVER):
                    break
        self.assertTrue({IN, READY, RUNS, DONE, OVER} <= seen, seen)

    def test_questions_from_a_bad_server(self):
        b = lambda s: len(s).to_bytes(4, "big") + s
        ask = lambda *q: b"\x3c" + b(b"") * 3 + len(q).to_bytes(4, "big") + b"".join(b(x) + b"\0" for x in q)
        self.c.ssh_question.restype = ctypes.c_char_p
        rnd = random.Random(7)

        def give(m):
            self.begin()
            self.c.as_if(SIGNS, 1, 1000)
            self.c.begun()
            self.assertTrue(self.c.inject(m, len(m)))
            return self.how(), self.c.ssh_question()
        self.assertEqual(give(ask(b"Code: ")), ((READY, FINE), b"Code: "))
        self.assertEqual(give(ask(b"a\nb\x1b[2J" + b"x" * 900)), ((READY, FINE), b"a b [2J" + b"x" * 56))
        self.assertEqual((give(ask()), give(ask(b"a", b"b"))), (((SIGNS, FINE), None),) * 2)       # nothing to ask, or too much
        self.assertEqual((give(ask(*[b"a"] * 9))[0], give(ask(b"abc")[:-1])[0], give(b"\x3c")[0]), ((OVER, ODD),) * 3)
        for i in range(5000):
            m = bytearray(ask(*[rnd.randbytes(rnd.randrange(70)) for i in range(rnd.randrange(3))]))
            for k in range(rnd.randrange(1, 4)):
                m[rnd.randrange(1, len(m))] = rnd.choice((0, 1, 127, 128, 255, rnd.randrange(256)))
            (state, why), q = give(bytes(m[:rnd.randrange(1, len(m) + 1)] if rnd.random() < 0.3 else m))
            self.assertIn(state, (READY, SIGNS, OVER))
            self.assertLess(len(q or b""), 64)


if __name__ == "__main__":
    unittest.main()
