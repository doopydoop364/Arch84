# The frames of the calculator's own network: its end (native/netmod/link.c, compiled for the PC) and the bridge's (tools/a84link.py) with a bad cable between them
import ctypes
import os
import random
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import a84bridge
import a84link
import A84NS

NET = os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
ROOM = 2880
BAD = -4


@unittest.skipUnless(CC, "needs a C compiler")
class Cable(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        so = os.path.join(cls.dir.name, "link.so")
        stub = os.path.join(cls.dir.name, "stub.c")
        with open(stub, "w") as f:
            f.write("#include <stdint.h>\nint (*g)(int, void *, uint32_t); void (*d)(int); void (*t)(void *, uint32_t);\n"
                    "int link_get(int i, uint8_t *to, uint32_t r) { return g(i, to, r); }\nvoid link_done(int n) { d(n); }\nvoid link_take(uint8_t *p, uint32_t n) { t(p, n); }\n")
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-Wall", "-Wextra", "-Werror", "-I", NET, "-o", so, stub, os.path.join(NET, "link.c")], check=True)
        cls.c = ctypes.CDLL(so)
        cls.keep = []
        for name, kind, f in (("g", ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32), lambda i, to, r: cls.now.get(i, to, r)),
                              ("d", ctypes.CFUNCTYPE(None, ctypes.c_int), lambda n: cls.now.done(n)),
                              ("t", ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_uint32), lambda p, n: cls.now.came.append(ctypes.string_at(p, n)))):
            cb = kind(f)
            cls.keep.append(cb)
            ctypes.c_void_p.in_dll(cls.c, name).value = ctypes.cast(cb, ctypes.c_void_p).value

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        type(self).now = self
        self.out, self.came, self.went, self.ms = [], [], [], 1000
        self.buf = ctypes.create_string_buffer(ROOM)
        self.c.link_up(b"calc-001")
        self.link = a84link.Link(A84NS.build, self.went.append, lambda n: b"bridge-1"[:n])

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
        for bad in (f[:5] + b"\xff\xff" + f[7:], f[:5] + b"\0\3" + f[7:], b"\xa8\x04" + f[2:], f[:7] + b"\2" + f[8:]):
            self.assertEqual(self.hear(bad), BAD)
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
        self.link = a84link.Link(A84NS.build, self.went.append, lambda n: b"bridge-2")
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
            while b and self.link.theirs and self.link.seen and self.link.mine and len(self.link.packets) < 20 and len(self.went):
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
        self.answer = 23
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
            return self.answer if a[0] == 6 else 0 if a[0] != 3 or len(self.log) % 2 else 60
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

    def test_addresses(self):
        for s, a in (("10.84.0.1", (10, 84, 0, 1)), ("255.0.0.255", (255, 0, 0, 255)), ("256.1.1.1", None), ("1.2.3", None), ("1.2.3.", None), ("a.b.c.d", None), ("1.2.3.-4", None)):
            self.assertEqual(self.IP.address(s), a)
        self.assertIn("names do not work", self.run_("ping example.org"))
        for bad in ("ping -c", "ping -c 0x 1.1.1.1", "ping -x", "ping 1.1.1.1 2.2.2.2"):
            self.assertIn("usage", self.run_(bad))


class BridgeTests(unittest.TestCase):
    def test_carries_frames(self):
        sent, screen, now = [], [None], [100.0]
        b = a84bridge.Bridge(type("S", (), {"frame": lambda s: screen[0]})(), type("K", (), {"send_frames": lambda s, f: sent.extend(f)})(), clock=lambda: now[0], sleep=lambda s: None)
        hello = a84link.HEAD.pack(1, 0, b"calc-001", bytes(8), 1, 0, 0)
        screen[0] = (a84link.T_NET, 1, hello)
        self.assertTrue(b.poll_once())
        mine = a84link.HEAD.unpack_from(A84NS.parse(sent.pop())[2])[3]
        ping = RouterTests.ping(self)
        screen[0] = (a84link.T_NET, 2, a84link.HEAD.pack(1, 0, b"calc-001", mine, 2, 0, 0) + len(ping).to_bytes(2, "big") + ping)
        self.assertTrue(b.poll_once())
        self.assertIn(ping[24:], sent.pop())
        self.assertTrue(b.poll_once())                      # the same picture again: nothing new, nothing sent
        self.assertEqual((sent, b.router.answered), ([], 1))
        now[0] += 10
        self.assertTrue(b.poll_once())                      # not confirmed: again
        self.assertEqual((len(sent), b.router.answered), (1, 1))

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
