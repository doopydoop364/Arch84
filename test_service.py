# The bridge's operations over the signed link: the calculator's Python (A84NT, A84IP), its real C part with lwIP (native/netmod, compiled for the PC),
# the frames, the bridge's router and its service. Only the cable is pretended
import ctypes
import glob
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
import A84CD
import A84IP
import A84NT
import A84NU
import test_net

NET = os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
NAME, PC, KEY = b"calc-one", b"computer", bytes(range(32))
P, U, I = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int


class Api(ctypes.Structure):
    _fields_ = [("home", U), ("ms", ctypes.CFUNCTYPE(U, P)), ("random", ctypes.CFUNCTYPE(I, P, P, U)), ("sha", ctypes.CFUNCTYPE(I, P, P, U, P)),
                ("keys", ctypes.CFUNCTYPE(I, P, I, P)), ("ask", ctypes.CFUNCTYPE(I, P, P, P))]


@unittest.skipUnless(CC, "needs a C compiler")
class ServiceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.dir.cleanup)
        cls.so = os.path.join(cls.dir.name, "mod.so")
        own = [f for f in glob.glob(os.path.join(NET, "*.c")) if os.path.basename(f) != "lib.c"]
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-w", "-fvisibility=hidden", "-I", NET, "-I", os.path.join(NET, "lwip", "include"), "-o", cls.so, *own,
                        *glob.glob(os.path.join(NET, "monocypher", "*.c")), *glob.glob(os.path.join(NET, "lwip", "core", "*.c")), *glob.glob(os.path.join(NET, "lwip", "core", "*", "*.c"))], check=True)
        cls.many = 0

    def load(self):
        # its data are new each time, as on the calculator
        ServiceTests.many += 1
        so = shutil.copy(self.so, os.path.join(self.dir.name, "mod%d.so" % self.many))
        f = ctypes.CDLL(so).mod_main
        f.argtypes = [P, I, P, U]
        return f

    def setUp(self):
        self.strip, self.queue, self.mine, self.loads, self.mod = None, [], {PC: PC + KEY + b"pc".ljust(16, b"\0")}, 0, None
        self.lose, rnd = 0.0, random.Random(4)

        def keys(_, what, p):
            who = ctypes.string_at(p, 8)
            if what < 2:
                ctypes.memmove(p + 56, NAME, 8)
                return bool(self.mine) or what
            all = list(self.mine.values())
            b = self.mine.get(who) if what == 2 else all[what - 5] if 0 <= what - 5 < len(all) else None
            if b:
                ctypes.memmove(p, b, 56)
            return bool(b)

        def give(to, b):
            ctypes.memmove(to, b, len(b))
            return 1
        self.api = Api(0, Api._fields_[1][1](lambda _: int(time.monotonic() * 1000) & 0xFFFFFFFF), Api._fields_[2][1](lambda _, to, n: give(to, rnd.randbytes(n))),
                       Api._fields_[3][1](lambda _, p, n, to: give(to, hashlib.sha256(ctypes.string_at(p, n)).digest())), Api._fields_[4][1](keys), Api._fields_[5][1](lambda *a: 0))

        def net(*a):
            if not a:
                self.mod = None
                return None
            if self.mod is None:
                self.mod = self.load()
                self.loads += 1
            return self.mod(ctypes.byref(self.api), a[0], (ctypes.c_char * len(a[1])).from_buffer(a[1]), len(a[1]))

        def usb_frame(b):
            if not self.queue:
                time.sleep(0.0005)
                return 0
            f = self.queue.pop(0)
            b[:len(f)] = f
            return len(f)

        def bar(b):
            if rnd.random() >= self.lose:
                self.strip = A84NT.parse(bytes(b[:11 + (b[5] << 8 | b[6])]))
            return True

        def put(on, name, value):
            old = getattr(on, name, self)
            setattr(on, name, value)
            self.addCleanup(lambda: delattr(on, name) if old is self else setattr(on, name, old))
        put(time, "net", net)
        TI = type("TI", (), {"usb_frame": staticmethod(usb_frame), "bar": staticmethod(bar)})
        put(A84NT, "TI", TI)
        put(A84IP, "TI", TI)
        put(A84NU, "show", lambda *a: setattr(self, "strip", None))
        self.sh, self.t = test_net.T.mk()
        self.key = 0
        put(self.t, "ti", type("K", (), {"get_key": lambda s, w: self.key})())
        self.sh.term = self.t
        self.bridge = a84bridge.Bridge(type("S", (), {"frame": lambda s: self.strip})(), type("K", (), {"send_frames": lambda s, f: self.queue.extend(x for x in f if rnd.random() >= self.lose)})(),
                                       fetch=lambda url: self.files[url], sleep=lambda s: None)
        self.bridge.pairs[NAME] = PC, KEY
        self.bridge.check_index = self.bridge.check_package = lambda *a: None
        self.files, self.stop = {}, threading.Event()
        t = threading.Thread(target=self.loop, daemon=True)
        t.start()
        self.addCleanup(t.join, 5)
        self.addCleanup(self.stop.set)
        self.errors = []
        self.addCleanup(lambda: self.assertEqual(self.errors, []))

    def loop(self):
        while not self.stop.is_set():
            try:
                self.bridge.poll_once()
            except Exception as e:
                self.errors.append(repr(e))
            time.sleep(0.001)

    def get(self, data):
        self.files["https://doopydoop364.github.io/x"] = data
        self.bridge.cache.clear()
        out = []
        A84NT.request(self.sh, A84NT.OP_GET, b"https://doopydoop364.github.io/x", out.append)
        return b"".join(out)

    def test_every_size(self):
        self.assertTrue(A84IP.paired())
        words = " ".join(random.Random(1).choice(("the", "calculator", "asks", "its", "computer")) for i in range(9000)).encode()
        for data in (b"", b"x", bytes(1199), bytes(1200), random.Random(2).randbytes(7000), words):
            self.assertEqual(self.get(data), b"\0" + data)
        self.assertEqual((self.mod, "net" in A84CD.BUSY), (None, False))

    def test_a_bad_cable(self):
        self.lose = 0.15
        data = random.Random(3).randbytes(5000)
        self.assertEqual(self.get(data), b"\0" + data)

    def test_the_commands(self):
        run = lambda line: test_net.T.run(self.sh, self.t, line)
        self.files["https://doopydoop364.github.io/t"] = "caf\u00e9\nline\n".encode()
        self.assertIn("caf\u00e9\nline", run("curl https://doopydoop364.github.io/t"))
        self.bridge.fetch_body = self.bridge.http_get
        self.assertIn("not allowed", run("curl https://evil.example/t"))
        self.assertIn("pong", run("ping"))
        self.assertIn("arch84-bridge", run("net"))
        self.assertNotIn("net", A84CD.BUSY)

    def test_held(self):
        # one command, several requests: one connection
        self.assertTrue(A84NT.hold(self.sh))
        self.assertFalse(A84NT.hold(self.sh))
        try:
            for i in range(5):
                data = random.Random(i).randbytes(3000 * i)
                self.assertEqual(self.get(data), b"\0" + data)
            self.assertEqual((self.loads, "net" in A84CD.BUSY), (2, True))      # (one to see whether it is paired)
            self.bridge.world.clear()                       # the bridge has forgotten it
            time.sleep(0.05)
            with self.assertRaises(A84NT.NetError):
                self.get(b"x")
            self.assertEqual((self.get(b"y"), self.loads), (b"\0y", 4))
            A84CD.HELD[0][1].used -= 41000                  # and would have by now
            self.assertEqual((self.get(b"z"), self.loads), (b"\0z", 5))
            self.assertEqual(A84NT.call(self.sh, A84NT.OP_PING)[0], 0)
            self.assertEqual(self.loads, 5)
        finally:
            A84NT.release()
        self.assertEqual((self.mod, "net" in A84CD.BUSY, A84CD.HELD), (None, False, []))

    def test_held_by_somebody_else(self):
        A84CD.HELD.append([None, None])
        self.addCleanup(A84CD.HELD.clear)
        self.assertEqual(self.get(b"x"), b"\0x")
        self.assertEqual((A84CD.HELD, self.mod), ([[None, None]], None))

    def test_a_long_request(self):
        out = random.Random(5).randbytes(9000)
        self.assertEqual(A84NT.call(self.sh, A84NT.OP_ECHO, out), (0, out))

    def drawn(self):
        # the old way, pretended: what is sent there
        said = []
        old, A84NT.ask = A84NT.ask, lambda sh, *a: said.append(a[0])
        self.addCleanup(setattr, A84NT, "ask", old)
        A84CD.UNSIGNED[:] = None, None
        self.addCleanup(A84CD.NOTES.clear)
        self.addCleanup(lambda: A84CD.UNSIGNED.__setitem__(slice(None), (None, None)))
        return said

    def test_goes_round_the_firewall(self):
        # a calculator that signs: what is drawn there is no request of Arch84
        old = lambda: self.bridge.handle(A84NT.OP_GET, b"https://doopydoop364.github.io/x")[0]
        self.files["https://doopydoop364.github.io/x"] = b"x"
        self.assertEqual(old(), a84bridge.OK)                       # (another one, that is not paired)
        self.assertEqual(self.get(b"x"), b"\0x")
        self.assertEqual(old(), a84bridge.DENIED)
        self.assertEqual(A84CD.NOTES, [])
        self.bridge.pairs.forget()
        self.assertEqual(old(), a84bridge.OK)

    def test_another_computer(self):
        # paired, but not with this one: the old way, and a word about it, now and then
        self.bridge.pairs.forget()
        said = self.drawn()
        for i in range(3):
            A84NT.request(self.sh, A84NT.OP_PING, b"", said.append)
        self.assertEqual((said, len(A84CD.NOTES), self.loads), ([A84NT.OP_PING] * 3, 1, 6))
        self.assertIn("sudo net pair", A84CD.NOTES[0])
        A84CD.UNSIGNED[1] -= 3700000
        A84NT.request(self.sh, A84NT.OP_PING, b"", said.append)
        self.assertEqual((len(A84CD.NOTES), "net" in A84CD.BUSY, self.mod), (2, False, None))

    def test_an_old_bridge(self):
        # it does not know these frames: that is tried again only after some minutes
        said = self.drawn()
        self.stop.set()
        until = A84IP.Net.until
        self.addCleanup(setattr, A84IP.Net, "until", until)
        A84IP.Net.until = lambda n, what, number, ready, seconds: until(n, what, number, ready, 0.1)
        A84NT.request(self.sh, A84NT.OP_PING, b"", said.append)
        self.assertEqual(self.loads, 2)
        A84NT.request(self.sh, A84NT.OP_PING, b"", said.append)
        self.assertEqual((said, self.loads), ([A84NT.OP_PING] * 2, 3))

    def test_not_paired_goes_the_old_way(self):
        self.mine.clear()
        self.assertIs(A84IP.paired(), False)
        said = self.drawn()
        A84NT.request(self.sh, A84NT.OP_PING, b"", said.append)
        self.assertEqual((said, len(A84CD.NOTES)), ([A84NT.OP_PING], 1))
        del time.net                                                # an Arch84 that cannot pair: no advice
        A84CD.UNSIGNED[1] = None
        A84NT.request(self.sh, A84NT.OP_PING, b"", said.append)
        self.assertEqual((said, len(A84CD.NOTES)), ([A84NT.OP_PING] * 2, 1))
        time.net = None                                             # (what the cleanup takes away)

    def test_update_begins_when_the_calculator_has_the_answer(self):
        went = []

        class Updater:
            rel = None

            def prepare(self, args):
                self.rel = args
                return "ok"

            def go(self):
                went.append(test.mod)
                self.rel = None
        test = self
        self.bridge.updater = Updater()
        self.assertEqual(A84NT.call(self.sh, A84NT.OP_UPDATE, b"stable x"), (0, b"ok"))
        t0 = time.time()
        while not went and time.time() - t0 < 5:
            time.sleep(0.01)
        self.assertEqual(len(went), 1)
        # given up before the answer was complete: nothing happens
        class Stop(Exception):
            pass

        def sink(b):
            raise Stop
        with self.assertRaises(Stop):
            A84NT.request(self.sh, A84NT.OP_UPDATE, b"stable x", sink)
        self.strip = None
        self.assertEqual(A84NT.call(self.sh, A84NT.OP_ECHO, b"y"), (0, b"y"))      # (a new session: the bridge forgets the old connection)
        self.assertEqual((len(went), self.bridge.updater.rel), (1, None))

    def test_cancel(self):
        self.bridge.fetch_body = lambda url: time.sleep(1) or b"x"
        threading.Timer(0.5, setattr, (self, "key", A84NT.CANCEL)).start()
        with self.assertRaises(A84NT.NetError) as e:
            self.get(b"x")
        self.assertEqual(str(e.exception), "cancelled")
        self.key = 0
        self.assertEqual((self.mod, "net" in A84CD.BUSY), (None, False))
        self.assertEqual(A84NT.call(self.sh, A84NT.OP_ECHO, b"new"), (0, b"new"))

    def test_rubbish_for_the_service(self):
        import socket
        for b in (b"", b"\0\0\0\0", b"\xff\xff\xff\xffx", b"\0\0\0\5ab"):
            a, z = socket.socketpair()
            with a:
                a.sendall(b)
                a.shutdown(socket.SHUT_WR)
                self.bridge.serve(z)
                self.assertEqual(a.recv(10), b"")
        self.assertEqual(self.bridge.done, [])


if __name__ == "__main__":
    unittest.main()
