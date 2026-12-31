# The frames of the calculator's own network: its end (native/netmod/link.c, compiled for the PC) and the bridge's (tools/a84link.py) with a bad cable between them
import ctypes
import hashlib
import os
import random
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import a84bridge
import a84link
import a84pair
import A84NS

NET = os.path.join(HERE, "native", "netmod")
sys.path.insert(0, NET)
from ed25519_examples import RFC, wrong
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
ROOM = 2880
BAD = -4
ALONE, ASKS, REFUSED, UP = range(4)
NAME, PC, KEY = b"calc-one", b"computer", bytes(range(32))


@unittest.skipUnless(CC, "needs a C compiler")
class Cable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so = os.path.join(cls.dir.name, "link.so")
        stub = os.path.join(cls.dir.name, "stub.c")
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nint (*g)(int, void *, uint32_t); void (*d)(int); void (*t)(void *, uint32_t);\n"
                    "int link_get(int i, uint8_t *to, uint32_t r) { return g(i, to, r); }\nvoid link_done(int n) { d(n); }\nvoid link_take(uint8_t *p, uint32_t n) { t(p, n); }\n"
                    "int (*r)(void *, uint32_t), (*s)(const void *, uint32_t, void *), (*i)(void *), (*k)(const void *, void *);\n"
                    "int link_random(uint8_t *to, uint32_t n) { return r(to, n); }\nint link_sha(const uint8_t *p, uint32_t n, uint8_t *to) { return s(p, n, to); }\n"
                    "int (*q)(int, void *); int link_keys(int what, void *p) { return q(what, p); }\n"
                    "int link_id(uint8_t *to) { return i(to); }\nint link_key(const uint8_t *c, uint8_t *to) { return k(c, to); }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-Wall", "-Wextra", "-Werror", "-Wno-unused-function", "-I", NET, "-o", so, stub, *[os.path.join(NET, f) for f in ("link.c", "pair.c", "monocypher/monocypher.c", "monocypher/monocypher-ed25519.c")]], check=True)
        cls.c = ctypes.CDLL(so)
        cls.keep = []
        for name, kind, f in (("g", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32), lambda i, to, r: cls.now.get(i, to, r)),
                              ("d", ctypes.CFUNCTYPE(None, ctypes.c_int), lambda n: cls.now.done(n)),
                              ("t", ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32), lambda p, n: cls.now.came.append(ctypes.string_at(p, n))),
                              ("r", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32), lambda to, n: cls.give(to, cls.now.rnd.randbytes(n))),
                              ("s", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p), lambda p, n, to: n <= 512 and cls.give(to, hashlib.sha256(ctypes.string_at(p, n)).digest())),
                              ("q", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_void_p), lambda what, p: cls.now.store(what, p)),
                              ("i", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p), lambda to: cls.give(to, NAME if cls.now.mine else None)),
                              ("k", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p), lambda c, to: cls.give(to, cls.now.mine.get(ctypes.string_at(c, 8))))):
            cb = kind(f)
            cls.keep.append(cb)
            ctypes.c_void_p.in_dll(cls.c, name).value = ctypes.cast(cb, ctypes.c_void_p).value

    @staticmethod
    def give(to, b):
        if b:
            ctypes.memmove(to, b, len(b))
        return int(bool(b))

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        type(self).now = self
        self.out, self.came, self.went, self.ms = [], [], [], 1000
        self.buf = ctypes.create_string_buffer(ROOM)
        self.rnd = random.Random(5)
        self.mine = {PC: KEY}
        self.c.link_up()
        self.link = self.bridge()

    def store(self, what, p):
        if what == 1:                                       # KEYS_NEW: our name, behind the 56 bytes of the pair
            return self.give(p + 56, NAME)
        b = ctypes.string_at(p, 64)
        self.assertEqual((what, b[56:]), (3, NAME))         # KEYS_KEEP
        self.mine[b[:8]] = b[8:40]
        self.kept = b[40:56]
        return 1

    def bridge(self, pairs=None):
        return a84link.Link(A84NS.build, self.went.append, {NAME: (PC, KEY)} if pairs is None else pairs)

    def get(self, i, to, room):
        if i >= len(self.out):
            return 0
        if len(self.out[i]) > room:
            return -1
        ctypes.memmove(to, self.out[i], len(self.out[i]))
        return len(self.out[i])

    def done(self, n):
        self.assertLessEqual(n, len(self.out))
        del self.out[:n]

    def draw(self):
        """-> the frame that the calculator draws now, or None"""
        n = self.c.link_out(self.buf, ROOM, self.ms)
        self.assertGreaterEqual(n, 0)
        return self.buf.raw[:n] if n else None

    def hear(self, frame):
        b = ctypes.create_string_buffer(frame, len(frame))
        return self.c.link_in(b, len(frame))

    def show(self, frame):
        t, seq, payload = A84NS.parse(frame)
        self.assertEqual(t, a84link.T_NET)
        return self.link.frame(payload)

    def meet(self):
        self.show(self.draw())
        for f in self.link.frames(0):
            self.hear(f)
        self.show(self.draw())

    def test_meet(self):
        self.out.append(b"early")
        f = self.draw()
        self.assertNotIn(b"early", f)                       # (nobody knows yet who listens)
        self.show(f)
        a = self.link.frames(0)
        self.assertEqual((len(a), self.hear(a[0])), (1, 0))
        self.assertIsNone(None if not self.link.frames(0) else 1)
        self.show(self.draw())
        self.assertEqual(self.went, [b"early"])
        for f in self.link.frames(0):
            self.hear(f)
        self.assertEqual(self.out, [])
        self.assertIsNone(self.draw())                      # and then it is quiet
        self.assertEqual(self.link.frames(9), [])

    def test_hello_is_repeated(self):
        self.assertIsNotNone(self.draw())
        self.assertIsNone(self.draw())
        self.ms += 1000
        self.assertIsNotNone(self.draw())

    def test_new_frame_keeps_what_was_not_confirmed(self):
        self.meet()
        self.out.append(b"one")
        self.draw()                                         # nobody took a picture of this one
        self.out.append(b"two")
        self.show(self.draw())
        self.assertEqual(self.went, [b"one", b"two"])

    def test_confirmation_needs_no_packet(self):
        self.meet()
        self.link.put(b"x" * 40)
        for f in self.link.frames(0):
            self.assertEqual(self.hear(f), 1)
        self.show(self.draw())
        self.assertEqual((self.link.packets, self.came), ([], [b"x" * 40]))

    def test_worst_bytes_fit_into_a_message(self):
        # a USB message doubles bytes below 32, 126 and 127: 1,200 zeros would need 2,400 characters
        self.meet()
        rnd = random.Random(1)
        for p in (bytes(1200), b"\x7e" * 1200, bytes(range(256)) * 5, rnd.randbytes(1200), bytes(a84link.MOST - 2)):
            self.link.put(p)
        for f in self.link.frames(0):
            self.assertLessEqual(len(a84bridge.usb_text(f, 65)), a84bridge.FIELD * a84bridge.FIELDS)
            self.assertGreater(self.hear(f), 0)
        self.assertEqual(self.came, [bytes(1200), b"\x7e" * 1200, bytes(range(256)) * 5, self.came[3], bytes(a84link.MOST - 2)])
        self.show(self.draw())
        self.link.put(bytes(3000))
        self.link.put(b"next")
        for f in self.link.frames(0):
            self.hear(f)
        self.assertEqual(self.came[-1], b"next")

    def test_too_long_for_the_strip(self):
        self.meet()
        self.out += [bytes(3000), b"next"]
        for _ in range(3):
            f = self.draw()
            if f:
                self.assertLessEqual(len(f), 2860)
                self.show(f)
        self.assertEqual(self.went, [b"next"])

    def test_more_than_one_frame_holds(self):
        self.meet()
        want = [bytes([i]) * 1200 for i in range(8)]
        self.out += want
        for _ in range(6):
            f = self.draw()
            if f:
                self.show(f)
            for f in self.link.frames(0):
                self.hear(f)
        self.assertEqual(self.went, want)

    def test_damaged_and_old_frames(self):
        self.meet()
        self.link.put(b"y" * 50)
        f = self.link.frames(0)[0]
        for n in range(len(f)):
            self.hear(f[:n])
        for bad in (f[:5] + b"\xff\xff" + f[7:], f[:5] + b"\0\3" + f[7:], b"\xa8\x04" + f[2:], f[:7] + b"\1" + f[8:], f[:7] + b"\3" + f[8:], f[:7] + b"\4" + f[8:]):
            self.assertIn(self.hear(bad), (BAD, 0))
        self.assertEqual((self.came, self.c.link_state()), ([], UP))
        for i in range(7, len(f) - 4):                      # every bit counts (the mask at 8 turns all of them)
            x = bytearray(f)
            x[i] ^= 1 << i % 8
            self.assertIn(self.hear(bytes(x)), (BAD, 0))
        x = bytearray(f)
        x[9] ^= 1
        self.assertEqual(self.hear(bytes(x)), BAD)          # another session
        self.assertEqual(self.came, [])
        self.assertEqual((self.hear(f), self.hear(f)), (1, BAD))
        rnd = random.Random(2)
        for i in range(20000):
            x = bytearray(f)
            for _ in range(rnd.randrange(1, 4)):
                x[rnd.randrange(len(x))] = rnd.randrange(256)
            self.hear(bytes(x))
        for i in range(2000):
            self.link.frame(rnd.randbytes(rnd.randrange(90)))
            x = bytearray(A84NS.parse(f)[2])
            x[rnd.randrange(len(x))] ^= 1 << rnd.randrange(8)
            self.link.frame(bytes(x))

    def test_bridge_starts_again(self):
        self.meet()
        self.out.append(b"a")
        self.draw()
        self.link = self.bridge()
        self.ms += 1000
        for i in range(4):
            f = self.draw()
            if f:
                self.show(f)
            for f in self.link.frames(i):
                self.hear(f)
        self.link.put(b"b")
        for f in self.link.frames(9):
            self.hear(f)
        self.assertEqual((self.went, self.came), ([b"a"], [b"b"]))

    def test_the_bridge_takes_only_what_is_signed(self):
        self.meet()
        self.out.append(b"mine" * 9)
        f = A84NS.parse(self.draw())[2]
        for i in range(len(f)):
            for bit in range(8):
                x = bytearray(f)
                x[i] ^= 1 << bit
                self.link.frame(bytes(x))
        self.assertEqual(self.went, [])
        head = a84link.HEAD.pack(a84link.DATA, 0, self.link.theirs, self.link.mine, 99, 0, 0) + b"\0\4fake"
        self.link.frame(head)                               # (what a program could draw: it sees the sessions, but has no key)
        self.link.frame(head + bytes(16))
        self.link.frame(head + a84link.tag(bytes(32), b"u", head))
        self.link.frame(head + a84link.tag(KEY, b"d", head))        # signed, but by the bridge: sent back to it
        self.assertEqual(self.went, [])
        self.assertTrue(self.link.frame(f))
        self.assertEqual(self.went, [b"mine" * 9])
        self.assertFalse(self.link.frame(f))
        self.assertEqual(self.went, [b"mine" * 9])

    def test_frames_do_not_go_back(self):
        # the calculator's own frame, given to its own door
        self.meet()
        self.out.append(b"x" * 20)
        self.assertEqual((self.hear(self.draw()), self.came), (BAD, []))

    def test_old_frames_of_another_session(self):
        # the bridge starts again, and somebody has kept what it sent before
        self.meet()
        self.link.put(b"old")
        old = self.link.frames(0)
        for f in old:
            self.hear(f)
        self.came.clear()
        self.link = self.bridge()
        self.out.append(b"x")
        before = self.show(self.draw())
        for i in range(5):
            for f in self.link.frames(i):
                self.hear(f)
            for f in old:
                self.assertEqual(self.hear(f), BAD)
            f = self.draw()
            if f:
                self.show(f)
        self.assertEqual((self.c.link_state(), self.came, self.went), (UP, [], [b"x"]))

    def test_not_paired(self):
        self.link = self.bridge({})
        self.out.append(b"secret")
        f = self.draw()
        self.show(f)
        for f in self.link.frames(0):
            self.hear(f)
        self.assertEqual(self.c.link_state(), REFUSED)
        self.ms += 1000
        self.assertNotIn(b"secret", self.draw())            # (it goes on asking, in case it is another computer now)
        self.link = self.bridge({NAME: (PC, bytes(32))})    # another key
        self.ms += 1000
        self.show(self.draw())
        for f in self.link.frames(0):
            self.assertEqual(self.hear(f), BAD)
        self.assertEqual(self.c.link_state(), REFUSED)
        self.link = self.bridge({NAME: (b"stranger", KEY)})
        self.ms += 1000
        self.show(self.draw())
        for f in self.link.frames(0):
            self.assertEqual(self.hear(f), BAD)
        self.link = self.bridge()
        self.ms += 1000
        self.meet()
        self.assertEqual((self.c.link_state(), self.went), (UP, [b"secret"]))

    def test_x25519(self):
        # RFC 7748, 5.2 and 6.1
        h = bytes.fromhex
        for k, u, r in (("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4", "e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c",
                         "c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552"),
                        ("4b66e9d4d1b4673c5ad22691957d6af5c11b6421e0ea01d42ca4169e7918ba0d", "e5210f12786811d3f4b7959d0538ae2c31dbe7106fc03c3efc4cd549c715a493",
                         "95cbde9476e8907d7aade45cb4b873f88b595a68799fa152e6f8f7647aac7957"),
                        ("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb", "8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a",
                         "4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742")):
            self.assertEqual(a84pair.x25519(h(k), h(u)).hex(), r)
            p = ctypes.create_string_buffer(h(u), 32)
            self.assertEqual((self.c.x25519(p, h(k)), p.raw.hex()), (1, r))
        rnd = random.Random(8)
        for i in range(60):
            k, u = rnd.randbytes(32), rnd.randbytes(32) if i % 4 else b"\xff" * 31 + bytes((rnd.randrange(256),))
            p = ctypes.create_string_buffer(u, 32)
            self.c.x25519(p, k)
            self.assertEqual(p.raw, a84pair.x25519(k, u))
        for u in (bytes(32), b"\1" + bytes(31), b"\xed" + b"\xff" * 30 + b"\x7f"):         # these give everybody the same secret
            p = ctypes.create_string_buffer(u, 32)
            self.assertEqual((self.c.x25519(p, rnd.randbytes(32)), p.raw), (0, bytes(32)))

    def test_signatures(self):
        # Ed25519 as in RFC 8032: what ssh and the check of packages need. What was changed is refused, also the second way to write the same signature
        for secret, public, message, sig in RFC:
            both, pub, out = (ctypes.create_string_buffer(n) for n in (64, 32, 64))
            self.c.crypto_ed25519_key_pair(both, pub, ctypes.create_string_buffer(secret, 32))
            self.assertEqual((both.raw, pub.raw), (secret + public, public))
            self.c.crypto_ed25519_sign(out, both, message, ctypes.c_size_t(len(message)))
            self.assertEqual(out.raw, sig)
            check = lambda p, m, s: self.c.crypto_ed25519_check(s, p, m, ctypes.c_size_t(len(m)))
            self.assertEqual(check(public, message, sig), 0)
            for p, m, s in wrong(public, message, sig):
                self.assertNotEqual(check(p, m, s), 0)

    ASK = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_char_p, ctypes.c_char_p)

    def pairing(self, between=lambda f, up: f):
        """both sides as far as the question; between: whoever sits on the cable"""
        self.mine = {}
        self.pairs = a84pair.Pairs()
        self.link = self.bridge(self.pairs)
        self.open = a84pair.Pairing(self.pairs, "my-computer")
        self.link.pairing = lambda: self.open
        self.c.link_up()
        self.assertEqual(self.c.pair_begin(), 1)
        self.c.link_say()
        self.step = lambda: self.exchange(between)
        for i in range(4):
            self.step()

    def exchange(self, between):
        self.ms += 1000
        f = self.draw()
        if f:
            f = between(f, True)
            self.show(f)
        for f in self.link.frames(self.ms / 1000):
            self.hear(between(f, False))

    def say(self, yes):
        asked = []
        cb = self.ASK(lambda number, who: asked.append((number.decode(), who.decode())) or yes)
        r = self.c.pair_ask(cb)
        self.c.link_again()
        return r, asked

    def test_pairing(self):
        self.pairing()
        r, asked = self.say(1)
        self.assertEqual((r, asked), (1, [(self.open.number, "my-computer")]))
        self.assertEqual((len(self.mine), self.pairs), (1, {}))
        self.step()
        self.assertEqual(self.c.link_state(), REFUSED)      # (nobody said yes on the computer yet)
        self.open.accept()
        self.assertEqual({self.pairs.me: self.pairs[NAME][1]}, self.mine)
        self.out.append(b"hello")
        for i in range(3):
            self.step()
        self.assertEqual((self.c.link_state(), self.went), (UP, [b"hello"]))

    def test_paired_again(self):
        # the calculator says yes first, and hello at once: the computer knows the old key then, and must not stay with it after its own yes
        self.pairing()
        self.say(1)
        self.open.accept()
        for i in range(3):
            self.step()
        old = dict(self.mine)
        self.open = a84pair.Pairing(self.pairs, "my-computer")
        self.c.link_up()
        self.assertEqual(self.c.pair_begin(), 1)
        self.c.link_say()
        for i in range(4):
            self.step()
        self.assertEqual(self.say(1)[0], 1)
        for i in range(2):
            self.step()
        self.assertNotEqual(self.c.link_state(), UP)
        self.open.accept()
        self.assertNotEqual(self.mine, old)
        self.out.append(b"hello")
        for i in range(4):
            self.step()
        self.assertEqual((self.c.link_state(), self.went), (UP, [b"hello"]))

    def test_forgotten_on_the_computer(self):
        # counts at once, not only for the next connection
        self.pairing()
        self.say(1)
        self.open.accept()
        for i in range(4):
            self.step()
        self.out.append(b"one")
        self.step()
        self.assertEqual((self.c.link_state(), self.went), (UP, [b"one"]))
        self.link.pairing = lambda: None
        self.pairs.forget()
        self.out.append(b"two")
        for i in range(5):
            self.step()
        self.assertEqual((self.c.link_state(), self.went, self.link.theirs), (REFUSED, [b"one"], None))

    def test_no_on_the_calculator(self):
        self.pairing()
        self.assertEqual(self.say(0)[0], 0)
        self.assertEqual((self.mine, self.c.link_state()), ({}, ALONE))
        self.assertEqual(self.say(1), (BAD, []))            # (and the question does not come back)

    def test_the_computer_does_not_pair_now(self):
        self.pairing()
        self.link = self.bridge(self.pairs)
        self.c.pair_begin()
        self.c.link_say()
        self.exchange(lambda f, up: f)
        self.assertEqual(self.c.pair_step(), 2)             # PAIR_CLOSED

    def test_somebody_in_the_middle(self):
        # agrees on a key with each side: then the numbers are not the same
        me = a84pair.Pairing(a84pair.Pairs(), "my-computer")
        secret, rand = b"\5" * 32, bytes(16)
        mine = a84pair.x25519(secret, b"\x09" + bytes(31)) + rand
        seen = []

        def between(f, up):
            t, seq, p = A84NS.parse(f)
            h, b = p[:26], p[26:]
            if p[0] != a84link.PAIR:
                return f
            if up:
                seen.append(me.step(b))
                b = b[:9] + hashlib.sha256(mine).digest() if b[0] == 1 else b"\3" + mine
            elif seen and seen[-1]:
                b = seen[-1]
            return A84NS.build(t, seq, h + b)
        self.pairing(between)
        r, asked = self.say(0)
        self.assertEqual(asked[0][0], me.number)            # (it worked for the one in the middle, with both)
        self.assertIsNotNone(self.open.number)
        self.assertNotEqual(asked[0][0], self.open.number)

    def test_a_key_that_was_not_announced(self):
        def between(f, up):
            t, seq, p = A84NS.parse(f)
            return A84NS.build(t, seq, p[:30] + b"!" + p[31:]) if up and p[26] == 3 else f
        self.pairing(between)
        self.assertIsNone(self.open.number)

    def test_rubbish_in_a_pairing(self):
        rnd = random.Random(4)
        for i in range(300):
            def between(f, up):
                t, seq, p = A84NS.parse(f)
                return f if rnd.random() < 0.7 else A84NS.build(t, seq, p[:26] + rnd.randbytes(len(p) - 26))
            self.pairing(between)
        p = a84pair.Pairing(a84pair.Pairs())
        for i in range(3000):
            p.step(bytes((rnd.randrange(4),)) + rnd.randbytes(rnd.choice((40, 48, 3))))
        self.assertIsNone(p.number)

    def test_never_paired(self):
        self.mine = {}
        self.c.link_up()
        self.out.append(b"secret")
        self.assertEqual((self.c.link_state(), self.draw()), (ALONE, None))

    def run_bad(self, seed, loss):
        """both ways at once over a cable that loses, repeats and damages; the calculator takes a picture only now and then"""
        self.setUp()
        rnd = random.Random(seed)
        up = [bytes([i & 255, i >> 8]) + rnd.randbytes(rnd.randrange(1, 1200)) for i in range(120)]
        down = [bytes([i & 255, i >> 8]) + rnd.randbytes(rnd.randrange(1, 1200)) for i in range(200)]
        a, b, screen, before = list(up), list(down), None, None
        for turn in range(20000):
            self.ms += 40
            if a and len(self.out) < 8 and rnd.random() < 0.5:
                self.out.append(a.pop(0))
            while b and self.link.theirs and len(self.link.packets) < 20 and len(self.went):
                self.link.put(b.pop(0))
            f = self.draw()
            if f and rnd.random() >= loss:                  # (else something covered it)
                screen = f
            if screen and rnd.random() < 0.6:               # a picture, now and then of a frame that is half drawn
                s = screen if rnd.random() >= loss or not before else screen[:300] + before[300:]
                fr = A84NS.parse(s)
                if fr:
                    self.link.frame(fr[2])
                before = screen
            for f in self.link.frames(self.ms / 1000):
                while True:
                    if rnd.random() >= loss:
                        self.hear(f)
                    if rnd.random() >= loss:
                        break
            if not a and not b and not self.out and not self.link.packets:
                break
        self.assertEqual(self.went, up)
        self.assertEqual(self.came, down)
        return turn

    def test_bad_cable(self):
        for seed in range(12):
            with self.subTest(seed=seed):
                self.run_bad(seed, 0.3 * (seed % 3))

    def test_numbers_begin_again_after_65536(self):
        self.meet()
        self.link.first = self.link.want = 0
        for i in range(66000):
            self.out.append(b"%d" % i)
            f = self.draw()
            self.show(f)
            self.went.clear()
            self.link.put(b"%d" % i)
            for f in self.link.frames(0):
                self.hear(f)
            self.assertEqual(self.came, [b"%d" % i])
            self.came.clear()
            if i % 5000 == 0:
                self.assertEqual(self.out, [])


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.sent = []
        self.r = a84link.Router(self.sent.append)

    def ping(self, to=(10, 84, 0, 1), data=b"hello", kind=8, proto=1, frag=0):
        import struct
        b = struct.pack(">BBHHH", kind, 0, 0, 7, 9) + data
        b = b[:2] + a84link.summed(b).to_bytes(2, "big") + b[4:]
        h = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(b), 1, frag, 64, proto, 0, bytes((10, 84, 0, 2)), bytes(to))
        return h[:10] + a84link.summed(h).to_bytes(2, "big") + h[12:] + b

    def test_answers(self):
        for data in (b"", b"hello", b"odd", bytes(1100)):
            self.r.packet(self.ping(data=data))
            a = self.sent.pop()
            self.assertEqual((a84link.summed(a[:20]), a84link.summed(a[20:])), (0, 0))
            self.assertEqual((a[12:16], a[16:20], a[20], a[24:]), (bytes((10, 84, 0, 1)), bytes((10, 84, 0, 2)), 0, b"\0\7\0\x09" + data))

    def test_nothing_else(self):
        for to in ((8, 8, 8, 8), (127, 0, 0, 1), (10, 0, 0, 68), (100, 100, 1, 1), (10, 84, 0, 2), (255, 255, 255, 255)):
            self.r.packet(self.ping(to))
        self.r.packet(self.ping(proto=6))
        self.r.packet(self.ping(kind=0))
        self.r.packet(self.ping(frag=0x2000))
        good = self.ping()
        for i in range(len(good)):
            self.r.packet(good[:i])
            self.r.packet(good[:i] + bytes((good[i] ^ 4,)) + good[i + 1:])
        self.assertEqual((self.sent, self.r.dropped), ([], 9 + 2 * len(good)))


