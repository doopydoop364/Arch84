#!/usr/bin/env python3
"""TLS 1.3's client side (native/tlsmod/tls.c, compiled for the PC): the example of RFC 8448, a real server (openssl s_server, only on this computer), and one that breaks the rules"""
import contextlib
import ctypes
import glob
import os
import random
import re
import shutil
import socket
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TLS, NET = os.path.join(HERE, "native", "tlsmod"), os.path.join(HERE, "native", "netmod")
CC, SSL = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), shutil.which("openssl")
NONE, HELLO, EXTRAS, CERT, VERIFY, FINISH, OPEN, DONE, OVER = range(9)
FINE, NOT_TLS, OLD, FORGED, ODD, LONG, REFUSED, WANTS, BROKEN = range(9)
RFC = {"x": "8bd4054fb55b9d63fdfbacf9f04b9f0d35e6d63f537563efd46272900f89492d",
       "hs": "1dc826e93606aa6fdc0aadc12f741b01046aa6b99f691ed221a9f0ca043fbeac",
       "h1": "860c06edc07858ee8e78f0e7428c58edd6b43f2ca3e6e95f02ed063cf0e1cad8",
       "c": "b3eddb126e067f35a780b3abf45e2d8f3b1a950738f52e9600746a0e27a55a21",
       "s": "b67b7d690cc16c4e75e54213cb2d37b4e9c912bcded9105d42befd59d391ad38",
       "key": "3fce516009c21727d0f2e4e86ee403bc",
       "iv": "5d313eb2671276ee13000b30",
       "fin": "008d3b66f816ea559f96b537e885c31fc068bf492c652f01f288a1d8cdc19fc8",
       "master": "18df06843d13a08bf2a449844c5f8a478001bc4d4c627984d5a41da8d0402919",
       "h2": "9608102a0f1ccc6db6250b7b7e417b1a000eaada3daae4777a7686c9ff83df13",
       "ap": "9e40646ce79a7f9dc05af8889bce6552875afa0b06df0087f792ebb7c17504a5"}


