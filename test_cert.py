#!/usr/bin/env python3
"""The check of a website's certificates (native/tlsmod/cert.c, compiled for the PC) with authorities of our own, made with openssl: good ones, and every kind that has to be refused"""
import base64
import ctypes
import glob
import hashlib
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TLS, NET = os.path.join(HERE, "native", "tlsmod"), os.path.join(HERE, "native", "netmod")
CC, SSL = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc"), shutil.which("openssl")
CLOCK, NAME, BAD_SIGNATURE, EXPIRED, MISMATCH, HOST, CRITICAL, NOT_CA, USAGE, WEAK, UNKNOWN = 1, 2, 52, 54, 55, 56, 57, 58, 59, 60, 62
EC256, EC384, PSS256, PSS384, PSS512 = 0x403, 0x503, 0x804, 0x805, 0x806
STUB = """#include <stdint.h>
#include <string.h>
#include "tls.h"
uint32_t the_time; uint8_t seed;
uint32_t tls_time(void) { return the_time; }
int tls_random(uint8_t *to, uint32_t n) { while (n--) *to++ = seed++; return 1; }
void wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }
int same(const uint8_t *a, const uint8_t *b, uint32_t n) { uint8_t x = 0; while (n--) x |= *a++ ^ *b++; return !x; }
"""


def build(folder, name, *more):
    so, stub = os.path.join(folder, name), os.path.join(folder, "stub.c")
    with open(stub, "w") as f:
        f.write(STUB)
    flags = ["-fPIC", "-O1", "-g", "-DBR_USE_UNIX_TIME=0", *os.environ.get("TLS_CFLAGS", "").split()]
    subprocess.run([CC, "-c", *flags, "-w", "-I", os.path.join(TLS, "bearssl", "inc"), *glob.glob(os.path.join(TLS, "bearssl", "*.c"))], check=True, cwd=folder) if not glob.glob(os.path.join(folder, "x509*.o")) else None
    subprocess.run([CC, "-shared", *flags, "-Wall", "-Wextra", "-Werror", *more, "-I", TLS, "-isystem", os.path.join(TLS, "bearssl", "inc"), "-o", so, stub, os.path.join(TLS, "tls.c"), os.path.join(TLS, "cert.c"),
                    os.path.join(NET, "sha256.c"), *glob.glob(os.path.join(NET, "monocypher", "*.c")), *glob.glob(os.path.join(folder, "*.o"))], check=True)
    c = ctypes.CDLL(so)
    ctypes.c_uint32.in_dll(c, "the_time").value = int(time.time())
    return c


def der(pem):
    return base64.b64decode(re.search(r"-----BEGIN CERTIFICATE-----(.*?)-----END", pem, re.S)[1])