class CalculatorTests(unittest.TestCase):
    """A84IP and the ping command, with a pretend C part"""
    def setUp(self):
        import test_net
        import A84CD
        import A84IP
        import A84NC
        self.IP, self.BUSY = A84IP, A84CD.BUSY
        self.sh, self.t = test_net.T.mk()
        self.run_ = lambda line: test_net.T.run(self.sh, self.t, line)
        self.log, self.frames, self.shown = [], [bytes((168, 6)) + bytes(40)], []
        self.answer, self.state = 23, 3
        old = A84IP.TI, A84IP.A84NU.show, getattr(A84IP.time, "net", None), self.t.ti if hasattr(self.t, "ti") else None

        class Keys:
            @staticmethod
            def get_key(w):
                self.keys = getattr(self, "keys", 0) + 1
                return 45 if self.keys == getattr(self, "cancel", -1) else 0

        class TI:
            @staticmethod
            def usb_frame(b):
                if not self.frames:
                    return 0
                f = self.frames.pop()
                b[:len(f)] = f
                return len(f)
            bar = staticmethod(lambda b: self.shown.append(len(b)))

        def net(*a):
            if not a:
                self.log.append("down")
                return None
            self.log.append((a[0], bytes(a[1][:4])))
            return self.answer if a[0] == 6 else self.state if a[0] == 4 else self.steps[a[1][0]] if a[0] == 7 else 0 if a[0] != 3 or len(self.log) % 2 else 60
        A84IP.TI, A84IP.A84NU.show, A84IP.time.net, self.t.ti = TI, lambda *a: self.shown.append("off"), net, Keys

        def back():
            A84IP.TI, A84IP.A84NU.show = old[:2]
            del A84IP.time.net
            self.t.ti = old[3]
        self.addCleanup(back)

    def test_ping(self):
        out = self.run_("ping -c 1 10.84.0.1")
        self.assertIn("10.84.0.1: seq=1 time=23 ms", out)
        self.assertIn("1 sent, 1 received", out)
        self.assertEqual(self.log[0], (1, bytes((10, 84, 0, 2))))
        self.assertIn((5, bytes((10, 84, 0, 1))), self.log)
        self.assertEqual((self.log[-1], self.shown[-1], "net" in self.BUSY), ("down", "off", False))

    def pair(self, yes=1, ready=3):
        self.steps = 0, ready, yes
        write, busy = self.t.write, self.t.busy
        self.t.write = lambda x: (self.log.append(x), write(x))[1]
        self.t.busy = lambda: (self.log.append("paint"), busy())[1]
        self.sh.vfs.uid = 0
        try:
            return self.run_("net pair")
        finally:
            del self.t.write, self.t.busy

    def test_pair(self):
        self.assertIn("Paired", self.pair())
        words = [x for x in self.log if isinstance(x, str) or x[0] == 7 and x[1][0] == 2 or x[0] == 4]
        i = [n for n, x in enumerate(words) if isinstance(x, str) and "Waiting for the yes" in x][0]
        self.assertEqual((words[i - 1], words[i + 1]), ((7, b"\2"), "paint"))         # on the screen before it waits, not after
        self.assertEqual([x for x in words[i + 2:] if x][0][0], 4)
        self.assertEqual((self.log[-1] if isinstance(self.log[-1], tuple) else "", "net" in self.BUSY), ("", False))

    def test_the_firewall_says_no(self):
        old = self.IP.time.net
        self.IP.time.net = lambda *a: -5 if a and a[0] == 5 else old(*a)
        self.assertIn("firewall", self.run_("ping 192.168.1.1"))
        self.IP.time.net = old

    def test_pair_no(self):
        out = self.pair(0)
        self.assertIn("not paired", out)
        self.assertNotIn("Waiting", out)
        self.assertIn("--pair", self.pair(1, 2))
        self.sh.vfs.uid = 1000
        self.assertIn("only root", self.run_("net pair"))

    def talk(self, line, says):
        # the C part, pretended: names, one connection that takes 5 bytes at once
        sent, says, old, w = [], list(says), self.IP.time.net, {"end": 0, "asked": 0}

        def net(*a):
            what = a[0] if a else 0
            if what < 10:
                return old(*a)
            if what == 10:
                w["name"] = bytes(a[1])
                return 0
            if what == 11:
                w["asked"] += 1
                if w["asked"] == 1:
                    return -2
                a[1][:4] = bytes((1, 2, 3, 4))
                return 0 if w["name"] == b"far.org" else -4
            if what == 12:
                w["to"] = bytes(a[1])
                return 1 if a[1][0] == 1 else -5
            if what == 13:
                self.assertEqual(a[1][0], 1)
                sent.append(bytes(a[1][4:9]))
                return len(sent[-1])
            if what == 14:
                x = says.pop(0) if says else b""
                if x is None or isinstance(x, int):
                    return x or -2
                a[1][:len(x)] = x
                return len(x)
            if what == 15:
                w["end"] += 1
            return 0
        self.IP.time.net = net
        try:
            return self.run_(line), b"".join(sent), w
        finally:
            self.IP.time.net = old

    def test_nc(self):
        out, sent, w = self.talk("echo hello world | nc -N far.org 8080", [None, b"caf\xc3", None, b"\xa9 au lait\n", None])
        self.assertIn("caf\u00e9 au lait", out)
        self.assertEqual((sent, w["to"]), (b"hello world\n", bytes((1, 2, 3, 4, 31, 144))))
        self.assertGreaterEqual(w["end"], 2)
        self.assertEqual(self.talk("echo hi | nc far.org 80", [None, b"x"])[2]["end"], w["end"] - 1)
        long = "\u00e9".encode() * 2600
        self.assertEqual(self.talk("nc far.org 80 | wc -m", [long[:2001], long[2001:4001], long[4001:]])[0].split(), ["2600"])
        self.assertEqual((self.log[-1], "net" in self.BUSY), ("down", False))
        self.assertIn("no public address", self.talk("nc none.org 80", [])[0])
        self.assertIn("firewall", self.talk("nc 192.168.1.1 80", [])[0])
        self.assertIn("broken", self.talk("nc 1.2.3.4 80", [-6])[0])
        self.assertIn("binary", self.talk("nc 1.2.3.4 80", [b"\xff\xfe\xff\xfe"])[0])
        for bad in ("nc", "nc far.org", "nc far.org 0", "nc far.org x", "nc far.org 65536", "nc -l 80", "nc -N far.org"):
            self.assertIn("usage", self.run_(bad))
        self.talk("nc far.org 80 > /tmp/x", [b"one\n", None, b"two\n"])
        self.assertEqual(self.run_("cat /tmp/x").split(), ["one", "two"])
        self.assertNotIn("net", self.BUSY)

    def test_ping_a_name(self):
        self.assertIn("1.2.3.4: seq=1", self.talk("ping -c 1 far.org", [])[0])

    def test_cancel_gives_everything_back(self):
        self.answer, self.cancel = -2, 9
        self.assertIn("cancelled", self.run_("ping 10.84.0.1"))
        self.assertEqual((self.log[-1], "net" in self.BUSY), ("down", False))

    def test_without_the_part(self):
        def gone(*a):
            raise OSError("no network part")
        self.IP.time.net = gone
        self.assertIn("without the network part", self.run_("ping 10.84.0.1"))
        self.assertNotIn("net", self.BUSY)

    def test_not_paired(self):
        self.state = 2
        self.assertIn("sudo net pair", self.run_("ping 10.84.0.1"))
        self.assertNotIn("net", self.BUSY)

    def test_addresses(self):
        for s, a in (("10.84.0.1", (10, 84, 0, 1)), ("255.0.0.255", (255, 0, 0, 255)), ("256.1.1.1", None), ("1.2.3", None), ("1.2.3.", None), ("a.b.c.d", None), ("1.2.3.-4", None)):
            self.assertEqual(self.IP.address(s), a)
        for bad in ("ping -c", "ping -c 0x 1.1.1.1", "ping -x", "ping 1.1.1.1 2.2.2.2"):
            self.assertIn("usage", self.run_(bad))