@unittest.skipUnless(CC, "needs a C compiler")
class Tls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        so, stub = os.path.join(cls.dir.name, "tls.so"), os.path.join(cls.dir.name, "stub.c")
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nint (*r)(void *, uint32_t); int tls_random(uint8_t *to, uint32_t n) { return r(to, n); }\n"
                    "void wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }\n"
                    "int same(const uint8_t *a, const uint8_t *b, uint32_t n) { uint8_t x = 0; while (n--) x |= *a++ ^ *b++; return !x; }\n"
                    # cert.c, pretended: keeps the certificates one after the other, and what was signed
                    "uint8_t certs[20000], text[130], sig[600]; uint32_t sizes[8], many, all, sig_n, how; int trust, good;\n"
                    '#include "tls.c"\n'
                    "void cert_begin(const char *h) { (void)h; many = all = sig_n = 0; }\n"
                    "void cert_next(uint32_t n) { if (many < 8) sizes[many] = n; }\n"
                    "void cert_add(const uint8_t *p, uint32_t n) { if (all + n <= sizeof certs) { memcpy(certs + all, p, n); all += n; } }\n"
                    "void cert_done(void) { many++; }\nint cert_end(void) { return trust; }\n"
                    "int cert_signed(int k, const uint8_t *t, uint32_t n, const uint8_t *s, uint32_t len) { how = (uint32_t)k; memcpy(text, t, n); sig_n = len; memcpy(sig, s, len); return good; }\n"
                    "void rfc(const uint8_t *x, const uint8_t *h1, const uint8_t *h2, uint8_t *to) { memset(&T, 0, sizeof T); T.state = TLS_HELLO; step(x); T.state = TLS_FINISH; memcpy(to, T.secret, 32);\n"
                    '  expand(to + 32, T.secret, "c hs traffic", h1, 32); expand(to + 64, T.secret, "s hs traffic", h1, 32); expand(to + 96, to + 64, "key", NULL, 16); expand(to + 112, to + 64, "iv", NULL, 12);\n'
                    '  expand(to + 124, to + 64, "finished", NULL, 32); step(NULL); memcpy(to + 156, T.secret, 32); expand(to + 188, T.secret, "c ap traffic", h2, 32); }\n'
                    # messages as if they had come over the encrypted connection, in any state
                    "int inject(int state, const uint8_t *p, uint32_t n) { static uint8_t b[RECORD]; memset(&T, 0, sizeof T); sha256_begin(&T.hash); T.state = (uint8_t)state; memcpy(b, p, n);\n"
                    "  uint32_t k = n / 3; if (k) handshake(b, k); if (T.state != TLS_OVER && n > k) handshake(b + k, n - k);\n"
                    "  return T.wait <= sizeof T.out && T.got <= T.len + 4; }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-g", "-Wall", "-Wextra", "-Werror", "-I", TLS, "-o", so, stub, os.path.join(NET, "sha256.c"),
                        *glob.glob(os.path.join(NET, "monocypher", "*.c")), *os.environ.get("TLS_CFLAGS", "").split()], check=True)
        cls.c = ctypes.CDLL(so)

        def give(to, n):
            if cls.rnd is None:
                return 0
            ctypes.memmove(to, cls.rnd.randbytes(n), n)
            return 1
        cls.keep = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)(give)
        ctypes.c_void_p.in_dll(cls.c, "r").value = ctypes.cast(cls.keep, ctypes.c_void_p).value
        if SSL:
            j = lambda n: os.path.join(cls.dir.name, n)
            for name, kind in ("ec", ("ec", "-pkeyopt", "ec_paramgen_curve:P-256")), ("rsa", ("rsa:2048",)):
                subprocess.run([SSL, "req", "-x509", "-newkey", *kind, "-nodes", "-keyout", j(name + ".key"), "-out", j(name + ".pem"), "-subj", "/CN=example.org", "-days", "9"], check=True, capture_output=True)
            with open(j("big"), "wb") as f:
                f.write(random.Random(5).randbytes(700000))

    def setUp(self):
        self.set(0, 1)

    def set(self, trust, good):
        for k, v in ("trust", trust), ("good", good):
            ctypes.c_int.in_dll(self.c, k).value = v

    def begin(self, host=b"example.org", seed=1):
        type(self).rnd = random.Random(seed)
        self.c.tls_begin(host)

    def how(self):
        return self.c.tls_state(), self.c.tls_why()

    def out(self):
        p = ctypes.c_void_p()
        n = self.c.tls_out(ctypes.byref(p))
        b = ctypes.string_at(p, n)
        self.c.tls_sent(n)
        return b

    def read(self):
        b = ctypes.create_string_buffer(3000)
        got = b""
        while True:
            n = self.c.tls_read(b, 3000)
            if not n:
                return got
            got += b.raw[:n]

    @contextlib.contextmanager
    def server(self, *more, name="ec"):
        j = lambda n: os.path.join(self.dir.name, n)
        p = subprocess.Popen([SSL, "s_server", "-accept", "127.0.0.1:0", "-naccept", "1", "-cert", j(name + ".pem"), "-key", j(name + ".key"), *more], cwd=self.dir.name, stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            while True:
                m = re.match(rb"ACCEPT .*:(\d+)", p.stdout.readline())
                if m:
                    break
            s = socket.create_connection(("127.0.0.1", int(m[1])))
            s.setblocking(False)
            self.sock, self.came, self.rest, self.went = s, b"", b"", b""
            yield p
            s.close()
        finally:
            p.kill()
            p.wait()
            p.stdout.close()
            if p.stdin:
                p.stdin.close()

    def carry(self, until, seconds=10):
        """between the C code and the server, in pieces of any size -> what was read"""
        t, got, cut = time.monotonic(), b"", random.Random(3)
        while time.monotonic() - t < seconds:
            b = self.out()
            self.went += b
            while b:
                b = b[self.sock.send(b):]
            try:
                x = self.sock.recv(20000)
                self.came += x
                self.rest += x
                gone = not x
            except BlockingIOError:
                gone = False
                time.sleep(0.001)
            while self.rest:
                k = self.take(cut)
                got += self.read()
                if not k:
                    break
            if until(got) or self.how()[0] == OVER or gone and not self.rest:
                return got
        self.fail("nothing more came: %r" % (self.how(),))

    def take(self, cut):
        n = min(len(self.rest), cut.choice((1, 4, 5, 6, 700, 20000)))
        k = self.c.tls_in(self.rest, n)
        self.rest = self.rest[k:]
        return k

    def test_the_example_of_the_standard(self):
        v = {k: bytes.fromhex(x) for k, x in RFC.items()}
        b = ctypes.create_string_buffer(220)
        self.c.rfc(v["x"], v["h1"], v["h2"], b)
        at = 0
        for k in "hs c s key iv fin master ap".split():
            self.assertEqual(b.raw[at:at + len(v[k])], v[k], k)
            at += len(v[k])

    @unittest.skipUnless(SSL, "needs openssl")
    def test_a_real_server(self):
        for cert, how, check in ("ec", 0x403, ()), ("rsa", 0x804, ("-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:32")):
            with self.server("-tls1_3", name=cert) as p:
                self.begin()
                self.carry(lambda got: self.how()[0] == OPEN)
                self.assertEqual(self.how(), (OPEN, FINE))
                j = lambda n: os.path.join(self.dir.name, n)
                der = subprocess.run([SSL, "x509", "-in", j(cert + ".pem"), "-outform", "DER"], check=True, capture_output=True).stdout
                self.assertEqual(bytes((ctypes.c_char * len(der)).in_dll(self.c, "certs")), der)
                self.assertEqual([ctypes.c_uint32.in_dll(self.c, k).value for k in ("many", "all", "sizes", "how")], [1, len(der), len(der), how])
                with open(j("text"), "wb") as f, open(j("sig"), "wb") as g:
                    f.write((ctypes.c_char * 130).in_dll(self.c, "text"))
                    g.write(bytes((ctypes.c_char * ctypes.c_uint32.in_dll(self.c, "sig_n").value).in_dll(self.c, "sig")))
                with open(j("pub"), "wb") as f:
                    f.write(subprocess.run([SSL, "x509", "-in", j(cert + ".pem"), "-noout", "-pubkey"], check=True, capture_output=True).stdout)
                r = subprocess.run([SSL, "dgst", "-sha256", "-verify", j("pub"), *check, "-signature", j("sig"), j("text")], capture_output=True)
                self.assertIn(b"Verified OK", r.stdout, r.stderr)
                self.assertEqual(self.c.tls_write(b"hello server\n", 13), 13)
                self.carry(lambda got: True)
                while p.stdout.readline() != b"hello server\n":
                    pass
                p.stdin.write(b"hello calculator\n")
                p.stdin.flush()
                self.assertEqual(self.carry(lambda got: got.endswith(b"\n")), b"hello calculator\n")
                for word in b"K\n", b"k\n":                 # new keys, for both and for one side; and what comes with them
                    self.went = b""
                    p.stdin.write(word)
                    p.stdin.flush()
                    time.sleep(0.2)
                    p.stdin.write(b"after it\n")
                    p.stdin.flush()
                    self.assertEqual(self.carry(lambda got: got.endswith(b"\n")), b"after it\n")
                    self.carry(lambda got: True)
                    self.assertEqual(self.went.hex()[:10], "1703030016" if word == b"K\n" else "")       # (our own new keys, only when it asks for them)
                    self.assertEqual(self.c.tls_write(b"and back\n", 9), 9)
                    self.carry(lambda got: True)
                    while p.stdout.readline() != b"and back\n":
                        pass
                self.c.tls_close()
                self.assertEqual(self.c.tls_write(b"x", 1), 0)
                self.carry(lambda got: self.how()[0] == DONE)
                self.assertEqual(self.how(), (DONE, FINE))

    @unittest.skipUnless(SSL, "needs openssl")
    def test_a_long_file(self):
        with self.server("-tls1_3", "-WWW"):
            self.begin()
            self.carry(lambda got: self.how()[0] == OPEN)
            self.c.tls_write(b"GET /big HTTP/1.0\r\n\r\n", 21)
            got = self.carry(lambda got: self.how()[0] == DONE)
            with open(os.path.join(self.dir.name, "big"), "rb") as f:
                self.assertEqual(got.partition(b"\r\n\r\n")[2], f.read())

    @unittest.skipUnless(SSL, "needs openssl")
    def test_servers_that_do_not_fit(self):
        for more, how in ((("-tls1_2",), OLD), (("-tls1_3", "-ciphersuites", "TLS_AES_128_GCM_SHA256"), OLD), (("-tls1_3", "-groups", "P-256"), WANTS), (("-tls1_3", "-Verify", "1"), WANTS)):
            with self.server(*more):
                self.begin()
                self.carry(lambda got: self.how()[0] == OPEN)
                self.assertIn(self.how(), ((OVER, how), (OVER, OLD)) if more[1:2] == ("-groups",) else ((OVER, how),), more)
        with self.server("-tls1_3"):
            self.set(7, 1)
            self.begin()
            self.carry(lambda got: self.how()[0] == OPEN)
            self.assertEqual(self.how(), (OVER, 32 + 7))
        with self.server("-tls1_3"):
            self.set(0, 0)
            self.begin()
            self.carry(lambda got: self.how()[0] == OPEN)
            self.assertEqual(self.how(), (OVER, FORGED))
        self.begin()
        self.c.tls_in(b"HTTP/1.1 400 Bad Request\r\n", 26)
        self.assertEqual(self.how(), (OVER, NOT_TLS))
        for host in b"", b"a" * 254:
            self.begin(host)
            self.assertEqual(self.how(), (OVER, LONG))
        self.begin(b"a" * 253)
        self.assertEqual((self.how(), len(self.out())), ((HELLO, FINE), 5 + 4 + 34 + 33 + 8 + 9 + 253 + 8 + 22 + 7 + 42))
        type(self).rnd = None
        self.c.tls_begin(b"example.org")
        self.assertEqual((self.how(), self.out()), ((OVER, BROKEN), b""))

    @unittest.skipUnless(SSL, "needs openssl")
    def test_one_changed_bit(self):
        # the same conversation again (our random numbers are the same), with something changed on the way: it never gets to where it is trusted
        for cert in "ec", "rsa":
            with self.server("-tls1_3", "-num_tickets", "0", name=cert):
                self.begin(seed=9)
                self.carry(lambda got: self.how()[0] == OPEN)
                came = self.came

            def again(b):
                self.begin(seed=9)
                self.out()
                k = self.c.tls_in(b, len(b))
                self.assertLessEqual(k, len(b))
                return self.how()
            self.assertEqual(again(came), (OPEN, FINE))
            at, plain, sealed = 0, set(), set()                    # the empty record "change" means nothing, and is not protected
            while at < len(came):
                n = 5 + int.from_bytes(came[at + 3:at + 5], "big")
                plain.update((at + 2,) if came[at] == 22 else range(at, at + n) if came[at] == 20 else ())
                sealed.update(range(at + 5, at + n) if came[at] == 23 else ())
                # (nor is the second half of the version)
                at += n
            rnd = random.Random(8)
            for i in [i for i in range(len(came)) if i < 250 or rnd.random() < 0.4]:
                b = bytearray(came)
                b[i] ^= 1 << rnd.randrange(8)
                if i not in plain:
                    self.assertNotEqual(again(bytes(b))[0], OPEN, i)
                if i in sealed:
                    self.assertEqual(self.how(), (OVER, FORGED), i)
            for n in range(0, len(came), 7):
                self.assertNotIn(again(came[:n])[0], (OPEN, DONE))
                self.assertNotEqual(again(came[:n] + came[n + 1:])[0], OPEN if n not in plain else None)

    @unittest.skipUnless(SSL, "needs openssl")
    def test_changed_data(self):
        with self.server("-tls1_3", "-num_tickets", "0") as p:
            self.begin(seed=9)
            self.carry(lambda got: self.how()[0] == OPEN)
            before = self.came
            p.stdin.write(b"pay 10 euros\n")
            p.stdin.flush()
            self.assertEqual(self.carry(lambda got: got.endswith(b"\n")), b"pay 10 euros\n")
            data = self.came[len(before):]

        def again(b):
            self.begin(seed=9)
            self.out()
            while b:
                k = self.c.tls_in(b, len(b))
                if not k:
                    break
                b = b[k:]
            return self.read(), self.how()
        self.assertEqual(again(before + data), (b"pay 10 euros\n", (OPEN, FINE)))
        for i in range(len(data)):
            b = bytearray(data)
            b[i] ^= 1
            got, how = again(before + bytes(b))
            self.assertEqual(got, b"", i)
            self.assertTrue(how[0] == OVER or i in (3, 4) and how == (OPEN, FINE), (i, how))       # (3, 4: its length: it waits for more)
        self.begin(seed=9)                              # the same record twice
        self.out()
        self.c.tls_in(before + data, len(before + data))
        self.assertEqual(self.read(), b"pay 10 euros\n")
        self.c.tls_in(data, len(data))
        self.assertEqual((self.read(), self.how()), (b"", (OVER, FORGED)))

    def test_a_server_that_breaks_the_rules(self):
        rnd = random.Random(6)
        three = lambda b: len(b).to_bytes(3, "big") + b
        kinds = (2, 4, 8, 11, 13, 15, 20, 24, 99)
        ends = set()
        for i in range(30000):
            m = b""
            for k in range(rnd.randrange(1, 4)):
                kind = rnd.choice(kinds)
                body = rnd.randbytes(rnd.choice((0, 1, 2, 4, 32, 36, 90, 300, 1019, 1020, 1021)))
                if kind == 11 and rnd.random() < 0.8:
                    body = b"\0" + three(b"".join(three(rnd.randbytes(rnd.randrange(1, 400))) + b"\0" + bytes((e,)) + rnd.randbytes(e) for e in (rnd.randrange(5) for i in range(rnd.randrange(4)))))
                if kind == 8 and rnd.random() < 0.8:
                    body = len(body).to_bytes(2, "big") + body
                if kind == 15 and rnd.random() < 0.8:
                    body = b"\4\3" + len(body[:500]).to_bytes(2, "big") + body[:500]
                m += bytes((kind,)) + three(body)
            if rnd.random() < 0.5:
                b = bytearray(m)
                for k in range(rnd.randrange(1, 4)):
                    b[rnd.randrange(len(b))] = rnd.choice((0, 1, 2, 3, 4, 127, 128, 255, rnd.randrange(256)))
                m = bytes(b)
            state = rnd.choice((HELLO, EXTRAS, CERT, VERIFY, FINISH, OPEN))
            self.assertTrue(self.c.inject(state, m, len(m)))
            after = self.how()[0]
            self.assertTrue(after == OVER or state <= after < OPEN or state == after == OPEN, (state, after))
            ends.add((state, after))
        self.assertIn((CERT, VERIFY), ends)


if __name__ == "__main__":
    unittest.main()