@unittest.skipUnless(CC and SSL, "needs a C compiler and openssl")
class Certificates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        d = tempfile.TemporaryDirectory()
        cls.addClassCleanup(d.cleanup)
        cls.dir, cls.der = d.name, {}
        ca, inter = "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,keyCertSign,cRLSign", "basicConstraints=critical,CA:TRUE,pathlen:0\nkeyUsage=critical,keyCertSign"
        leaf = "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nsubjectAltName=DNS:example.org,DNS:*.wild.org"
        make = cls.make
        make("rootr", "rsa:2048", "Root R", None, ca)
        make("roote", "P-384", "Root E", None, ca)
        make("fake", "P-384", "Root E", None, ca)                   # the same name, another key
        make("other", "P-256", "Root of somebody", None, ca)
        make("midr", "rsa:3072", "Mid R", "rootr", inter)
        make("mide", "P-256", "Mid E", "roote", inter)
        make("midf", "P-256", "Mid E", "fake", inter)
        make("mido", "P-256", "Mid O", "other", inter)
        make("notca", "P-256", "Mid N", "roote", "basicConstraints=critical,CA:FALSE")
        make("nouse", "P-256", "Mid U", "roote", "basicConstraints=critical,CA:TRUE\nkeyUsage=critical,digitalSignature")
        make("rules", "P-256", "Mid C", "roote", inter + "\nnameConstraints=critical,permitted;DNS:other.org")
        make("weakm", "rsa:1024", "Mid W", "rootr", inter)
        make("under", "P-256", "Mid of mid", "mide", inter)          # pathlen:0 does not allow it
        make("sha1m", "P-256", "Mid 1", "rootr", inter, "-sha1")
        make("e256", "P-256", "e256", "mide", leaf)
        make("e384", "P-384", "e384", "mide", leaf, "-sha384")
        make("e521", "P-521", "e521", "mide", leaf)
        make("r2048", "rsa:2048", "r2048", "midr", leaf, "-sha512")
        make("r2049", "rsa:2049", "r2049", "midr", leaf)
        make("r1024", "rsa:1024", "r1024", "midr", leaf)
        make("old", "P-256", "example.org", "mide", "basicConstraints=critical,CA:FALSE")       # only the old place of the name
        make("trap", "P-256", "example.org", "mide", leaf.replace("DNS:example.org", "DNS:else.org"))   # its real names are others
        make("only", "P-256", "only", "mide", leaf.replace("digitalSignature", "keyAgreement"))
        make("own", "P-256", "own", None, leaf)
        for m in "midf mido notca nouse rules weakm under sha1m e256".split():
            make("by_" + m, "P-256", "leaf", m, leaf)
        roots = "date 2020-01-03\n" + "".join("\n# %s\n# sha256 %s\n%s" % (n, hashlib.sha256(cls.der[n]).hexdigest(), cls.text(n + ".pem")) for n in ("rootr", "roote"))
        cls.write("roots.pem", roots)
        with open(cls.at("test_roots.h"), "w") as f:
            subprocess.run([sys.executable, os.path.join(TLS, "mk_roots.py"), cls.at("roots.pem")], stdout=f, check=True)
        cls.c = build(cls.dir, "cert.so", '-DROOTS_H="%s"' % cls.at("test_roots.h"))

    @classmethod
    def at(cls, name):
        return os.path.join(cls.dir, name)

    @classmethod
    def text(cls, name):
        with open(cls.at(name)) as f:
            return f.read()

    @classmethod
    def write(cls, name, text):
        with open(cls.at(name), "wb" if isinstance(text, bytes) else "w") as f:
            f.write(text)

    @classmethod
    def make(cls, name, key, subject, by, ext, digest="-sha256"):
        kind = ["-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:" + key[4:]] if key[:3] == "rsa" else ["-algorithm", "EC", "-pkeyopt", "ec_paramgen_curve:" + key]
        run = lambda *a: subprocess.run([SSL, *a], check=True, capture_output=True, cwd=cls.dir)
        run("genpkey", *kind, "-out", name + ".key")
        run("req", "-new", "-key", name + ".key", "-subj", "/CN=" + subject, "-out", name + ".csr")
        cls.write(name + ".ext", ext + "\n")
        run("x509", "-req", "-in", name + ".csr", "-days", "9", digest, "-extfile", name + ".ext", "-out", name + ".pem", "-set_serial", str(len(cls.der) + 2),
            *(["-CA", by + ".pem", "-CAkey", by + ".key"] if by else ["-signkey", name + ".key"]))
        cls.der[name] = der(cls.text(name + ".pem"))

    def setUp(self):
        self.now(0)

    def now(self, days):
        ctypes.c_uint32.in_dll(self.c, "the_time").value = int(time.time() + days * 86400)

    def ask(self, chain, host=b"example.org", seed=1):
        """-> cert_end(); a chain is names, or bytes"""
        cut, name = random.Random(seed), ctypes.create_string_buffer(host)
        self.c.cert_begin(name)
        ctypes.memset(name, 0x41, len(host))              # whoever asked needs its memory for something else
        for b in chain:
            b = self.der.get(b, b)
            self.c.cert_next(len(b))
            while b:
                n = cut.choice((1, 7, 100, 5000))
                self.c.cert_add(b[:n], len(b[:n]))
                b = b[n:]
            self.c.cert_done()
        return self.c.cert_end()

    def sign(self, key, digest, text, salt=None):
        self.write("text", text)
        return subprocess.run([SSL, "dgst", digest, "-sign", key + ".key", *(["-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:%d" % salt] if salt is not None else []), "text"],
                              cwd=self.dir, check=True, capture_output=True).stdout

    def test_good_ones(self):
        for chain in ("e256", "mide"), ("e384", "mide"), ("r2048", "midr"), ("r2049", "midr"), ("e256", "mide", "roote"), ("e256", "mide", "rootr"), ("old", "mide"):
            for seed in range(3):
                self.assertEqual(self.ask(chain, seed=seed), 0, chain)
        for host in b"EXAMPLE.org", b"a.wild.org", b"B.Wild.ORG":
            self.assertEqual(self.ask(("e256", "mide"), host), 0, host)

    def test_bad_ones(self):
        good = "e256", "mide"
        for chain, why in {("e256",): UNKNOWN, ("mide", "e256"): None, ("e256", "midr"): MISMATCH, ("own",): UNKNOWN, ("by_mido", "mido"): UNKNOWN, ("by_mido", "mido", "other"): UNKNOWN,
                           ("by_midf", "midf"): UNKNOWN, ("by_midf", "midf", "fake"): UNKNOWN, ("by_midf", "mide"): BAD_SIGNATURE, ("by_notca", "notca"): NOT_CA, ("by_nouse", "nouse"): USAGE,
                           ("by_e256", "e256", "mide"): NOT_CA, ("by_under", "under", "mide"): NOT_CA, ("by_rules", "rules"): CRITICAL, ("by_weakm", "weakm"): WEAK, ("r1024", "midr"): WEAK,
                           ("by_sha1m", "sha1m"): 49, ("trap", "mide"): HOST, (): 35, (b"",): None, (b"hello",): None, ("e256", b""): None}.items():
            got = self.ask(chain)
            self.assertNotEqual(got, 0, chain)
            if why is not None:
                self.assertEqual(got, why, chain)
        for host in b"example.com", b"www.example.org", b"example.org.evil.com", b"ample.org", b"example.or", b"xexample.org", b"wild.org", b"a.b.wild.org", b".wild.org.", b"*", b"127.0.0.1", b"example.org\nx":
            self.assertEqual(self.ask(good, host), HOST, host)
        for host in b"", b"a" * 254:
            self.assertEqual(self.ask(good, host), NAME)
        for days, why in (-3, EXPIRED), (20, EXPIRED), (0, 0):
            self.now(days)
            self.assertEqual(self.ask(good), why)
        for t in 0, 1, 1577836800 - 1:                       # no clock, or one that stands before the list of roots was made
            ctypes.c_uint32.in_dll(self.c, "the_time").value = t
            self.assertEqual(self.ask(good), CLOCK)

    def test_every_changed_byte(self):
        rnd = random.Random(4)
        for chain in ("e256", "mide"), ("r2048", "midr"):
            for which in 0, 1:
                b = self.der[chain[which]]
                nothing = b.rfind(bytes.fromhex("2a864886f70d0101") + (b"\x0d" if which == 0 else b"\x0b") + b"\5\0")     # after the name of the signature's kind, outside of what is signed: means nothing, is not looked at
                self.assertEqual(nothing > 400, chain[0] == "r2048")
                for i in range(len(b)):
                    if nothing > 0 and i in (nothing + 9, nothing + 10):
                        continue
                    x = bytearray(b)
                    x[i] ^= 1 << rnd.randrange(8)
                    two = [self.der[n] for n in chain]
                    two[which] = bytes(x)
                    self.assertNotEqual(self.ask(two), 0, (chain, which, i))
                for i in range(0, len(b), 9):
                    two = [self.der[n] for n in chain]
                    two[which] = b[:i]
                    self.assertNotEqual(self.ask(two), 0)
                    two[which] = b[:i] + rnd.randbytes(20) + b[i:]
                    self.assertNotEqual(self.ask(two), 0)

    def test_the_signature(self):
        text = b"what was said"
        yes = lambda how, sig, t=text: self.c.cert_signed(how, t, len(t), sig, len(sig))
        ways = {EC256: ("-sha256", None), EC384: ("-sha384", None), PSS256: ("-sha256", 32), PSS384: ("-sha384", 48), PSS512: ("-sha512", 64)}
        for key, mid, fits in ("e256", "mide", (EC256,)), ("e384", "mide", (EC384,)), ("e521", "mide", ()), ("r2048", "midr", (PSS256, PSS384, PSS512)), ("r2049", "midr", (PSS256, PSS384, PSS512)), ("only", "mide", ()):
            for how, (digest, salt) in ways.items():
                if (salt is None) != (mid == "mide"):
                    continue
                sig = self.sign(key, digest, text, salt)
                self.assertEqual(self.ask((key, mid)), 0)
                self.assertEqual(yes(how, sig), int(how in fits), (key, how))
                for other in (*ways, 0, 0x401, 0x501, 0x601, 0x203, 0x603, 0x807, 0x809, 0x10403, -1):
                    if other != how:
                        self.assertEqual(yes(other, sig), 0, (key, how, other))
                if how not in fits:
                    continue
                self.assertEqual(yes(how, sig, b"what was sayd"), 0)
                for i in range(len(sig)):
                    x = bytearray(sig)
                    x[i] ^= 1
                    self.assertEqual(yes(how, bytes(x)), 0, i)
                for x in b"", sig[:-1], sig + b"\0", b"\0" + sig, bytes(len(sig)), b"\xff" * len(sig), sig * 3:
                    self.assertEqual(yes(how, x), 0)
                if salt:
                    for wrong in 0, 20, salt - 1, salt + 1:
                        self.assertEqual(yes(how, self.sign(key, digest, text, wrong)), 0, wrong)
                    self.assertEqual([yes(h, self.sign(key, digest, text)) for h in (how, 0x401, 0x501, 0x601)], [0] * 4)      # the older kind, only for certificates
        sig = self.sign("e256", "-sha256", text)             # the key of a server that was not believed is no key
        for chain, host in (("own",), b"example.org"), (("e256", "mide"), b"else.org"), (("e256",), b"example.org"):
            self.assertNotEqual(self.ask(chain, host), 0)
            self.assertEqual(yes(EC256, sig), 0)
        self.c.cert_begin(b"example.org")
        self.assertEqual(yes(EC256, sig), 0)
        self.assertEqual(self.ask(("e384", "mide")), 0)      # another key
        self.assertEqual(yes(EC256, sig), 0)

    def visit(self, cert, mid, host=b"example.org"):
        """a whole visit of openssl s_server -> (state, reason)"""
        self.write("chain", self.text(mid + ".pem"))
        p = subprocess.Popen([SSL, "s_server", "-accept", "127.0.0.1:0", "-naccept", "1", "-tls1_3", "-no_ticket", "-cert", cert + ".pem", "-key", cert + ".key", "-cert_chain", "chain"],
                             cwd=self.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        try:
            m = None
            while not m:
                line = p.stdout.readline()
                self.assertTrue(line, "s_server ended")
                m = re.match(rb"ACCEPT .*:(\d+)", line)
            with socket.create_connection(("127.0.0.1", int(m[1])), 5) as s:
                name = ctypes.create_string_buffer(host)
                self.c.tls_begin(name)
                ctypes.memset(name, 0x41, len(host))
                while self.c.tls_state() not in (6, 7, 8):
                    b = ctypes.c_void_p()
                    n = self.c.tls_out(ctypes.byref(b))
                    s.sendall(ctypes.string_at(b, n))
                    self.c.tls_sent(n)
                    x = s.recv(9000)
                    self.assertTrue(x)
                    while x and self.c.tls_state() != 8:
                        x = x[self.c.tls_in(x, len(x)):]
            return self.c.tls_state(), self.c.tls_why()
        finally:
            p.kill()
            p.wait()
            p.stdout.close()
            p.stdin.close()

    def test_a_whole_visit(self):
        for cert, mid in ("e256", "mide"), ("e384", "mide"), ("r2048", "midr"), ("r2049", "midr"):
            self.assertEqual(self.visit(cert, mid), (6, 0), cert)
        self.assertEqual(self.visit("e256", "mide", b"else.org"), (8, 32 + HOST))
        self.assertEqual(self.visit("by_mido", "mido"), (8, 32 + UNKNOWN))
        self.assertEqual(self.visit("only", "mide"), (8, 3))
        self.now(20)
        self.assertEqual(self.visit("e256", "mide"), (8, 32 + EXPIRED))
        ctypes.c_uint32.in_dll(self.c, "the_time").value = 0
        self.assertEqual(self.visit("e256", "mide"), (8, 32 + CLOCK))


class Roots(unittest.TestCase):
    def test_the_list(self):
        made = subprocess.run([sys.executable, os.path.join(TLS, "mk_roots.py")], check=True, capture_output=True, text=True).stdout
        with open(os.path.join(TLS, "roots.h")) as f:
            self.assertEqual(f.read(), made, "python3 mk_roots.py > roots.h")
        self.assertEqual(made.count("BR_X509_TA_CA"), 16)
        with open(os.path.join(TLS, "roots.pem")) as f, tempfile.NamedTemporaryFile("w") as bad:
            text = f.read()
            bad.write(text.replace("# sha256 96bc", "# sha256 96bd"))
            bad.flush()
            self.assertNotEqual(subprocess.run([sys.executable, os.path.join(TLS, "mk_roots.py"), bad.name], capture_output=True).returncode, 0)


if __name__ == "__main__":
    unittest.main()