class BridgeTests(unittest.TestCase):
    def test_forgets_connections_of_a_calculator_that_went(self):
        now, cleared = [100.0], []
        b = a84bridge.Bridge(type("S", (), {"frame": lambda s: None})(), None, clock=lambda: now[0], sleep=lambda s: None)
        b.world.flows, b.heard, b.world.clear = {1: 1}, 100.0, lambda: cleared.append(now[0])
        for now[0] in (130.0, 161.0):
            b.poll_once()
        self.assertEqual(cleared, [161.0])

    def test_carries_frames(self):
        sent, screen, now = [], [None], [100.0]
        b = a84bridge.Bridge(type("S", (), {"frame": lambda s: screen[0]})(), type("K", (), {"send_frames": lambda s, f: sent.extend(f)})(), clock=lambda: now[0], sleep=lambda s: None)
        b.pairs[NAME] = PC, KEY
        screen[0] = (a84link.T_NET, 1, a84link.HEAD.pack(a84link.HELLO, 0, b"calc-001", bytes(8), 1, 0, 0) + NAME)
        self.assertTrue(b.poll_once())
        mine = a84link.HEAD.unpack_from(A84NS.parse(sent.pop())[2])[3]
        ping = RouterTests.ping(self)
        f = a84link.HEAD.pack(a84link.DATA, 0, b"calc-001", mine, 2, 0, 0) + len(ping).to_bytes(2, "big") + ping
        screen[0] = (a84link.T_NET, 2, f + a84link.tag(KEY, b"u", f))
        self.assertTrue(b.poll_once())
        self.assertIn(ping[24:], sent.pop())
        self.assertTrue(b.poll_once())                      # the same picture again: nothing new, nothing sent
        self.assertEqual((sent, b.router.answered), ([], 1))
        now[0] += 10
        self.assertTrue(b.poll_once())                      # not confirmed: again
        self.assertEqual((len(sent), b.router.answered), (1, 1))

    def test_old_requests_stop_when_paired(self):
        b = a84bridge.Bridge(None, None, fetch=lambda url: self.fail("fetched"))
        b.pairs[NAME] = PC, KEY
        b.signed = True                                     # (the calculator that is plugged in is the paired one)
        N = a84bridge.A84NT
        for op in (N.OP_GET, N.OP_UPDATE, N.OP_UNINSTALL, N.OP_HTTP, N.OP_WEB):
            self.assertEqual(b.handle(op, b"x")[0], a84bridge.DENIED)
        self.assertEqual(b.handle(N.OP_PING, b"")[0], a84bridge.OK)

    def test_pair_command(self):
        with tempfile.TemporaryDirectory() as d:
            pairs = a84pair.Pairs(d)
            desk = a84pair.Desk(pairs, d, "pc")
            self.addCleanup(desk.close)
            for answer, kept in (("n", 0), ("y", 1)):
                out = []

                def calculator():
                    while not desk.now:
                        time.sleep(0.01)
                    p, k = desk.now, bytes(range(32))
                    pub = a84pair.x25519(k, b"\x09" + bytes(31)) + b"r" * 16
                    p.step(b"\1" + NAME + hashlib.sha256(pub).digest())
                    p.step(b"\3" + pub)
                    self.number = p.number
                t = threading.Thread(target=calculator)
                t.start()
                self.assertEqual(a84pair.ask(d, lambda q: answer, out.append), 1 - kept)
                t.join()
                self.assertIn(self.number, "".join(out))
                self.assertEqual(len(pairs), kept)
            f = os.path.join(d, "pairs.json")
            self.assertEqual((os.stat(f).st_mode & 0o777, os.stat(os.path.join(d, "ask")).st_mode & 0o777), (0o600, 0o600))
            again = a84pair.Pairs(d)
            self.assertEqual((again, again.me), (pairs, pairs.me))
            self.assertEqual(a84pair.ask(d, None, out.append, True), 0)
            self.assertEqual((pairs, a84pair.Pairs(d)), ({}, {}))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(a84pair.ask(d, None, out.append), 1)          # no bridge

    def test_no_place_for_the_socket(self):
        with tempfile.NamedTemporaryFile() as f:                # (a file where the folder should be)
            with self.assertLogs("arch84-bridge", "WARNING"):
                self.assertIsNone(a84pair.desk({}, f.name)())

    def test_only_a_few_tries(self):
        p = a84pair.Pairing(a84pair.Pairs())
        a = [p.step(b"\1" + NAME + bytes((i,)) * 32) is not None for i in range(6)]
        self.assertEqual(a, [True] * 3 + [False] * 3)

    def test_the_question_does_not_wait_for_ever(self):
        old, a84pair.MINUTES = a84pair.MINUTES, 0.01
        self.addCleanup(setattr, a84pair, "MINUTES", old)
        with tempfile.TemporaryDirectory() as d:
            pairs = a84pair.Pairs(d)
            desk = a84pair.Desk(pairs, d, "pc")
            self.addCleanup(desk.close)

            def calculator():
                while not desk.now:
                    time.sleep(0.005)
                desk.now.one, desk.now.key, desk.now.number = b"\1" + NAME + bytes(32), KEY, "123456"
            threading.Thread(target=calculator).start()
            self.assertEqual(a84pair.ask(d, lambda q: time.sleep(1) or "y", lambda x: None), 1)
            self.assertEqual(pairs, {})

    def test_the_installer_takes_every_file(self):
        # what the bridge imports only when it is asked for something was forgotten once (a84web, 2026-12-30)
        import re
        import install_bridge
        for f in install_bridge.FILES:
            if f.endswith(".py") and f != "evo_usb.py":
                with open(os.path.join(HERE, f)) as h:
                    for a, c in re.findall(r"^\s*(?:import|from) (a84\w+)(.*)$", h.read(), re.M) if f.startswith("tools/a84") else ():
                        self.assertIn("tools/" + a + ".py", install_bridge.FILES, f)


if __name__ == "__main__":
    unittest.main()
