# The bridge's operations over the signed link: the calculator's Python (A84NT, A84IP), its real C part with lwIP (native/netmod, compiled for the PC),
# the frames, the bridge's router and its service. Only the cable is pretended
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
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "tools"))
import a84bridge
import A84CD
import A84IP
import A84NT
import A84NU
import A84PC
import A84PN
import A84SS
import test_net

NET = os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
NAME, PC, KEY = b"calc-one", b"computer", bytes(range(32))
SSHD = next((os.path.realpath(p) for p in ("/usr/bin/sshd", "/usr/sbin/sshd") if os.path.exists(p)), None)
P, U, I = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int


class Api(ctypes.Structure):
    _fields_ = [("home", U), ("ms", ctypes.CFUNCTYPE(U, P)), ("random", ctypes.CFUNCTYPE(I, P, P, U)), ("sha", ctypes.CFUNCTYPE(I, P, P, U, P)),
                ("keys", ctypes.CFUNCTYPE(I, P, I, P)), ("ask", ctypes.CFUNCTYPE(I, P, I, P, P))]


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

        self.hosts, self.asked, self.says, self.own = {}, [], [], None

        def keys(_, what, p):
            who = ctypes.string_at(p, 8)
            if what == 256 + 3:
                self.hosts[who] = ctypes.string_at(p, 56)
            if what == 256 + 4:
                return self.hosts.pop(who, None) is not None
            if what == 512 + 3:
                self.own = ctypes.string_at(p, 56)
            if what >= 256:
                b = self.hosts.get(who) if what < 512 else self.own
                if b:
                    ctypes.memmove(p, b, 56)
                return bool(b)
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

        def question(_, what, code, who):
            # as arch84_keys.c: the fingerprint is at code, or the password goes there
            self.asked.append((what, ctypes.string_at(who), ctypes.string_at(code, 32) if what == 1 else None))
            answer = self.says.pop(0) if self.says else 0
            return give(code, answer + b"\0") if isinstance(answer, bytes) else answer
        self.api = Api(0, Api._fields_[1][1](lambda _: int(time.monotonic() * 1000) & 0xFFFFFFFF), Api._fields_[2][1](lambda _, to, n: give(to, rnd.randbytes(n))),
                       Api._fields_[3][1](lambda _, p, n, to: give(to, hashlib.sha256(ctypes.string_at(p, n)).digest())), Api._fields_[4][1](keys), Api._fields_[5][1](question))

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

    def sshd(self, *more, key="one", data=None):
        # a real sshd (as in test_ssh.py) for each connection to 93.184.215.14; its only password is "blue sky"
        d, me = self.dir.name, pwd.getpwuid(os.getuid()).pw_name
        so, conf, k = os.path.join(d, "pw.so"), os.path.join(d, "conf"), os.path.join(d, "host-" + key)
        if not os.path.exists(so):
            h = subprocess.run(["openssl", "passwd", "-6", "blue sky"], capture_output=True, text=True, check=True).stdout.strip()
            with open(so + ".c", "w") as f:
                f.write('#include <shadow.h>\nstruct spwd *getspnam(const char *n) { static struct spwd s = {.sp_pwdp = "%s", .sp_lstchg = 20000, .sp_max = -1, .sp_warn = -1, '
                        '.sp_inact = -1, .sp_expire = -1}; s.sp_namp = (char *)n; return &s; }\n' % h)
            subprocess.run([CC, "-shared", "-fPIC", "-o", so, so + ".c"], check=True)
        if not os.path.exists(k):
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "", "-f", k], check=True)
        # what runs there runs as whoever tests: in a folder of its own, or ssh-copy-id would write into the real ~/.ssh
        home, first = os.path.join(d, "home"), os.path.join(d, "first")
        os.makedirs(home, exist_ok=True)
        with open(first, "w") as f:
            f.write("#!/bin/sh\nexport HOME=%s\ncd $HOME || exit 99\nexec /bin/sh -c \"$SSH_ORIGINAL_COMMAND\"\n" % home)
        os.chmod(first, 0o755)
        more = [x for x in more if x[:5] == "Force"] + ["ForceCommand " + first] + [x for x in more if x[:5] != "Force"]       # (the first one counts)
        with open(conf, "w") as f:
            f.write("".join([x + "\n" for x in more if x[:6] == "UsePAM"]) + "HostKey %s\nUsePAM no\nPidFile none\nStrictModes no\nAuthorizedKeysFile %s/.ssh/authorized_keys\n" % (k, home) + "".join([x + "\n" for x in more]) + "PasswordAuthentication yes\n")

        class Socket(socket.socket):
            def connect_ex(s, to):
                self.assertEqual(to, ("93.184.215.14", 22))
                a, b = socket.socketpair()
                p = subprocess.Popen([SSHD, "-i", "-f", conf], env={**os.environ, "LD_PRELOAD": data or so}, stdin=b, stdout=b, stderr=subprocess.DEVNULL)
                self.addCleanup(p.wait)
                self.addCleanup(p.kill)
                b.close()
                os.dup2(a.fileno(), s.fileno())
                a.close()
                s.setblocking(False)
                return 0
        self.bridge.world.socket = Socket
        self.bridge.world.look = lambda *a: [(2, 1, 6, "", ("93.184.215.14", 0))]
        with open(k + ".pub") as f:
            return me, hashlib.sha256(base64.b64decode(f.read().split()[1])).digest()

    def ssh(self, line, stdin=None):
        out, err = [], []
        self.sh.out, self.sh.err = out.append, err.append
        self.sh.stdin = stdin
        r = A84SS.cmd_ssh(self.sh, line.split(" "))
        self.assertEqual((self.mod, "net" in A84CD.BUSY), (None, False))
        return r, "".join(out), "\n".join(err)

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_ssh(self):
        me, print_ = self.sshd()
        self.says = [1, b"blue sky"]
        self.assertEqual(self.ssh(me + "@git.example.org echo hello; echo oh >&2; exit 7"), (7, "hello\n", "oh"))
        who = b"git.example.org"
        self.assertEqual(self.asked, [(1, who, print_), (2, me.encode() + b"@" + who, None)])
        self.asked, self.says = [], [b"red", b"green", b"blue sky"]                     # it is known now, and two wrong passwords
        r = self.ssh(me + "@GIT.example.org seq 3000")
        self.assertEqual(r[:2], (0, "".join("%d\n" % i for i in range(1, 3001))))
        self.assertEqual((r[2].count("try again"), [a[0] for a in self.asked]), (2, [2, 2, 2]))
        self.says = [b"red"] * 4
        self.assertEqual(self.ssh(me + "@git.example.org true")[0::2], (255, "Permission denied, please try again.\n" * 2 + "ssh: " + me + ": Permission denied"))
        self.says = [b"blue sky"]
        self.assertEqual(self.ssh(me + "@git.example.org wc -c", ["ab\n" * 1500]), (0, "4500\n", ""))
        self.says = [b"blue sky"]
        self.assertEqual(self.ssh(me + "@git.example.org " + "x" * 600)[2], "ssh: the command is too long")
        self.says = []                                          # CLEAR
        self.assertEqual(self.ssh(me + "@git.example.org true"), (255, "", "ssh: no password"))

    def live(self, *steps):
        # a shell: (what must be on the screen at the end of the last line, what is typed then) ... -> the number, all lines
        import A84UI
        alpha, norm, sec = [{v: k for k, v in d.items()} for d in (A84UI.ALPHA, A84UI.NORM, A84UI.SEC)]
        codes = lambda t: [k for c in t for k in ((105,) if c == "\n" else (45,) if c == "\3" else (norm[c],) if c in norm else (31, alpha[c]) if c in alpha else
                                                  (21, sec[c]) if c in sec else (31, 21, alpha[c.lower()]))]
        term, steps, keys, all = A84UI.TiTerm(None), list(steps), [], []

        class Ti:
            up = False
            disp_clr = lambda s: setattr(self, "strip", None)       # (the whole screen: also the frame at the bottom)

            def get_key(s, w):
                s.up = not s.up
                if not keys and steps and (term.lines[-1:] or [""])[-1].endswith(steps[0][0]) | shown[0].endswith(steps[0][0]):
                    keys.extend(codes(steps.pop(0)[1]))
                    shown[0] = "?"
                return keys.pop(0) if keys and s.up else 0
        shown = [""]
        term.ti, term.paint = Ti(), lambda rows: setattr(term, "stale", False)
        term.draw = lambda prompt, ed: shown.__setitem__(0, prompt)
        echo = term.echo
        term.echo = lambda t: (all.append(t), echo(t))
        term.stale = False
        self.sh.term, term.cols, self.sh._sink, self.last = term, 31, None, term
        try:
            r = self.ssh(pwd.getpwuid(os.getuid()).pw_name + "@git.example.org")
        finally:
            self.sh.term = self.t
        self.assertEqual((steps, keys), ([], []))
        self.assertIsInstance(term.ti, Ti)
        return r, all

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_a_key_of_our_own(self):
        me, _ = self.sshd()
        out, err = [], []
        self.sh.out, self.sh.err = out.append, err.append
        self.assertEqual((A84SS.cmd_keygen(self.sh, ["-y"]), A84SS.cmd_copy_id(self.sh, ["h"]), self.own), (1, 1, None))
        self.assertIn("no key yet", err[0])
        self.assertEqual((A84SS.cmd_keygen(self.sh, []), self.asked), (0, []))
        line = out[0]
        with open(os.path.join(self.dir.name, "mine.pub"), "w") as f:
            f.write(line)
        self.assertIn("(ED25519)", subprocess.run(["ssh-keygen", "-lf", f.name], capture_output=True, text=True, check=True).stdout)
        self.assertEqual(self.sh.vfs.read(self.sh.k.env["HOME"] + "/.ssh/id_ed25519.pub"), line)
        self.assertNotIn(base64.b64encode(self.own[8:40]).decode()[:40], "".join(out))
        who = me.encode() + b"@git.example.org"
        self.says = [1, b"blue sky"]                    # a new server, and the password: not the key, which it cannot know
        self.sh.stdin = None
        self.assertEqual(A84SS.cmd_copy_id(self.sh, [me + "@git.example.org"]), 0)
        self.assertEqual([a[0] for a in self.asked], [1, 2])
        with open(os.path.join(self.dir.name, "home", ".ssh", "authorized_keys")) as f:
            self.assertEqual(f.read(), line)
        self.asked, self.says = [], [1]
        self.assertEqual(self.ssh(me + "@git.example.org echo in; cat"), (0, "in\n", ""))
        self.assertEqual(self.asked, [(4, who, None)])                                  # it is asked each time
        self.sshd("PasswordAuthentication no", "KbdInteractiveAuthentication no")       # nothing but keys, as GitHub
        self.asked, self.says = [], [1]
        self.assertEqual((self.ssh(me + "@git.example.org echo in"), len(self.asked)), ((0, "in\n", ""), 1))
        self.asked, self.says = [], [0]
        self.assertEqual((self.ssh(me + "@git.example.org echo in")[2], len(self.asked)), ("ssh: " + me + ": Permission denied", 1))
        self.sshd()
        self.asked, self.says = [], [0, b"blue sky"]                                    # not with the key: with the password
        self.assertEqual((self.ssh(me + "@git.example.org echo in"), [a[0] for a in self.asked]), ((0, "in\n", ""), [4, 2]))
        old = self.own
        self.asked, self.says = [], [0, 1]
        self.assertEqual((A84SS.cmd_keygen(self.sh, []), self.own == old, A84SS.cmd_keygen(self.sh, []), self.own == old), (1, True, 0, False))
        self.assertEqual([a[0] for a in self.asked], [5, 5])
        self.asked, self.says = [], [1, b"blue sky"]                                    # one that it does not know: then the password
        self.assertEqual((self.ssh(me + "@git.example.org echo in"), [a[0] for a in self.asked]), ((0, "in\n", ""), [4, 2]))
        self.sshd("PasswordAuthentication no")
        self.asked, self.says = [], [1]
        self.assertEqual((self.ssh(me + "@git.example.org true"), len(self.asked)), ((255, "", "ssh: " + me + ": Permission denied"), 1))

    def test_the_sum_of_a_file(self):
        for n in 0, 1, 111, 112, 499, 500, 501, 5000:
            text = "".join([chr(33 + i * 7 % 90) for i in range(n)]) + "\u00e9\n"
            for data in text, [text[:n // 2], text[n // 2:]]:
                self.assertEqual((A84PN.digest(data, 0), A84PN.digest(data, 1)), (hashlib.sha512(text.encode()).digest(), hashlib.sha256(text.encode()).digest()))
        for bad in (2, 0), (1, 65), (3, 0), (0, 2), (0,):                              # nothing begun, or nonsense
            self.assertEqual(time.net(A84PN.NET_SUM, bytearray(bad) + bytearray(64 if len(bad) > 1 and bad[0] else 0)), -4)
        time.net(A84PN.NET_SUM, bytearray(2))
        self.assertEqual(time.net(A84PN.NET_SUM, bytearray(b"\2" + bytes(62))), -4)      # no room for it
        A84PN.unload()
        self.assertIsNone(self.mod)

    @unittest.skipUnless(shutil.which("ssh-keygen"), "needs ssh-keygen")
    def test_packages_are_checked_here(self):
        # with a computer that checks nothing: the calculator refuses by itself
        import a84release
        with open(os.path.join(HERE, "repo", "arch84.pub")) as f:
            self.assertEqual(base64.b64decode(f.read().split()[1])[-32:], A84PN.KEY)
        self.assertFalse(os.path.exists(os.path.join(HERE, "repo", "arch84-testing.pub")), "A84PN has to know this key too, but for the testing mirror only")
        keys = []
        for name in "key", "other":
            p = os.path.join(self.dir.name, name)
            if not os.path.exists(p):
                subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", p], check=True)
            keys.append(p)
        with open(keys[0] + ".pub") as f:
            key = base64.b64decode(f.read().split()[1])[-32:]
        head, real = A84PN.SIGHEAD.replace(A84PN.KEY, key), A84PN.KEY
        A84PN.KEY, A84PN.SIGHEAD, old = key, head, A84PN.SIGHEAD
        self.addCleanup(lambda: (setattr(A84PN, "KEY", real), setattr(A84PN, "SIGHEAD", old)))
        self.bridge.check_index = self.bridge.check_package = lambda *a: None

        def body(url):
            if url not in self.files:
                raise urllib.error.HTTPError(url, 404, "", None, None)
            return self.files[url]
        self.bridge.fetch_body = body
        url = A84PN.MIRROR + "/"
        vfs = self.sh.vfs
        with open(os.path.join(HERE, "repo", "pkgs", "cowsay-1.1.ar84"), "rb") as f:
            good = f.read()
        row = "cowsay\t1.1\tcowsay-1.1.ar84\t%d\t%s\t\t\t100\tcowsay\ta cow\t" % (len(good.decode()), A84PN.checksum(good.decode()))
        index = ("ARCH84-REPO 2\n" + row + hashlib.sha256(good).hexdigest() + "\n").encode()

        def put(text, sig=None):
            self.files[url + "index2"] = text
            self.files[url + "index2.sig"] = a84release.sign(text, keys[0]) if sig is None else sig
            self.bridge.cache.clear()

        def refresh():
            r = A84PC.refresh(self.sh)
            self.assertFalse(vfs.isfile(A84PN.REMOTEDB + ".new"))
            self.assertIsNone(self.mod)                             # (its memory is free again)
            return r
        no = (None, "Arch84 did not sign this package index")
        for text, sig in ((index.replace(b"a cow", b"a cat"), a84release.sign(index, keys[0])), (index, a84release.sign(index, keys[1])), (index, b""),
                          (index, a84release.sign(index, keys[0])[:-60]), (index, b"\xc3\xa9!"), (index, a84release.sign(index, keys[0]).replace(b"U1NIU0lH", b"U1NIU0lI"))):
            put(text, sig)
            self.assertEqual(refresh(), no)
            self.assertFalse(vfs.isfile(A84PN.REMOTEDB))
        with open(os.path.join(self.dir.name, "f"), "wb") as f:     # the right key, for something else
            f.write(index)
        subprocess.run(["ssh-keygen", "-q", "-Y", "sign", "-f", keys[0], "-n", "git", f.name], check=True, capture_output=True)
        with open(f.name + ".sig", "rb") as f:
            put(index, f.read())
        self.assertEqual(refresh(), no)
        put(index)
        del self.files[url + "index2.sig"]
        self.assertIn("404", refresh()[1])
        put(index)
        self.files[url + "index"] = b"ARCH84-REPO 1\n"
        del self.files[url + "index2"]                              # not around it with the old list, which nobody signs
        self.assertIn("404", refresh()[1])
        self.assertFalse(vfs.isfile(A84PN.REMOTEDB))

        put(index)
        self.assertEqual(refresh(), (1, None))
        self.assertEqual(vfs.read(A84PN.REMOTEDB).encode(), index)
        self.assertEqual(refresh(), (1, None))                      # (304)
        more = index + row.replace("cowsay", "cowsax").encode() + b"\n"
        put(more)                                                   # only what changed comes, and the whole is checked
        self.assertEqual(refresh(), (2, None))
        put(more.replace(b"a cow", b"a cat"), a84release.sign(more, keys[0]))
        self.assertEqual(refresh(), no)
        self.assertEqual(vfs.read(A84PN.REMOTEDB).encode(), more)   # what was here stays

        vfs.write(A84PN.REMOTEDB, index.decode().replace("a cow", "a cat"))
        put(index.replace(b"a cow", b"a cat"), a84release.sign(index, keys[0]))
        self.assertEqual(refresh(), no)                             # what lies here from before is not trusted because the computer says so (304)
        put(more)
        self.assertEqual(refresh(), (2, None))

        self.files[url + "cowsay-1.1.ar84"] = good
        self.assertEqual(vfs.read(A84PN.fetch(self.sh, "cowsay-1.1.ar84")).encode(), good)
        self.assertIsNone(self.mod)
        i = good.index(b"cow")                                      # the same length and the same sum of the old kind, but another program
        bad = good[:i] + bytes((good[i] + 1, good[i + 1] - 2, good[i + 2] + 1)) + good[i + 3:]
        self.assertEqual(A84PN.checksum(bad.decode()), A84PN.checksum(good.decode()))
        self.files[url + "cowsay-1.1.ar84"] = bad
        self.files[url + "cowsax-1.1.ar84"] = good                  # and one without a SHA-256 in the list
        self.bridge.cache.clear()
        for name in "cowsay-1.1.ar84", "cowsax-1.1.ar84":
            with self.assertRaisesRegex(A84PN.PkgError, "not the package that Arch84 signed"):
                A84PN.fetch(self.sh, name)
            self.assertFalse(vfs.isfile(A84PN.REPO + "/" + name))

        def full(*a):
            raise MemoryError                                       # cannot be checked for now: then not at all
        old, A84PN.digest = A84PN.digest, full
        self.addCleanup(setattr, A84PN, "digest", old)
        self.files[url + "cowsay-1.1.ar84"] = good
        self.bridge.cache.clear()
        self.assertRaises(MemoryError, A84PN.fetch, self.sh, "cowsay-1.1.ar84")
        self.assertFalse(vfs.isfile(A84PN.REPO + "/cowsay-1.1.ar84"))
        A84PN.digest = lambda *a: None                              # an Arch84 without the network part: as before, and it says so
        said = []
        self.sh.err = said.append
        self.assertEqual((refresh(), len(said)), ((2, None), 1))

    @unittest.skipUnless(shutil.which("ssh-keygen"), "needs ssh-keygen")
    def test_updates_are_checked_here(self):
        import a84nrelease, a84release
        import A84SF
        import test_update as T
        k = [os.path.join(self.dir.name, n) for n in ("upkey", "upother")]
        for p in k:
            if not os.path.exists(p):
                subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", p], check=True)
        with open(k[0] + ".pub") as f:
            key = base64.b64decode(f.read().split()[1])[-32:]
        self.addCleanup(lambda *a: (setattr(A84PN, "KEY", a[0]), setattr(A84PN, "SIGHEAD", a[1])), A84PN.KEY, A84PN.SIGHEAD)
        A84PN.KEY, A84PN.SIGHEAD = key, A84PN.SIGHEAD.replace(A84PN.KEY, key)
        self.bridge.check_index = self.bridge.check_package = self.bridge.check_part = lambda *a: None

        def body(url):
            if url not in self.files:
                raise urllib.error.HTTPError(url, 404, "", None, None)
            return self.files[url]
        self.bridge.fetch_body = body
        old = A84SF.TI
        self.addCleanup(lambda: setattr(A84SF, "TI", old))
        make = lambda when, seed: T.InFlashTests.parts(None, when, seed)
        opt = {"MPI" + c: b"APK1" + c.encode() * 200 for c in "CHNK"}
        build, said = "1700000002.bbbbbbb", []
        self.sh.err = said.append
        self.sh.vfs.mkdir("/var/lib/pacman") if not self.sh.vfs.isdir("/var/lib/pacman") else None

        def site(new, signer=k[0]):
            with tempfile.TemporaryDirectory() as d:
                a84nrelease.write(d, new, key=signer, opt=opt)
                return {A84PN.MIRROR[:-5] + "/sys/" + build + "/" + os.path.relpath(os.path.join(p, f), d): open(os.path.join(p, f), "rb").read() for p, _, fs in os.walk(d) for f in fs}

        def go(files, running=None):
            self.files.clear()
            self.files.update(files)
            self.bridge.cache.clear()
            p = T.InFlashTests.Parts()
            p.d.update(running or make(1700000001, 1))
            A84SF.TI = type("TI", (), {"part": staticmethod(p.part), "archive_free": staticmethod(lambda: p.free),
                                       "adler": staticmethod(lambda a, b, data: (lambda x: (x & 65535, x >> 16))(zlib.adler32(bytes(data), b << 16 | a)))})
            del said[:]
            r = A84SF.install(self.sh, build)
            self.assertIsNone(self.mod)
            self.assertEqual(A84SF.waiting(), r == 0)
            return r, "".join(said), p
        at = lambda name: next(f for f in good if f.endswith("/" + name))
        good = site(make(1700000002, 2))
        r, err, p = go(good)
        self.assertEqual((r, err), (0, ""))
        self.assertEqual({n[3]: bytes(b) for n, b in p.d.items() if n[1] == "Q"}, {n[3]: b for n, b in dict(make(1700000002, 2), **opt).items()})
        self.assertIn("did not sign this list", go(site(make(1700000002, 2), k[1]))[1])             # somebody else's key
        for name in "parts.sig", "opt/parts.sig", "net/parts.sig":
            self.assertIn("404", go({f: b for f, b in good.items() if f != at(build + "/" + name)})[1])
        for name in "parts", "opt/parts", "net/parts":
            f = at(build + "/" + name)
            self.assertIn("did not sign this list", go(dict(good, **{f: good[f].replace(b" ", b"  ", 1)}))[1])
        self.assertIn("another version", go(site(make(1600000000, 5)))[1])                          # an old one, rightly signed, as the new one
        for name in "MPIM", "MPIP", "MPIX", "MPIN", "MPIC":     # the same length and the same sum, but not what was signed
            b = bytearray(good[at(name)])
            i = next(i for i in range(100, len(b) - 20) if b[i] < 255 and b[i + 1] > 1 and b[i + 2] < 255)
            b[i], b[i + 1], b[i + 2] = b[i] + 1, b[i + 1] - 2, b[i + 2] + 1
            self.assertEqual(zlib.adler32(b), zlib.adler32(good[at(name)]))
            r, err, p = go(dict(good, **{at(name): bytes(b)}))
            self.assertEqual((r, "did not sign it" in err), (1, True), name)
            self.assertEqual(p.d["MQI" + name[3]][:1], b"\xff")                                    # it never had a beginning
            # an optional one for the version that runs: gone, and not taken for one meanwhile
            if name == "MPIC":
                p.d.pop("MPIC", None)
                self.assertEqual(A84SF.change(self.sh, build, ["cas"]), 1)
                self.assertNotIn("MPIC", p.d)
                self.files[at(name)] = good[at(name)]
                self.bridge.cache.clear()
                self.assertEqual((A84SF.change(self.sh, build, ["cas"]), bytes(p.d["MPIC"])), (0, opt["MPIC"]))
                self.assertIsNone(self.mod)

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_a_server_that_asks_itself(self):
        # as servers with PAM do. PAM is a made-up one here (nobody's real password is asked): first the password, then a code
        so = os.path.join(self.dir.name, "pam.so")
        with open(so + ".c", "w") as f:
            f.write("""#include <stdlib.h>
#include <string.h>
struct msg { int style; const char *text; }; struct resp { char *text; int code; };
struct conv { int (*f)(int, const struct msg **, struct resp **, void *); void *arg; };
static struct conv C; static const char *who;
int pam_start(const char *s, const char *u, const struct conv *c, void **h) { C = *c; who = strdup(u); *h = &C; return 0; }
int pam_set_item(void *h, int i, const void *p) { if (i == 5) C = *(const struct conv *)p; return 0; }
int pam_get_item(const void *h, int i, const void **p) { *p = i == 2 ? who : 0; return 0; }
static int ask(const char *t, const char *want) { struct msg m = {1, t}; const struct msg *p = &m; struct resp *r = 0;
    return C.f(1, &p, &r, C.arg) || !r || !r->text || strcmp(r->text, want); }
int pam_authenticate(void *h, int f) { return ask("Password: ", "blue sky") || ask("Verification code: ", "1234") ? 7 : 0; }
int pam_acct_mgmt(void *h, int f) { return 0; } int pam_setcred(void *h, int f) { return 0; } int pam_end(void *h, int s) { return 0; }
int pam_open_session(void *h, int f) { return 0; } int pam_close_session(void *h, int f) { return 0; } int pam_chauthtok(void *h, int f) { return 7; }
const char *pam_strerror(void *h, int e) { return "no"; } char **pam_getenvlist(void *h) { return calloc(1, sizeof(char *)); } int pam_putenv(void *h, const char *s) { return 0; }
""")
        subprocess.run([CC, "-shared", "-fPIC", "-w", "-o", so, so + ".c"], check=True)
        me, _ = self.sshd("UsePAM yes", "KbdInteractiveAuthentication yes", "PasswordAuthentication no", "PubkeyAuthentication no", data=so)
        who = me.encode() + b"@git.example.org"
        self.says = [1, b"blue sky", b"1234"]
        self.assertEqual(self.ssh(me + "@git.example.org echo in"), (0, "in\n", ""))
        self.assertEqual([a[:2] for a in self.asked], [(1, b"git.example.org"), (2, who + b"\nPassword: "), (2, who + b"\nVerification code: ")])
        self.asked, self.says = [], [b"red", b"blue sky", b"1234"]
        self.assertEqual((self.ssh(me + "@git.example.org echo in")[:2], len(self.asked)), ((0, "in\n"), 3))
        self.asked, self.says = [], [b"red"] * 9
        self.assertEqual((self.ssh(me + "@git.example.org echo in")[0], len(self.asked)), (255, 3))

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_a_shell(self):
        rc = os.path.join(self.dir.name, "sh")          # (not the shell of whoever runs this test, with its own files)
        with open(rc, "w") as f:
            f.write("#!/bin/sh\nPS1='there> ' ENV= exec /bin/sh -i\n")
        os.chmod(rc, 0o755)
        self.sshd("ForceCommand " + rc)
        self.says = [1, b"blue sky"]
        r, all = self.live(("there> ", "echo a$((6*7))b\n"), ("there> ", "echo Long line that is wider than 31 $((40+2))\n"), ("there> ", "echo 1122  33; tty >&2; stty size\n"),
                           ("there> ", "sleep 30\n"), ("sleep 30", "\3"), ("there> ", "read x; echo got $x\n"), ("got $x", "typed\n"),
                           ("there> ", "sleep 2; echo late\n"), ("late", "true\n"), ("there> ", "exit 5\n"))
        self.assertNotIn("reset", self.last.__dict__)
        self.assertEqual((r[0], r[2]), (5, ""))
        for line in "there> echo a$((6*7))b", "a42b", "Long line that is wider than 31 42", "1122 33", "typed", "got typed", "late":
            self.assertEqual(all.count(line), 1, (line, all))
        self.assertEqual(len([x for x in all if x.startswith("/dev/pts/")]), 1, all)
        self.assertIn("9 31", all)
        # what comes while nobody types is on the screen without a key: "3" can only be typed after it was seen
        self.says = [b"blue sky"]
        r, all = self.live(("there> ", "sleep 2; printf 'now? '; read x; exit $x\n"), ("now? ", "3\n"))
        self.assertEqual(r[0], 3)
        self.says = [b"blue sky"]
        r, all = self.live(("there> ", "~.\n"))
        self.assertEqual((r[0], r[2]), (255, "ssh: disconnected"))
        self.says = [b"blue sky"]
        r, all = self.live(("there> ", "stty -echo; printf 'Password: '; read p; stty echo; echo; echo $p | rev\n"), ("Password: ", "abc\n"), ("there> ", "exit\n"))
        self.assertEqual((r[0], "cba" in all, [x for x in all if "abc" in x]), (0, True, []))

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_another_key_than_the_last_time(self):
        me, print_ = self.sshd()
        self.assertEqual(self.ssh(me + "@h.example.org true")[2], "ssh: Host key verification failed.")
        self.assertEqual((len(self.asked), self.hosts), (1, {}))                        # a no: not kept, and no password asked
        self.says = [1, b"blue sky"]
        self.assertEqual(self.ssh(me + "@h.example.org true")[0], 0)
        self.sshd(key="two")
        self.asked, self.says = [], [1, b"blue sky"]
        r = self.ssh(me + "@h.example.org true")
        self.assertEqual((r[0], self.asked), (255, []))
        self.assertIn("HAS CHANGED", r[2])
        forget = lambda *a: A84SS.cmd_keygen(self.sh, a)
        err = []
        self.sh.err, self.says = err.append, []                 # CLEAR: it stays
        self.assertEqual((forget("-R", "h.example.org"), forget("-R", "x.example.org"), forget("-R", "[h.example.org]:23"), len(self.hosts)), (1, 1, 1, 1))
        self.assertEqual((err, self.asked), (["ssh-keygen: not forgotten", "ssh-keygen: x.example.org is not known", "ssh-keygen: h.example.org is not known"],
                                             [(3, b"h.example.org", None)]))
        self.says = [1]
        self.assertEqual((forget("-R", "H.example.org"), self.hosts, self.mod), (None, {}, None))
        self.asked, self.says = [], [1, b"blue sky"]
        self.assertEqual((self.ssh(me + "@h.example.org true")[0], self.asked[0][0]), (0, 1))

    @unittest.skipUnless(SSHD, "needs sshd")
    def test_python_cannot_touch_the_connection(self):
        me, _ = self.sshd()
        net = A84IP.Net(self.sh)
        self.addCleanup(net.close)
        net.connect()
        t = A84IP.Talk(net, (93, 184, 215, 14), 22)
        self.assertEqual(A84SS.door(A84SS.SSH_BEGIN, bytes((t.i, 0, 22)) + b"h\0me\0"), 0)
        self.assertEqual((time.net(A84IP.NET_WRITE, bytearray((t.i, 0, 0, 0, 65))), time.net(A84IP.NET_READ, bytearray((t.i, 0, 0, 0)))), (-4, -4))
        for bad in b"h\0me\0", b"H\0me\0", b"h\0\0", b"h@x\0me\0", b"h" * 63 + b"\0me\0", b"h\0me":        # (one at a time; and names that are none)
            self.assertEqual(A84SS.door(A84SS.SSH_BEGIN, bytes((t.i, 0, 22)) + bad), -4)
        t.close()
        self.assertEqual(A84SS.door(A84SS.SSH_TURN), -4)


if __name__ == "__main__":
    unittest.main()
