"""Network bridge tests. The calculator side (A84NT/A84NC) and the real bridge code
(tools/a84bridge.py) run against a simulated calculator: its screen frame is what the bridge
reads, its key queue is what the bridge types into. Downloads come from a local web server.
No hardware needed. Run: python3 test_net.py"""
import collections
import gzip
import http.server
import os
import shutil
import subprocess
import io
import contextlib
import random
import sys
import tempfile
import threading
import time
import unittest
import zlib
from unittest import mock

sys.path.insert(0, ".")
sys.path.insert(0, "tools")
import a84bridge
import a84screen
import csc
import test_arch84 as T
import A84NT
from A84NT import T_DATA


# ---------------------------------------------------------------- the simulated calculator
class SimTi:
    """get_key(0) as the calculator gives it: a key is down for one call, then released."""
    def __init__(self, drop=0.0, seed=1):
        self.q = collections.deque()
        self.pending_release = False
        self.rng = random.Random(seed)
        self.drop = drop
        self.lock = threading.Lock()
        self.presses = 0

    def push(self, code):
        with self.lock:
            self.presses += 1
            if self.drop and self.rng.random() < self.drop:
                return                      # a lost key press
            self.q.append(code)

    def get_key(self, wait):
        if self.pending_release:
            self.pending_release = False
            return 0
        with self.lock:
            if self.q:
                self.pending_release = True
                return self.q.popleft()
        time.sleep(0.0004)
        return 0


class SimTerm(T.CaptureTerm):
    def __init__(self, ti):
        T.CaptureTerm.__init__(self)
        self.ti = ti
        self.rows = None
        self.frames = 0

    # what A84NS.show does with the real terminal and its display; the frame counts when it is complete
    td = property(lambda self: self)
    prev = property(lambda self: [], lambda self, v: self.end_frame())

    def set_stale(self, v):
        if self.new:
            self.show_rows(self.new)
            self.new = []
    stale = property(None, set_stale)
    new = ()

    def reset(self):
        self.new = []

    def set_color(self, r, g, b):
        pass

    def draw_text(self, x, y, text):
        assert (x, y) == (0, len(self.new) * 18 + 20)
        self.new.append(text)

    def show_rows(self, rows):
        self.rows = list(rows)
        self.frames += 1

    def end_frame(self):
        self.rows = None


class SimScreen:
    def __init__(self, term):
        self.term = term

    def frame(self):
        rows = self.term.rows
        if rows is None:
            return None
        syms = []
        for r in rows[1:]:
            for ch in r[1:]:
                i = A84NT.ALPHA.find(ch)
                syms.append(i)
        if len(syms) < 12 or -1 in syms[:12]:
            return None
        n = (A84NT.from_symbols(syms[:12])[5] << 8) | A84NT.from_symbols(syms[:12])[6]
        need = ((11 + n) * 8 + 4) // 5
        if need > len(syms) or -1 in syms[:need]:
            return None
        return A84NT.parse(A84NT.from_symbols(syms[:need]))


class SimKeys:
    def __init__(self, ti):
        self.ti = ti
        self.sent = 0

    def send(self, symbols):
        for s in symbols:
            self.sent += 1
            self.ti.push(A84NT.KEYS[s])
        t0 = time.time()                       # real USB paces the keys: return once they are consumed
        while self.ti.q and time.time() - t0 < 30:
            time.sleep(0.0005)


class Server:
    def __init__(self, files):
        self.files = files
        outer = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/redir":
                    self.send_response(302)
                    self.send_header("Location", "http://evil.example/x")
                    self.end_headers()
                    return
                body = outer.files.get(self.path)
                if body is None:
                    self.send_response(404)
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self.httpd = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.base = "http://127.0.0.1:%d" % self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Rig:
    """A calculator shell + a bridge thread watching its screen and typing into its keys."""
    def __init__(self, files=None, hosts=("127.0.0.1",), drop=0.0, clock=None, bridge=True):
        self.server = Server(files or {})
        self.ti = SimTi(drop)
        self.sh, _ = T.mk()
        self.t = SimTerm(self.ti)
        self.sh.term = self.t
        self.keys = SimKeys(self.ti)
        kw = {"clock": clock} if clock else {}
        self.bridge = a84bridge.Bridge(SimScreen(self.t), self.keys, hosts,
                                       sleep=lambda s: time.sleep(s / 60.0), settle=0.03, **kw)
        self.stop = threading.Event()
        self.thread = None
        if bridge:
            self.thread = threading.Thread(target=self.loop, daemon=True)
            self.thread.start()

    def loop(self):
        while not self.stop.is_set():
            try:
                self.bridge.poll_once()
            except Exception as e:
                print("bridge error", repr(e))
            time.sleep(0.005)

    def run(self, line):
        return T.run(self.sh, self.t, line)

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(3)
        self.server.close()


# ---------------------------------------------------------------- codec and screen
class CodecTests(unittest.TestCase):
    def test_frames_roundtrip_and_damage_is_detected(self):
        f = A84NT.build(A84NT.T_REQ, 123456, b"hello world")
        self.assertEqual(A84NT.parse(f), (A84NT.T_REQ, 123456, b"hello world"))
        bad = bytearray(f)
        bad[9] ^= 1
        self.assertIsNone(A84NT.parse(bytes(bad)))
        self.assertIsNone(A84NT.parse(f[:-1]))
        self.assertIsNone(A84NT.parse(b"\x00" + f[1:]))

    def test_symbols_roundtrip_for_every_length(self):
        for n in range(0, 40):
            data = bytes((i * 91 + n) % 256 for i in range(n))
            syms = A84NT.to_symbols(data)
            self.assertTrue(all(0 <= s < 32 for s in syms))
            self.assertEqual(A84NT.from_symbols(syms)[:n], data)

    def test_the_largest_request_fits_the_screen(self):
        payload = bytes(range(A84NT.MAXPAYLOAD))
        rows = A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 1, payload))
        self.assertEqual(len(rows), A84NT.ROWS)
        for r in rows:
            self.assertEqual(len(r), A84NT.COLS + 1)           # a blank first cell + 30 symbols
            self.assertEqual(r[0], " ")
        self.assertEqual(A84NT.parse(A84NT.from_symbols(
            [A84NT.ALPHA.index(c) for r in rows for c in r[1:]])), (A84NT.T_REQ, 1, payload))

    def test_the_symbol_keys_are_safe(self):
        self.assertEqual(len(set(A84NT.KEYS)), 32)
        for bad in (105, 45, 21, 31, 22, 23, 32):              # Enter CLEAR 2nd alpha mode del + the keepalive key
            self.assertNotIn(bad, A84NT.KEYS)
        for k in A84NT.KEYS:
            self.assertIn(k, csc.GK2CSC)                        # and every one can be injected

    def test_utf8_split(self):
        s = "a\u20acb".encode()
        self.assertEqual(A84NT.utf8_split(s[:2]), (b"a", b"\xe2"))
        self.assertEqual(A84NT.utf8_split(s[:3]), (b"a", b"\xe2\x82"))
        self.assertEqual(A84NT.utf8_split(s[:4]), (s[:4], b""))
        self.assertEqual(A84NT.utf8_split(b""), (b"", b""))


def render(rows):
    """Draw text rows (a frame) into a 320x240 RGB565 screenshot with the learned glyph shapes."""
    t = a84screen.templates()
    shape = {sym: bytes.fromhex(h) for h, sym in t.items()}
    img = bytearray(320 * 240 * 2)
    for r, text in enumerate(rows):
        for c, ch in enumerate(text):
            i = A84NT.ALPHA.find(ch)
            if i < 0:
                continue
            bits = shape[i]
            for k, b in enumerate(bits):
                if b:
                    y = a84screen.CANVAS_Y + r * 18 + 1 + k // 10
                    x = c * 10 + k % 10
                    o = (y * 320 + x) * 2
                    img[o] = 0xFF
                    img[o + 1] = 0xFF
    return bytes(img)


class ScreenTests(unittest.TestCase):
    def test_the_learned_glyphs_read_the_real_calculator_screenshot(self):
        rgb = gzip.open("tools/fixtures/glyphs.rgb.gz").read()       # a screenshot from a TI-84 Evo
        self.assertEqual(a84screen.read_symbols(rgb, rows=[0]), list(range(30)))
        self.assertEqual(a84screen.read_symbols(rgb, rows=[1]), list(range(2, 32)))

    def test_every_symbol_has_its_own_shape(self):
        self.assertEqual(len(set(a84screen.templates().values())), 32)

    def test_a_frame_survives_being_drawn_and_read_back(self):
        payload = bytes((i * 7) % 256 for i in range(150))
        rows = ["NET test CLEAR=quit"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 424242, payload))
        self.assertEqual(a84screen.read_frame(render(rows)), (A84NT.T_REQ, 424242, payload))

    def test_a_blank_or_foreign_screen_is_no_frame(self):
        self.assertIsNone(a84screen.read_frame(bytes(320 * 240 * 2)))
        rows = ["hello"] + ["0123456789ABCDEFGHJKLMNPQRSTUV"] * 10
        self.assertIsNone(a84screen.read_frame(render(rows)))      # symbols, but not a frame

    def test_a_half_drawn_frame_is_not_misread(self):
        rows = ["NET x"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 7, bytes(range(100))))
        rows[3] = " " * 31                                          # a row missing
        self.assertIsNone(a84screen.read_frame(render(rows)))


# ---------------------------------------------------------------- the bridge
class BridgeUnitTests(unittest.TestCase):
    def mk(self, **kw):
        t = SimTerm(SimTi())
        return a84bridge.Bridge(SimScreen(t), SimKeys(t.ti), **kw)

    def test_small_answers_are_one_chunk_and_compressible_ones_shrink(self):
        p = a84bridge.chunk_payloads(b"\x00pong")
        self.assertEqual(len(p), 1)
        self.assertEqual(p[0][:5], bytes((0, 0, 0, 0, 5)))
        big = b"abcabcabc" * 100
        p = a84bridge.chunk_payloads(big, 300)
        self.assertEqual(len(p), 3)                                   # 300 raw bytes per chunk
        self.assertEqual(p[0][2], 1)                                  # compressed
        self.assertLess(len(p[0]), 100)
        self.assertEqual(a84bridge.chunk_payloads(b"")[0], bytes(5))

    def test_chunks_that_refer_to_earlier_ones(self):
        import random
        from A84CZ import lz_decompress
        rnd = random.Random(5)
        for t in range(150):
            n = rnd.choice((0, 1, 2, 3, 299, 300, 301, 1500, 4000))
            data = bytes(rnd.choice((0, 7, 65, 66, 255) if t % 3 else range(256)) for _ in range(n))
            if t % 5 == 0:
                data = (b"the same words again and again " * 200)[:n]
            size = rnd.choice((20, 60, 150, 300))
            got = b""
            for p in a84bridge.chunk_payloads(data, size, history=A84NT.HISTORY):
                self.assertLessEqual(len(p), 5 + size)
                n = (p[3] << 8) | p[4]
                if p[2]:
                    out = bytearray(got[-A84NT.HISTORY:]) + bytearray(n)
                    lz_decompress(p, n, 5, None, out, len(out) - n)
                    got += out[len(out) - n:]
                else:
                    got += p[5:]
            self.assertEqual(got, data)

    def test_a_lost_key_costs_one_chunk_and_not_the_batch(self):
        text = "".join(chr(33 + (i * i * 7) % 90) for i in range(2600)).encode()
        rig = Rig({"/f": text})
        try:
            n = [0]
            push = rig.ti.push

            def lossy(code):
                n[0] += 1
                if n[0] != 700:             # one key in the second or third chunk
                    push(code)
            rig.ti.push = lossy
            rig.run("wget -q " + rig.server.base + "/f")
            self.assertEqual(rig.sh.vfs.read("/home/evo/f").encode(), text)
            lossless = 0
            for p in a84bridge.chunk_payloads(b"\0" + text, history=A84NT.HISTORY):
                lossless += 8 + len(A84NT.frame_symbols(3, 1, p))
            self.assertEqual(rig.bridge.lost, 1)
            self.assertLess(n[0], lossless + 700)       # (the lost one and the ends of a few rounds)
        finally:
            rig.close()

    def test_a_frame_that_is_just_being_drawn_is_not_the_end(self):
        b = a84bridge.Bridge(None, None, sleep=lambda s: None)

        class Half:
            seen = [None, None, (A84NT.T_STATUS, 7, b"\0\1\0\0\1"), None, None, None, None]

            def frame(self):
                return self.seen.pop(0)
        b.screen = Half()
        self.assertEqual(b.look(7)[1], 7)
        self.assertIsNone(b.look(7))

    def test_a_transfer_that_was_cut_off_is_ended(self):
        import types
        sent = []

        def read(timeout):
            raise TimeoutError
        dev = types.SimpleNamespace(write=lambda p, timeout: sent.append(p), read=read)
        e = types.SimpleNamespace(connect=lambda: dev, release=lambda d: sent.append("closed"), KermitSession=lambda: None,
                                  make_packet=lambda n, t, d, session: (n, t))
        with mock.patch.dict(sys.modules, {"evo_usb": e}):
            a84bridge.unstick()
        self.assertEqual(sent, [(0, "E"), "closed"])

    def test_a_busy_calculator_does_not_end_the_transfer(self):
        import types
        import unittest.mock as mock

        def busy(codes, delay=0):
            raise RuntimeError(self.text)
        with mock.patch.dict(sys.modules, {"evo_usb": types.SimpleNamespace(send_scancodes=busy)}), mock.patch.object(a84bridge.time, "sleep"):
            self.text = "scancode 11: error at F packet: BZ (Error: CALCULATOR_BUSY)"
            a84bridge.RealKeys().send([1, 2])
            self.text = "serial read timed out on /dev/x"
            a84bridge.RealKeys().send([1, 2])
            self.text = "scancode 11: error at F packet: NA"
            self.assertRaises(RuntimeError, a84bridge.RealKeys().send, [1, 2])

    def test_a_download_in_smaller_pieces_from_the_middle(self):
        data = open(A84NT.__file__, "rb").read()[:3000]
        a = a84bridge.chunk_payloads(data, 300, history=1000)[:3]
        b = a84bridge.chunk_payloads(data, 150, 3, 900, 1000)
        self.assertEqual([p[1] for p in a + b], list(range(3 + 14)))
        self.assertEqual(a84bridge.raw_length(a + b), 3000)

    def test_the_calculators_decoder_reads_the_bridges_chunks(self):
        from A84CZ import lz_decompress
        data = bytes(random.Random(3).randrange(256) for _ in range(40)) + b"hello hello hello hello " * 12
        out = b""
        for p in a84bridge.chunk_payloads(data):
            raw = lz_decompress(p, (p[3] << 8) | p[4], 5) if p[2] == 1 else p[5:]
            out += raw
        self.assertEqual(out, data)

    def test_operations(self):
        b = self.mk(fetch=lambda url: b"body of " + url.encode(), hosts=("doopydoop364.github.io",))
        self.assertEqual(b.handle(A84NT.OP_PING, b"")[:6], b"\x00pong ")
        self.assertEqual(b.handle(A84NT.OP_ECHO, b"abc"), b"\x00abc")
        self.assertIn(b"arch84-bridge", b.handle(A84NT.OP_STAT, b""))
        self.assertEqual(b.handle(A84NT.OP_GET, b"https://doopydoop364.github.io/x"), b"\x00body of https://doopydoop364.github.io/x")
        self.assertEqual(b.handle(99, b"")[0], a84bridge.UNKNOWN_OP)
        self.assertEqual(b.handle(A84NT.OP_GET, b"\xff\xfe")[0], a84bridge.BAD_REQUEST)

    def test_time_answer_has_epoch_and_offset(self):
        b = self.mk(clock=lambda: 1760000000.0)
        f = b.handle(A84NT.OP_TIME, b"")[1:].decode().split(" ")
        self.assertEqual(int(f[0]), 1760000000)
        int(f[1])

    def test_only_allowed_https_hosts(self):
        b = self.mk()
        for url in ("https://evil.example/a", "ftp://doopydoop364.github.io/a", "file:///etc/passwd"):
            r = b.handle(A84NT.OP_GET, url.encode())
            self.assertEqual(r[0], a84bridge.DENIED, url)

    def test_the_cache_serves_repeat_requests_without_refetching(self):
        calls = []

        def fetch(url):
            calls.append(url)
            return b"q" * 100
        b = self.mk(fetch=fetch, hosts=("h.example",))
        b.handle(A84NT.OP_GET, b"https://h.example/f")
        b.handle(A84NT.OP_GET, b"https://h.example/f")
        self.assertEqual(len(calls), 1)

    def test_a_request_is_served_once(self):
        b = self.mk()
        t = b.screen.term
        t.show_rows(["NET"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 77, bytes((A84NT.OP_ECHO,)) + b"x")))
        self.assertIsNone(b.screen.frame() and None)
        # nobody types the answer in this unit test: delivery gives up after its retries, but the
        # request is marked handled either way
        b.sleep = lambda s: None
        b.settle = 0
        t.end_frame()
        self.assertFalse(b.poll_once())                            # the screen shows no request
        t.show_rows(["NET"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 77, bytes((A84NT.OP_ECHO,)) + b"x")))
        b.deliver = lambda seq, resp, history, quick=False: True
        self.assertTrue(b.poll_once())
        self.assertFalse(b.poll_once())                            # same seq: not served again


# ---------------------------------------------------------------- the whole path
class FastNet:
    pass


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.rig = Rig({"/small": b"hello from the web\n",
                        "/big": ("0123456789" * 80 + "\u00e9" * 600 + "end\n").encode("utf-8"),
                        "/utf": ("\u20ac" * 700).encode("utf-8")})
        self.base = self.rig.server.base

    def tearDown(self):
        self.rig.close()

    def test_ping(self):
        out = self.rig.run("ping")
        self.assertIn("bridge: pong 2.0", out)
        self.assertIn("ms", out)

    def test_net_status(self):
        out = self.rig.run("net")
        self.assertIn("bridge: up", out)
        self.assertIn("hosts 127.0.0.1", out)

    def test_curl_prints_the_page(self):
        self.assertEqual(self.rig.run("curl " + self.base + "/small"), "hello from the web\n")

    def test_wget_saves_a_file_and_uses_the_url_name(self):
        out = self.rig.run("wget " + self.base + "/small")
        self.assertIn("saved /home/evo/small (19 bytes)", out)
        self.assertEqual(self.rig.run("cat small"), "hello from the web\n")
        self.rig.run("wget -q -O copy.txt " + self.base + "/small")
        self.assertEqual(self.rig.run("cat copy.txt"), "hello from the web\n")

    def test_a_body_of_several_chunks_arrives_whole(self):
        body = self.rig.server.files["/big"].decode("utf-8")
        self.rig.run("wget -q -O big " + self.base + "/big")
        from A84FS import dtext
        self.assertEqual(dtext(self.rig.sh.vfs._file("/home/evo/big").data), body)

    def test_multibyte_characters_are_never_split_between_chunks(self):
        body = self.rig.server.files["/utf"].decode("utf-8")
        self.rig.run("wget -q -O utf " + self.base + "/utf")
        from A84FS import dtext
        self.assertEqual(dtext(self.rig.sh.vfs._file("/home/evo/utf").data), body)

    def test_http_errors_and_denied_hosts_are_reported(self):
        self.assertIn("http error: 404", self.rig.run("curl " + self.base + "/missing"))
        self.assertIn("denied: host not allowed: example.org", self.rig.run("curl http://example.org/"))

    def test_a_failed_download_leaves_no_file(self):
        self.rig.run("wget " + self.base + "/missing")
        self.assertNotIn("missing", self.rig.run("ls"))

    def test_a_redirect_to_another_host_is_refused(self):
        self.assertIn("denied", self.rig.run("curl " + self.base + "/redir"))

    def test_ntpdate_sets_the_clock(self):
        self.rig.bridge.clock = lambda: 1760000000.0
        out = self.rig.run("ntpdate")
        self.assertRegex(out, r"(Wed|Thu) Oct\s+(8|9) \d\d:\d\d:\d\d 2025")

    def test_usage_errors(self):
        self.assertIn("usage", self.rig.run("wget"))
        self.assertIn("usage", self.rig.run("curl"))
        self.assertIn("usage", self.rig.run("ping -c x"))
        self.assertIn("usage", self.rig.run("wget ftp://x/y"))
        self.assertIn("usage", self.rig.run("net x"))
        self.assertIn("usage", self.rig.run("ntpdate x"))

    def test_the_screen_is_handed_back_to_the_terminal(self):
        self.rig.run("ping")
        self.assertIsNone(self.rig.t.rows)                 # end_frame was called

    def test_requests_are_served_one_after_another(self):
        for i in range(3):
            self.assertIn("pong", self.rig.run("ping"))
        for _ in range(100):
            if self.rig.bridge.served == 3:
                break
            time.sleep(0.02)
        t0 = time.time()
        while self.rig.bridge.served < 3 and time.time() - t0 < 5:      # (the calculator is done before the bridge knows)
            time.sleep(0.01)
        self.assertEqual(self.rig.bridge.served, 3)


class PublishTests(unittest.TestCase):
    def test_testing_gets_the_packages_too(self):
        # its list was forgotten once: without the fingerprints that came later nothing could be installed there
        import a84release, a84update, mkrepo
        with tempfile.TemporaryDirectory() as d:
            j = lambda *p: os.path.join(d, *p)
            run = lambda *a: subprocess.run(a, check=True, capture_output=True)
            for who in "key", "test":
                run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", j(who))
            run("git", "init", "-q", "--bare", "-b", "main", j("origin"))
            run("git", "clone", "-q", j("origin"), j("site"))
            for k, v in ("user.name", "t"), ("user.email", "t@example.org"), ("commit.gpgsign", "false"):
                run("git", "-C", j("site"), "config", k, v)
            for p, text in (("pkgs-testing/index2", "old\n"), ("pkgs-testing/old-1.0.ar84", "old"), ("sys/rows", "arch84\t1\tb1\t9\tnative\n"), ("sys/rows-testing", "arch84\t2\tb2\t9\tnative-testing\n")):
                os.makedirs(os.path.dirname(j("site", "arch84", p)), exist_ok=True)
                with open(j("site", "arch84", p), "w") as f:
                    f.write(text)
            run("git", "-C", j("site"), "add", "-A")
            run("git", "-C", j("site"), "commit", "-q", "-m", "x")
            run("git", "-C", j("site"), "push", "-q", "-u", "origin", "main")
            os.mkdir(j("out"))
            for p, text in ("index2", "ARCH84-REPO 2\n"), ("new-1.0.ar84", "new"):
                with open(j("out", p), "w") as f:
                    f.write(text)
            with mock.patch.object(a84release, "KEY", j("key")), contextlib.redirect_stdout(io.StringIO()):
                mkrepo.publish(j("out"), j("site"))
                mkrepo.publish(j("out"), j("site"))         # (nothing new: no commit)
                self.assertEqual(run("git", "-C", j("origin"), "rev-list", "--count", "main").stdout, b"2\n")
                for name, row in ("pkgs", "b1"), ("pkgs-testing", "b2"):
                    self.assertEqual(sorted(os.listdir(j("site", "arch84", name))), ["index2", "index2.sig", "new-1.0.ar84"])
                    with open(j("site", "arch84", name, "index2"), "rb") as f, open(j("site", "arch84", name, "index2.sig"), "rb") as g:
                        text = f.read()
                        a84update.verify(text, g.read(), j("key.pub"))
                    self.assertEqual([r.split(b"\t")[2] for r in text.splitlines()[1:]], [row.encode()])
                rel = type("R", (), {"channel": "native-testing"})
                a84release.KEY = j("test")                  # the key for testing: the list for everyone stays as it is
                mkrepo.publish(j("out"), j("site"), release=(rel, "arch84\t3\tb3\t9\tnative-testing", []))
            self.assertEqual(run("git", "-C", j("site"), "show", "--name-only", "--format=", "HEAD").stdout.split(), [b"arch84/pkgs-testing/index2", b"arch84/pkgs-testing/index2.sig", b"arch84/sys/rows-testing"])


class PackageTests(unittest.TestCase):
    """pacman -Sy / -S against a mirror: the repository is built by tools/mkrepo.py from repo/src."""
    @classmethod
    def setUpClass(cls):
        import mkrepo
        cls.tmp = tempfile.TemporaryDirectory()
        import io
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            mkrepo.build_all(os.path.join("repo", "src"), cls.tmp.name)
        cls.files = {}
        for f in os.listdir(cls.tmp.name):
            cls.files["/pkgs/" + f] = open(os.path.join(cls.tmp.name, f), "rb").read()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.rig = Rig(dict(self.files))
        self.rig.sh.vfs.mkdir("/etc/pacman.d")
        self.rig.sh.vfs.write("/etc/pacman.d/mirror", self.rig.server.base + "/pkgs\n")

    def tearDown(self):
        self.rig.close()

    def test_sy_downloads_the_index_and_ss_lists_it(self):
        out = self.rig.run("pacman -Sy")
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo/pkgs/index"), encoding="utf-8") as f:
            n = len(f.read().splitlines()) - 1          # (the first line is the header)
        self.assertIn("downloaded the package index (%d packages)" % n, out)
        self.assertIn("synchronized %d packages" % n, out)
        out = self.rig.run("pacman -Ss cow")
        self.assertIn("cowsay 1.1", out)
        self.assertIn("cowfortune 1.1", out)
        self.assertIn("Repository  : net", self.rig.run("pacman -Si cowsay"))

    def test_s_installs_a_package_and_its_dependencies_from_the_mirror(self):
        self.rig.run("pacman -Sy")
        out = self.rig.run("pacman -S cowfortune")
        self.assertIn("installed cowsay 1.1", out)
        self.assertIn("installed fortune 1.2", out)
        self.assertIn("installed cowfortune 1.1", out)
        self.assertEqual(self.rig.run("pacman -Qm"), "cowfortune 1.1\ncowsay 1.1\nfortune 1.2\n")
        out = self.rig.run("cowfortune")
        self.assertRegex(out, r"^ _+\n[</] \S")             # what fortune said, in the balloon
        self.assertIn("(oo)", out)
        self.assertIn("-w |", out)

    def test_each_package_works(self):
        self.rig.run("pacman -Sy")
        self.rig.run("pacman -S hello ascii")
        self.assertIn("Hello from the Arch84 repository!", self.rig.run("hello"))
        out = self.rig.run("ascii")
        self.assertIn("(95 printable characters)", out)
        self.assertEqual(self.rig.run("pacman -S fortune"), "installed fortune 1.2 (2 files)\n")
        self.assertEqual(self.rig.run("fortune 1"), "The best RAM is the RAM you did not need.\n")
        said = set(self.rig.run("fortune; echo $?") for _ in range(30))
        self.assertGreater(len(said), 3)
        self.assertTrue(all(x.endswith(".\n0\n") for x in said), said)
        self.rig.run("pacman -S cowsay")
        self.assertEqual(self.rig.run("cowsay moo moo").split("\n")[:3], [" _________", "< moo moo >", " ---------"])
        self.assertEqual(self.rig.run("fortune 2 | cowsay").split("\n")[1:4],
                         ["/ A calculator is just a   \\", "| very small, very patient |", "\\ computer.                /"])

    def test_the_download_is_not_kept_after_installing_and_a_reinstall_downloads_it_again(self):
        self.rig.run("pacman -Sy")
        self.rig.run("pacman -S hello")
        self.assertEqual(self.rig.run("ls /var/cache/pacman/pkg"), "")        # the mirror has it again
        self.rig.run("pacman -R hello")
        self.assertEqual(self.rig.run("pacman -S hello"), "installed hello 1.0 (1 files)\n")
        self.assertEqual(self.rig.run("ls /var/cache/pacman/pkg"), "")

    def test_a_corrupted_download_is_refused(self):
        self.rig.run("pacman -Sy")
        good = self.rig.server.files["/pkgs/hello-1.0.ar84"]
        self.rig.server.files["/pkgs/hello-1.0.ar84"] = good.replace(b"Hello", b"Jello")
        out = self.rig.run("pacman -S hello")
        self.assertIn("corrupted download", out)
        self.assertNotIn("hello-1.0.ar84", self.rig.run("ls /var/cache/pacman/pkg"))
        self.assertEqual(self.rig.run("pacman -Qm"), "")

    def test_a_missing_package_file_is_a_clear_error(self):
        self.rig.run("pacman -Sy")
        del self.rig.server.files["/pkgs/ascii-1.0.ar84"]
        self.rig.bridge.cache.clear()
        out = self.rig.run("pacman -S ascii")
        self.assertIn("cannot download ascii-1.0.ar84", out)
        self.assertIn("http error: 404", out)

    def test_unknown_package_and_an_index_that_is_not_one(self):
        self.rig.run("pacman -Sy")
        self.assertIn("target not found: nothing", self.rig.run("pacman -S nothing"))
        self.rig.server.files["/pkgs/index2"] = b"<html>not an index</html>\n"
        self.rig.bridge.cache.clear()
        self.assertIn("not a package index", self.rig.run("pacman -Sy"))

    def test_an_unchanged_index_is_not_sent_again(self):
        self.rig.run("pacman -Sy")
        sent = []
        real = self.rig.bridge.deliver
        self.rig.bridge.deliver = lambda seq, resp, *a: sent.append(len(resp)) or real(seq, resp, *a)
        self.assertIn("downloaded the package index", self.rig.run("pacman -Sy"))
        self.assertEqual(sent, [4])
        self.assertIn("cowsay 1.1", self.rig.run("pacman -Ss cow"))
        f = self.rig.server.files
        f["/pkgs/index2"] = f["/pkgs/index2"].replace(b"cowsay\t1.1\tcowsay-1.1", b"cowsay\t1.5\tcowsay-1.5")
        self.rig.bridge.cache.clear()
        self.assertIn("downloaded the package index", self.rig.run("pacman -Sy"))
        self.assertLess(sent[1], 300)               # only what changed
        self.assertIn("cowsay 1.5", self.rig.run("pacman -Ss cow"))
        self.assertEqual(self.rig.sh.vfs.read("/var/lib/pacman/sync/remote.db").encode(), f["/pkgs/index2"])
        # the bridge does not know the index the calculator has: all of it
        f["/pkgs/index2"] = f["/pkgs/index2"].replace(b"cowsay-1.5", b"cowsay-1.6").replace(b"cowsay\t1.5", b"cowsay\t1.6")
        self.rig.bridge.cache.clear()
        self.rig.bridge.kept.mem.clear()
        self.rig.run("pacman -Sy")
        self.assertGreater(sent[2], 1000)
        self.assertIn("cowsay 1.6", self.rig.run("pacman -Ss cow"))

    def test_changes_that_do_not_add_up_get_the_whole_index(self):
        self.rig.run("pacman -Sy")
        f = self.rig.server.files
        f["/pkgs/index2"] = f["/pkgs/index2"].replace(b"cowsay\t1.1\tcowsay-1.1", b"cowsay\t1.5\tcowsay-1.5")
        self.rig.bridge.cache.clear()
        real = a84bridge.index_diff
        a84bridge.index_diff = lambda a, b: real(a, b).replace(b"\n=1 ", b"\n=2 ", 1)
        try:
            self.rig.run("pacman -Sy")
        finally:
            a84bridge.index_diff = real
        self.assertEqual(self.rig.sh.vfs.read("/var/lib/pacman/sync/remote.db").encode(), f["/pkgs/index2"])

    def test_every_kind_of_change_to_the_index(self):
        import A84PC
        r = random.Random(5)
        vfs = self.rig.sh.vfs
        self.rig.run("pacman -Sy")
        old = self.rig.server.files["/pkgs/index2"].decode()
        head, rows = old.split("\n")[0], old.split("\n")[1:-1]
        for i in range(40):
            new = [x for x in rows if r.random() > 0.15]
            for k in range(r.randrange(4)):
                new.insert(r.randrange(len(new) + 1), "new%d\t1.%d\t\u00e9" % (k, i))
            text = "\n".join([head] + new) + "\n"
            vfs.write(A84PC.REMOTEDB, old)
            vfs.write("/tmp/new", a84bridge.index_diff(old.encode(), text.encode()).decode())
            self.assertTrue(A84PC.patched(vfs, "/tmp/new"))
            self.assertEqual(vfs.read("/tmp/new"), text)

    def test_packages_that_come_with_the_system_are_not_downloaded(self):
        import A84FS
        import A84PM
        import types
        self.rig.run("pacman -Sy")
        f = self.rig.server.files
        text = f["/pkgs/snake-1.4.ar84"].decode()
        del f["/pkgs/snake-1.4.ar84"]
        self.rig.bridge.cache.clear()
        A84PM.SHIPPED = "calc-1.2.ar84 0\nsnake-1.4.ar84 1\n"
        try:
            self.assertEqual([A84PM.slot(x) for x in ("snake-1.4.ar84", "calc-1.2.ar84", "nake-1.4.ar84", "snake-1.5.ar84")], ["1", "0", "", ""])
            with mock.patch.dict(sys.modules, {"A84K1": types.SimpleNamespace(P={"snake-1.4.ar84": (text[:99], text[99:] + "x")})}):
                self.assertIn("error: data after END", self.rig.run("pacman -S --noconfirm snake"))      # damaged: not installed
            self.assertFalse(self.rig.sh.vfs.exists("/usr/bin/snake"))
            with mock.patch.dict(sys.modules, {"A84K1": types.SimpleNamespace(P={"snake-1.4.ar84": (text[:99], text[99:])})}):
                out = self.rig.run("pacman -S --noconfirm snake")
            self.assertIn("installed snake 1.4", out)
            self.assertNotIn("Download", out)
        finally:
            A84PM.SHIPPED = ""

    def goes_on(self, line):
        # as the prompt does: what sh.then says comes next -> the lines, all that was printed
        sh = self.rig.sh
        ran = []
        out = ""
        while line and len(ran) < 20:
            sh.then = ""
            sh.line = line
            ran.append(line)
            out += self.rig.run(line)
            line = sh.then
        sh.line = ";"
        return ran, out

    def test_the_prompt_downloads_and_then_installs(self):
        ran, out = self.goes_on("pacman -Sy --noconfirm cowfortune")
        self.assertIn(" =net:cowfortune-", ran[1])
        self.assertIn(" +net:cowsay-", ran[1])
        self.assertIn(" =/var/cache/pacman/pkg/cowfortune-", ran[2])
        for n in ("cowfortune", "cowsay", "fortune"):
            self.assertIn("installed " + n + " ", out)
        self.assertEqual(self.rig.run("pacman -Qdt"), "")
        self.assertEqual(self.rig.sh.vfs.listdir("/var/cache/pacman/pkg"), [])

    def test_a_download_that_fails_ends_it_and_keeps_what_came(self):
        self.rig.run("pacman -Sy")
        f = self.rig.server.files
        big = [k for k in f if "/cowfortune-" in k][0]
        text = f.pop(big)
        self.rig.bridge.cache.clear()
        ran, out = self.goes_on("pacman -S --noconfirm cowfortune")
        self.assertIn("404", out)
        self.assertNotIn("installed", out)
        self.assertEqual(len(ran), 2)
        self.assertEqual(len(self.rig.sh.vfs.listdir("/var/cache/pacman/pkg")), 2)      # (the next try finds them)
        f[big] = text
        self.rig.bridge.cache.clear()
        ran, out = self.goes_on("pacman -S --noconfirm cowfortune")
        self.assertIn("installed cowfortune", out)
        self.assertEqual(self.rig.sh.vfs.listdir("/var/cache/pacman/pkg"), [])

    def test_a_failed_installation_leaves_no_copy_of_what_came_with_the_system(self):
        import A84PG
        import A84PI
        import A84PM
        import types
        self.rig.run("pacman -Sy")
        text = self.rig.server.files["/pkgs/snake-1.4.ar84"].decode()
        A84PM.SHIPPED = "snake-1.4.ar84 1\n"
        vfs = self.rig.sh.vfs
        cached = "/var/cache/pacman/pkg/snake-1.4.ar84"
        try:
            with mock.patch.dict(sys.modules, {"A84K1": types.SimpleNamespace(P={"snake-1.4.ar84": (text,)})}):
                with mock.patch.object(A84PI, "install", side_effect=MemoryError):
                    self.assertIn("out of memory", self.rig.run("pacman -S --noconfirm snake"))
                self.assertFalse(vfs.exists(cached))
                with mock.patch.object(A84PG, "drop", wraps=A84PG.drop), mock.patch("A84BM.BlobWriter.finish", side_effect=MemoryError):
                    self.rig.run("pacman -S --noconfirm snake")
                self.assertFalse(vfs.exists(cached))
        finally:
            A84PM.SHIPPED = ""

    def test_an_installation_that_runs_out_is_tried_once_more_on_the_spot(self):
        import A84PI
        from A84PM import PkgError
        self.rig.run("pacman -Sy")
        real = A84PI.install
        short = PkgError("memory allocation failed, allocating 674 bytes (rolled back)")
        with mock.patch.object(A84PI, "install", side_effect=[short, mock.DEFAULT], wraps=real) as m:
            self.assertIn("installed snake 1.4", self.rig.run("pacman -S --noconfirm snake"))
            self.assertEqual(m.call_count, 2)
        other = PkgError("exists in filesystem: /usr/bin/tree")
        for error, calls, says in ((short, 2, str(short)), (other, 1, str(other))):
            with mock.patch.object(A84PI, "install", side_effect=error) as m:
                self.assertIn(says, self.rig.run("pacman -S --noconfirm fortune"))
                self.assertEqual(m.call_count, calls)

    def test_a_kept_download_goes_once_it_is_installed(self):
        import A84PI
        self.rig.run("pacman -Sy")
        vfs = self.rig.sh.vfs
        cached = "/var/cache/pacman/pkg/snake-1.4.ar84"
        with mock.patch.object(A84PI, "install", side_effect=MemoryError):
            self.rig.run("pacman -S --noconfirm snake")
        self.assertTrue(vfs.isfile(cached))                     # (100 s of key presses)
        self.assertIn("installed snake 1.4", self.rig.run("pacman -S --noconfirm snake"))
        self.assertFalse(vfs.exists(cached))

    def test_a_full_archive_keeps_no_download(self):
        # (B41: it took the room that the next try needs)
        import A84PH
        import A84PI
        from A84PM import PkgError
        self.rig.run("pacman -Sy")
        sh = self.rig.sh
        cached = "/var/cache/pacman/pkg/snake-1.4.ar84"
        full = PkgError("No space left on device (rolled back)")
        with mock.patch.object(A84PI, "install", side_effect=full):
            out = self.rig.run("pacman -S --noconfirm snake")
            self.assertIn("No space left on device (rolled back)\nMake room", out)
            self.assertFalse(sh.vfs.exists(cached))
            # as on the calculator: pkginst downloads, and the next one installs
            uid, sh.vfs.uid = sh.vfs.uid, 0
            left = ["=net:snake-1.4.ar84"]
            with mock.patch.object(A84PH, "together"):
                A84PH.download(sh, left)
            self.assertEqual(left, ["=" + cached])
            sh.vfs.write("/home/evo/my.ar84", sh.vfs.read(cached))
            for p in (cached, "/home/evo/my.ar84"):
                said = []
                with mock.patch.object(sh, "err", said.append):
                    self.assertEqual(A84PH.cmd_pkginst(sh, ["=" + p]), 1)
                self.assertIn("(rolled back)\nMake room", said[0])
            sh.vfs.uid = uid
            self.assertFalse(sh.vfs.exists(cached))
            self.assertTrue(sh.vfs.isfile("/home/evo/my.ar84"))         # (the user's own)

    def test_naming_an_installed_package_brings_its_newer_version(self):
        import mkrepo
        f = self.rig.server.files
        self.rig.run("pacman -Sy")
        self.rig.run("pacman -S --noconfirm hello")
        self.assertEqual(self.rig.run("pacman -S --noconfirm hello"), "hello is up to date\nnothing to do\n")
        with tempfile.TemporaryDirectory() as d:
            shutil.copytree(os.path.join("repo", "src", "hello"), d + "/src/hello")
            with open(d + "/src/hello/PKGINFO") as g:
                info = g.read()
            with open(d + "/src/hello/PKGINFO", "w") as g:
                g.write(info.replace("version = 1.0", "version = 1.1"))
            with contextlib.redirect_stdout(io.StringIO()):
                mkrepo.build_all(d + "/src", d + "/pkgs")
            for n in ("index2", "hello-1.1.ar84"):
                with open(d + "/pkgs/" + n, "rb") as g:
                    f["/pkgs/" + n] = g.read()
        self.rig.bridge.cache.clear()
        out = self.rig.run("pacman -Sy --noconfirm hello")
        self.assertIn("upgraded hello 1.0 -> 1.1", out)
        self.assertEqual(self.rig.run("pacman -Q hello"), "hello 1.1\n")

    def test_the_system_goes_first_when_it_brings_the_packages(self):
        f = self.rig.server.files
        self.rig.run("pacman -Sy")
        self.rig.run("pacman -S --noconfirm cowsay")
        f["/pkgs/index2"] = (f["/pkgs/index2"].replace(b"cowsay\t1.1\tcowsay-1.1", b"cowsay\t1.5\tcowsay-1.5")
                             + b"arch84\t0.0.9\t1999999999.abcdef0\t5000\ttesting\t\t\t\t\tArch84 itself\n")
        self.rig.sh.vfs.write("/etc/pacman.conf", "channel = testing\n")
        self.rig.bridge.cache.clear()
        out = self.rig.run("pacman -Syu --noconfirm")
        self.assertIn("1 packages to upgrade: they come with the new Arch84", out)
        self.assertNotIn("cowsay-1.5", out)

    def test_kept_indexes(self):
        with tempfile.TemporaryDirectory() as d:
            k = a84bridge.Kept(d + "/x", 3)
            for i in range(5):
                k.add(b"index %d\n" % i)
                os.utime(d + "/x/" + a84bridge.text_sum(b"index %d\n" % i), (i, i))
            self.assertLessEqual(len(os.listdir(d + "/x")), 4)
            self.assertEqual(k.get(a84bridge.text_sum(b"index 4\n")), b"index 4\n")
            self.assertIsNone(k.get("../x"))
            self.assertIsNone(k.get(""))

    def test_the_signature_is_checked_also_when_nothing_is_sent(self):
        url = a84bridge.INDEX_URL
        self.rig.bridge.body = lambda u: b"bad" if u.endswith(".sig") else b"index"
        for u in (url, url + "#1-1", url + "#" + a84bridge.text_sum(b"index")):
            self.assertEqual(self.rig.bridge.op_get(u.encode())[0], a84bridge.DENIED, u)

    def test_a_package_is_the_one_in_the_signed_index(self):
        import a84update
        b = self.rig.bridge
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo/pkgs/hello-1.0.ar84"), "rb") as f:
            good = f.read()
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "repo/pkgs/index2"), "rb") as f:
            index = f.read()
        # another text with the same length and the same Adler sum: +1 -1 -1 +1 at equal distances changes neither
        bad = bytearray(good)
        k = next(k for k in range(len(bad) - 3) if all(97 < c < 122 for c in bad[k:k + 4]))
        for d, c in enumerate((1, -1, -1, 1)):
            bad[k + d] += c
        self.assertEqual((len(bad), zlib.adler32(bad)), (len(good), zlib.adler32(good)))
        for folder in "pkgs", "pkgs-testing":
            base = a84bridge.SITE_URL[:-4] + folder + "/"
            files = {base + "index2": index, base + "index2.sig": b"sig", base + "hello-1.0.ar84": good, base + "extra-1.0.ar84": good}
            b.cache.clear()
            b.fetch_body = lambda u: files[u]
            seen = []
            with mock.patch.object(a84update, "verify", lambda data, sig, **kw: seen.append((data, sig))):
                self.assertEqual(b.op_get((base + "hello-1.0.ar84").encode()), bytes((a84bridge.OK,)) + good)
                self.assertEqual(seen, [(index, b"sig")])           # (the signature was looked at)
                b.cache.clear()
                files[base + "hello-1.0.ar84"] = bytes(bad)
                for url in base + "hello-1.0.ar84", base + "extra-1.0.ar84":
                    self.assertEqual(b.op_get(url.encode())[0], a84bridge.DENIED, url)
                # an index from before the package, still in the cache
                files[base + "hello-1.0.ar84"] = good
                b.cache.clear()
                b.cache[base + "index2"] = b.clock(), b"ARCH84-REPO 2\n"
                self.assertEqual(b.op_get((base + "hello-1.0.ar84").encode())[0], a84bridge.OK)
            b.cache.clear()
            self.assertEqual(b.op_get((base + "hello-1.0.ar84").encode())[0], a84bridge.DENIED)      # (a wrong signature)

    def test_a_mirror_with_only_the_old_index(self):
        del self.rig.server.files["/pkgs/index2"]
        self.assertIn("downloaded the package index", self.rig.run("pacman -Sy"))
        self.assertIn("cowsay 1.1", self.rig.run("pacman -Ss cow"))
        self.assertIn("installed hello 1.0", self.rig.run("pacman -S hello"))

    def test_a_group_a_command_and_the_system(self):
        self.rig.run("pacman -Sy")
        self.assertEqual(self.rig.run("pacman -F snake"), "snake 1.4\n    /usr/bin/snake\n")
        self.assertEqual(self.rig.run("pacman -F nosuch"), "")
        self.assertIn("installed snake 1.4", self.rig.run("pacman -S games"))
        self.assertEqual(self.rig.run("pacman -Qe").split(), ["bricks", "1.0", "doom", "1.0", "gameboy", "1.0", "mines", "1.0", "snake", "1.4"])
        self.assertIn("pacman -Syu", self.rig.run("pacman -S arch84"))
        self.assertIn("the system itself", self.rig.run("pacman -R arch84"))
        self.assertEqual(self.rig.run("pacman -Qm").split(), ["bricks", "1.0", "doom", "1.0", "gameboy", "1.0", "mines", "1.0", "snake", "1.4"])       # (not listed as a package)

    def test_a_package_for_a_newer_system_is_refused(self):
        f = self.rig.server.files
        f["/pkgs/index2"] = f["/pkgs/index2"].replace(b"arch84>=0.0.7\tgames", b"arch84>=9.0\tgames")
        self.rig.run("pacman -Sy")
        self.assertIn("needs arch84>=9.0, this is 0.0.9 (update the system)", self.rig.run("pacman -S snake"))

    def test_a_local_copy_wins_at_the_same_version(self):
        self.rig.run("pacman -Sy")
        self.assertIn("Repository  : net", self.rig.run("pacman -Si hello"))
        self.rig.run("mkdir -p /var/cache/pacman/pkg")
        self.rig.run("wget -q -O /var/cache/pacman/pkg/hello-1.0.ar84 " + self.rig.server.base + "/pkgs/hello-1.0.ar84")
        self.rig.run("pacman -Sy")
        self.assertIn("Repository  : local", self.rig.run("pacman -Si hello"))
        self.assertEqual(self.rig.run("pacman -S hello"), "installed hello 1.0 (1 files)\n")
        self.assertIn("hello-1.0.ar84", self.rig.run("ls /var/cache/pacman/pkg"))   # a local file is left alone

    def test_offline_sy_is_quiet_on_a_text_terminal_and_clear_with_the_bridge_off(self):
        sh, t = T.mk()
        self.assertEqual(T.run(sh, t, "pacman -Sy"), "synchronized 0 packages\n")      # no network, no warning
        rig = Rig(bridge=False)
        real = A84NT.ms_since
        A84NT.ms_since = lambda t0: 10 ** 9
        try:
            out = rig.run("pacman -Sy")
            self.assertIn("warning: package index not downloaded: no answer from the bridge", out)
        finally:
            A84NT.ms_since = real
            rig.close()


class StripTests(unittest.TestCase):
    def test_six_bits_in_a_dot(self):
        # as t_bar in arch84_gfx.c draws them
        import array
        for n in 0, 1, 440, 2000, A84NT.MAXDENSE:
            f = A84NT.build(A84NT.T_FAST, 77, bytes((i * 31 + n) & 255 for i in range(n)))
            bits = "".join(format(c, "08b") for c in f)
            px = [0x0841] + [int((bits[i:i + 6] + "000000")[:6], 2) for i in range(0, 3839 * 6, 6)]
            px[1:] = [(v >> 4) << 11 | (v >> 2 & 3) << 5 | v & 3 for v in px[1:]]
            self.assertEqual(len(px), 320 * 12)
            raw = array.array("H", px)
            if sys.byteorder != "little":
                raw.byteswap()
            rgb = bytes(a84screen.STRIP_Y * a84screen.W * 2) + raw.tobytes()
            self.assertEqual(a84screen.read_strip(rgb), (A84NT.T_FAST, 77, f[7:-4]))
            bad = bytearray(rgb)
            bad[-7000] ^= 1
            self.assertIsNone(a84screen.read_strip(bytes(bad)) if n > 2000 else None)


class LastChunkTests(unittest.TestCase):
    """the last chunk says that it is the last: no FIN and no STATUS when nothing gets lost"""
    TEXT = "".join(chr(33 + (i * i * 7) % 90) for i in range(700)).encode()

    def rig(self, spoil=None):
        import types
        # spoil(number of the frame, type, payload, symbols) -> the symbols that arrive
        rig = Rig({"/f": self.TEXT}, bridge=False)
        self.addCleanup(rig.close)
        self.sent = []

        def send(ftype, seq, payload):
            self.sent.append((ftype, payload))
            n = len(self.sent) - 1
            real_keys = rig.keys.send
            rig.bridge.keys = types.SimpleNamespace(send=lambda syms: real_keys(spoil(n, ftype, payload, syms) if spoil else syms))
            real(ftype, seq, payload)
        real = rig.bridge.send_frame
        rig.bridge.send_frame = send
        rig.thread = threading.Thread(target=rig.loop, daemon=True)
        return rig

    def get(self, rig):
        rig.thread.start()
        rig.run("wget -q " + rig.server.base + "/f")
        self.assertEqual(rig.sh.vfs.read("/home/evo/f").encode(), self.TEXT)
        time.sleep(0.1)
        self.assertEqual(len(rig.ti.q), 0)                  # no key is left for the command line

    def types(self):
        return [t for t, p in self.sent]

    def test_no_fin_when_nothing_is_lost(self):
        self.get(self.rig())
        self.assertEqual(set(self.types()), {A84NT.T_DATA})
        self.assertEqual([p[2] & 64 for t, p in self.sent], [0] * (len(self.sent) - 1) + [64])

    def test_the_last_chunk_damaged_or_gone(self):
        def damaged(n, t, p, syms):
            return syms[:40] + syms[41:] if t == A84NT.T_DATA and p[2] & 64 and not hit.append(1) and len(hit) == 1 else syms

        def gone(n, t, p, syms):
            return [] if t == A84NT.T_DATA and p[2] & 64 and not hit.append(1) and len(hit) == 1 else syms
        for spoil in (damaged, gone):
            hit = []
            self.get(self.rig(spoil))
            self.assertEqual(len(hit), 2, spoil.__name__)       # sent once more, not more often

    def test_an_older_calculator_gets_its_fin(self):
        real = A84NT.new_seq
        A84NT.new_seq = lambda salt=0: real(salt) % 16000000 + 1
        try:
            self.get(self.rig())
        finally:
            A84NT.new_seq = real
        self.assertEqual(self.types()[-1], A84NT.T_FIN)
        self.assertFalse(any(p[2] & 64 for t, p in self.sent if t == A84NT.T_DATA))

    def test_the_next_request_shows_that_this_one_is_done(self):
        # (it used to wait 3.6 s more for a status that could not come)
        t = SimTerm(SimTi())
        naps = []
        b = a84bridge.Bridge(SimScreen(t), None, sleep=naps.append, settle=0)
        t.show_rows(["NET"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 55, b"\x01")))

        def send(ftype, seq, payload):
            if ftype == A84NT.T_FIN:
                t.show_rows(["NET"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 56, b"\x01")))
        b.send_frame = send
        self.assertTrue(b.deliver(55, b"\0pong"))
        self.assertLess(sum(naps), 1)

    def test_an_older_bridge_still_works(self):
        rig = self.rig()
        real = rig.bridge.deliver
        rig.bridge.deliver = lambda seq, resp, history=0, quick=False: real(seq, resp, history)
        self.get(rig)
        self.assertEqual(self.types()[-1], A84NT.T_FIN)

    def test_an_update_is_confirmed(self):
        import types
        rig = self.rig()
        rig.bridge.updater = types.SimpleNamespace(rel=None, prepare=lambda args: "checked")
        rig.thread.start()
        self.assertEqual(A84NT.call(rig.sh, A84NT.OP_UPDATE, b"testing 1.a"), (0, b"checked"))
        self.assertEqual(self.types()[-1], A84NT.T_FIN)

    def test_request_numbers_say_which_version_and_fit(self):
        for salt in range(1, 400):
            self.assertTrue(a84bridge.LAST_SEQ < A84NT.new_seq(salt) < 1 << 24)


class RobustnessTests(unittest.TestCase):
    def test_the_screen_is_given_back_when_the_calculator_runs_out_of_memory(self):
        rig = Rig({"/f": b"x" * 2000})
        try:
            def boom(text):
                raise MemoryError()
            import A84NT as N
            real = N.fetch_text
            sh = rig.sh
            with self.assertRaises(MemoryError):
                N.fetch_text(sh, rig.server.base + "/f", boom)
            self.assertIsNone(rig.t.rows)               # the request frame is gone: the bridge sees it and stops
        finally:
            rig.close()

    def test_a_damaged_frame_does_not_swallow_the_frames_behind_it(self):
        ti = SimTi()
        sh, _ = T.mk()
        term = SimTerm(ti)
        sh.term = term
        seq = 9
        sync = list(A84NT.SYNC)

        def data(idx, payload):
            return sync + A84NT.frame_symbols(A84NT.T_DATA, seq, bytes((idx >> 8, idx & 255, 0, 0, len(payload))) + payload)
        bad = data(1, b"damaged")
        bad[20] ^= 5                                              # one symbol wrong in the middle
        stream = ([3, 7, 1] + data(0, b"first") + bad + data(2, b"too early") + data(1, b"second")
                  + sync + A84NT.frame_symbols(A84NT.T_FIN, seq, bytes((0, 2, 1))))
        for s in stream:
            ti.push(A84NT.KEYS[s])
        got = []
        A84NT.wait_for_answer(sh, seq, got.append, "NET", 5.0, 5.0)
        self.assertEqual(got, [b"first", b"second"])              # in order, the damaged and the early one dropped

    def test_resend_survives_several_lossy_runs(self):
        for seed in (1, 2, 3):
            rig = Rig({"/f": bytes((i * 7) % 251 for i in range(900)).hex().encode()}, drop=0.003)
            rig.ti.rng.seed(seed)
            try:
                out = rig.run("wget -q -O f " + rig.server.base + "/f")
                self.assertEqual(out, "", "seed %d" % seed)
                from A84FS import dtext
                self.assertEqual(dtext(rig.sh.vfs._file("/home/evo/f").data).encode(),
                                 bytes((i * 7) % 251 for i in range(900)).hex().encode())
            finally:
                rig.close()

    def test_the_bridge_stops_typing_when_the_calculator_has_left(self):
        t = SimTerm(SimTi())

        class NullKeys:
            def send(self, symbols):
                pass
        screen = SimScreen(t)
        b = a84bridge.Bridge(screen, NullKeys(), sleep=lambda s: None, settle=0)
        t.show_rows(["NET"] + A84NT.frame_rows(A84NT.build(A84NT.T_REQ, 55, b"\x01")))
        sent = []
        real_send = b.send_frame

        def send(ftype, seq, payload):
            sent.append(ftype)
            if len(sent) == 1:
                t.end_frame()                            # the calculator quits after the first frame
            real_send(ftype, seq, payload)
        b.send_frame = send
        self.assertFalse(b.deliver(55, bytes(2000)))       # many chunks
        self.assertEqual(sent, [A84NT.T_DATA])              # and nothing after the screen went away

    def test_a_failed_picture_does_not_end_the_answer(self):
        # Dec 24: the answer to `pacman -Syu` arrived, the next picture timed out, and the update never started
        import types
        for bad in range(1, 12):
            rig = Rig(bridge=False)
            rig.bridge.updater = types.SimpleNamespace(rel=None, went=0)
            up = rig.bridge.updater

            def prepare(args):
                up.rel = "release"
                return "checked"

            def go():
                up.went += 1
                up.rel = None
            up.prepare, up.go = prepare, go
            real, n = rig.bridge.screen.frame, [0]

            def frame():
                n[0] += rig.bridge.busy
                if n[0] == bad and rig.bridge.busy:
                    n[0] += 1
                    raise TimeoutError("serial read timed out")
                return real()
            rig.bridge.screen.frame = frame
            rig.thread = threading.Thread(target=rig.loop, daemon=True)
            rig.thread.start()
            try:
                self.assertEqual(A84NT.call(rig.sh, A84NT.OP_UPDATE, b"testing 1.a"), (0, b"checked"))
                t0 = time.time()
                while not up.went and time.time() - t0 < 5:
                    time.sleep(0.01)
                self.assertEqual(up.went, 1, "picture %d" % bad)
                self.assertFalse(rig.bridge.busy)
            finally:
                rig.close()

    def test_a_link_that_is_gone_is_reported_and_starts_nothing(self):
        import types

        def frame():
            if b.busy:
                raise TimeoutError("serial read timed out")
            return A84NT.T_REQ, 9, bytes((A84NT.OP_UPDATE,)) + b"testing 1.a"
        up = types.SimpleNamespace(rel="release", prepare=lambda a: "checked", go=lambda: self.fail("started"))
        b = a84bridge.Bridge(types.SimpleNamespace(frame=frame), None, sleep=lambda s: None, updater=up)
        self.assertRaises(TimeoutError, b.poll_once)
        self.assertIsNone(up.rel)
        self.assertFalse(b.busy)

    def test_no_keepalive_while_an_answer_is_typed(self):
        pressed, busy = [], [True]
        k = a84bridge.Keepalive(0.005, lambda: pressed.append(1), lambda: busy[0])
        k.start()
        time.sleep(0.1)
        self.assertEqual(pressed, [])
        busy[0] = False
        time.sleep(0.2)
        k.stop.set()
        self.assertTrue(pressed)

    def test_lost_key_presses_are_resent(self):
        rig = Rig({"/big": ("hello world %d\n" % 12345 * 80).encode()}, drop=0.004, clock=None)
        try:
            out = rig.run("wget -q -O big " + rig.server.base + "/big")
            self.assertEqual(out, "")
            from A84FS import dtext
            self.assertEqual(dtext(rig.sh.vfs._file("/home/evo/big").data), ("hello world %d\n" % 12345 * 80))
            self.assertGreater(rig.ti.presses, 0)
        finally:
            rig.close()

    def test_no_bridge_gives_a_clear_error_and_does_not_hang(self):
        rig = Rig(bridge=False)
        real = A84NT.ms_since
        A84NT.ms_since = lambda t0: 10 ** 9
        try:
            out = rig.run("ping")
            self.assertIn("no answer from the bridge", out)
            self.assertEqual(rig.sh.status, 1)
            self.assertIn("bridge: not responding", rig.run("net"))
            self.assertIn("no answer from the bridge", rig.run("wget http://127.0.0.1:1/x"))
            self.assertIsNone(rig.t.rows)                   # the frame is taken down again
        finally:
            A84NT.ms_since = real
            rig.close()

    def test_clear_cancels_the_wait(self):
        rig = Rig(bridge=False)
        try:
            rig.ti.push(45)                                 # CLEAR
            out = rig.run("ping")
            self.assertIn("cancelled", out)
            self.assertIsNone(rig.t.rows)
        finally:
            rig.close()

    def test_the_keepalive_key_is_ignored_by_every_arch84_key_table(self):
        import A84UI
        key = csc.CSC[a84bridge.KEEPALIVE_KEY]
        for table in (A84UI.NORM, A84UI.ACT, A84UI.ALPHA, A84UI.SEC, A84UI.ACT2):
            self.assertNotIn(key, table)
        self.assertNotIn(key, A84NT.KEYS)

    def test_the_keepalive_key_types_nothing_in_cas84(self):
        def screen(*c):
            return b"".join(v.to_bytes(2, "little") for v in c) * (320 * 240 // len(c))
        self.assertEqual(a84bridge.awake_key(screen(0)), a84bridge.KEEPALIVE_KEY)
        self.assertEqual(a84bridge.awake_key(screen(0xFFDF)), a84bridge.KEEPALIVE_KEY)
        for c in a84bridge.CAS84_COLOURS:
            self.assertEqual(csc.CSC[a84bridge.awake_key(screen(c))], 33)

    def test_stray_keys_before_the_answer_are_ignored(self):
        rig = Rig()
        try:
            for k in (32, 21, 21, 64, 81, 105):               # keepalive, 2nd 2nd, some keys, Enter
                rig.ti.push(k)
            self.assertIn("pong", rig.run("ping"))
        finally:
            rig.close()

    def test_the_text_terminal_says_it_needs_the_color_terminal(self):
        sh, t = T.mk()
        out = T.run(sh, t, "ping")
        self.assertIn("needs the color terminal", out)


class FailedRequest(unittest.TestCase):
    def test_without_buffers_the_bridge_is_not_asked(self):
        from unittest import mock
        with mock.patch.object(A84NT, "buffers", side_effect=MemoryError), mock.patch.object(A84NT, "show") as show:
            self.assertRaises(MemoryError, A84NT.request, None, 1, b"x", None)
        show.assert_not_called()

    def test_what_the_bridge_still_types_does_not_reach_the_prompt(self):
        from unittest import mock
        left = [5, 0, 7, 0, 9]
        sh = mock.MagicMock()
        sh.term.ti.get_key = lambda wait: left.pop(0) if left else 0
        with mock.patch.object(A84NT, "wait_for_answer", side_effect=MemoryError):
            self.assertRaises(MemoryError, A84NT.receive, sh, 1, None, "NET")
        self.assertEqual(left, [])



# ---------------------------------------------------------------- the fast way (Arch84 in flash)
def usb_untext(m):
    """what native/mpflash/port/arch84_usb.c does -> (counter, frame), None when it is not whole"""
    if m[:4] != b"A84>":
        return None
    n, out, i = (m[5] - 48) << 6 | (m[6] - 48), bytearray(), 7
    while len(out) < n:
        if i >= len(m):
            return None
        c = m[i]
        i += 1
        if c == 126:
            c = m[i] ^ 64
            i += 1
        out.append(c)
    return (m[4], bytes(out)) if A84NT.parse(bytes(out)) else None


class FastTi(SimTi):
    """The computer's last message stays in memory; the calculator only takes the next one while it asks for keys."""
    def __init__(self, drop):
        SimTi.__init__(self, drop)
        self.mem = b""
        self.last = None
        self.coming = collections.deque()

    def bar(self, f):
        # arch84_gfx.c, t_bar
        img = self.term.img
        at = 228 * 320 * 2
        if {bytes(img[i:i + 2]) for i in range(at, len(img), 2)} - {b"\0\0", b"\xa2\x10"}:
            return False
        img[at:] = b"".join(b"\xa2\x10" if i // 8 < len(f) and f[i // 8] << i % 8 & 128 else b"\0\0" for i in range(12 * 320))
        return True

    def get_key(self, wait):
        k = SimTi.get_key(self, wait)
        self.term.seen = bytes(self.term.img)
        with self.lock:
            if self.coming:
                self.mem = self.coming.popleft()
        return k

    def usb_frame(self, buf):
        r = usb_untext(self.mem)
        if r is None or r[0] == self.last:
            return 0
        self.last = r[0]
        buf[:len(r[1])] = r[1]
        return len(r[1])

    def unlz(self, c, i, n, out, o, end):
        from A84CZ import lz_decompress
        t = bytearray(end)
        t[:o] = out[:o]
        lz_decompress(bytes(c[:n]), end - o, i, None, t, o)
        out[o:end] = t[o:end]


class PixelTerm(SimTerm):
    """the last 12 lines of pixels; what is drawn is seen at the next get_key"""
    seen = bytes(320 * 240 * 2)
    color = 0

    def __init__(self, ti):
        SimTerm.__init__(self, ti)
        self.img = bytearray(320 * 240 * 2)

    def set_color(self, r, g, b):
        self.color = (r >> 3) << 11 | (g >> 2) << 5 | b >> 3

    def fill_rect(self, x, y, w, h):
        assert y >= 198 and y + h <= 210 and x >= 0 and x + w <= 320, (x, y, w, h)
        for j in range(y + 30, y + 30 + h):
            self.img[(j * 320 + x) * 2:(j * 320 + x + w) * 2] = self.color.to_bytes(2, "little") * w

    def draw_text(self, x, y, text):
        raise AssertionError("the text must stay")


class PixelScreen:
    black = False

    def __init__(self, term):
        self.term = term

    def frame(self):
        self.black = a84screen.read_strip(self.term.seen) is False
        return a84screen.read_frame(self.term.seen)


class FastKeys(SimKeys):
    count = 0
    largest = 0

    def send_frames(self, frames):
        for f in frames:
            self.count = self.count % 60 + 1
            t = a84bridge.usb_text(f, 64 + self.count)
            assert min(t) >= 32 and 127 not in t and len(t) <= a84bridge.FIELD * a84bridge.FIELDS, len(t)
            self.largest = max(self.largest, len(t))
            with self.ti.lock:
                if self.ti.rng.random() >= self.ti.drop:
                    self.ti.coming.append(t)
        t0 = time.time()
        while self.ti.coming and time.time() - t0 < 10:
            time.sleep(0.0005)


class FastTests(unittest.TestCase):
    def rig(self, files=None, drop=0.0):
        import A84NU
        r = Rig(files, bridge=False)
        ti = FastTi(drop)
        ti.term = r.t = r.sh.term = PixelTerm(ti)
        r.ti = ti
        r.bridge.screen = PixelScreen(r.t)
        r.keys = r.bridge.keys = FastKeys(ti)
        for m in (A84NT, A84NU):
            p = mock.patch.object(m, "TI", ti)
            p.start()
            self.addCleanup(p.stop)
        r.thread = threading.Thread(target=r.loop, daemon=True, name="bridge")
        r.thread.start()
        self.addCleanup(r.close)
        return r

    def test_any_bytes_survive_the_text_form(self):
        for data in (bytes(range(256)) * 4, b"~" * 700, b"\0" * 800, b"", bytes(random.Random(3).randbytes(1200))):
            f = A84NT.build(T_DATA, 16000100, data)
            self.assertEqual(usb_untext(a84bridge.usb_text(f, 65)), (65, f))

    def test_frames_always_fit_a_message(self):
        for data in (random.Random(1).randbytes(9000), bytes(c & 31 for c in random.Random(2).randbytes(9000))):
            ch = a84bridge.fast_frames(5, data, 1000)
            self.assertEqual(a84bridge.raw_length(ch), 9000)
            self.assertTrue(all(len(a84bridge.usb_text(A84NT.build(T_DATA, 5, c), 65)) <= 1786 for c in ch))

    def test_ping_and_a_download_without_a_single_symbol_key(self):
        text = "".join("line %d of the file \u00e9\n" % i for i in range(3000))
        r = self.rig({"/f": text.encode()})
        self.assertIn("pong", r.run("ping"))
        out = r.run("curl -s %s/f > f" % r.server.base)
        self.assertTrue(r.sh.vfs.isfile("/home/evo/f"), out)
        self.assertEqual(r.sh.vfs.read("/home/evo/f"), text)
        self.assertEqual(r.ti.presses, 0)
        self.assertGreater(r.keys.largest, 300)

    def test_lost_messages_are_sent_again(self):
        text = "".join("%d %d\n" % (i, i * i) for i in range(5000))
        r = self.rig({"/f": text.encode()}, 0.1)
        out = r.run("curl -s %s/f > f" % r.server.base)
        self.assertTrue(r.sh.vfs.isfile("/home/evo/f"), out)
        self.assertEqual(r.sh.vfs.read("/home/evo/f"), text)
        self.assertGreater(r.bridge.lost, 0)

    def test_the_longest_request_in_the_strip(self):
        import A84NU
        t = PixelTerm(None)
        sh = type("Sh", (), {"term": t})
        for data in (bytes(range(A84NT.MAXPAYLOAD)), b"\xff" * A84NT.MAXPAYLOAD, b"\0"):
            A84NU.show(sh, A84NT.T_FAST, 16000100, data)
            self.assertEqual(a84screen.read_frame(bytes(t.img)), (A84NT.T_FAST, 16000100, data))
            self.assertEqual({t.img[i] | t.img[i + 1] << 8 for i in range(0, len(t.img), 2)}, {0, 2 << 11 | 5 << 5 | 2})    # hardly to be seen
        A84NU.show(sh)
        self.assertFalse(any(t.img))

    def jobs(self, r):
        # the prompt goes on asking for keys, which is when the calculator takes the messages
        import A84PJ
        import test_jobs
        turns = test_jobs.Turns()
        real = time.sleep
        time.job = turns.job
        time.sleep = lambda s: (real if threading.current_thread().name == "bridge" else turns.sleep)(s)     # (also one of an earlier test)

        def end():
            A84PJ.stop(A84PJ.JOBS)
            A84PJ.JOBS.clear()
            A84PJ.live()
            del time.job
            time.sleep = real
        self.addCleanup(end)

        def prompt(until):
            t0 = time.time()
            keys = []
            while not until() and time.time() - t0 < 100:
                k = r.ti.get_key(0)
                if k:
                    keys.append(k)
                time.sleep(0)
            self.assertTrue(until())
            return keys
        return prompt

    def test_a_download_in_the_background(self):
        import A84PJ
        text = "".join("%d %d\n" % (i, i * i) for i in range(3000))
        r = self.rig({"/f": text.encode()})
        prompt = self.jobs(r)
        r.run("curl -s %s/f > f &" % r.server.base)
        self.assertEqual(A84PJ.live(), 1)
        self.assertEqual(prompt(lambda: not A84PJ.live()), [])
        self.assertEqual(r.sh.vfs.read("/home/evo/f"), text)
        self.assertFalse(any(r.t.img))

    def test_two_at_a_time_wait_for_each_other(self):
        import A84PJ
        text = "".join("%d %d\n" % (i, i * i) for i in range(1500))
        r = self.rig({"/f": text.encode()})
        prompt = self.jobs(r)
        r.run("curl -s %s/f > f &" % r.server.base)
        r.run("curl -s %s/f > g &" % r.server.base)
        self.assertIn("pong", r.run("ping"))                    # (the prompt's own waits as well)
        prompt(lambda: not A84PJ.live())
        self.assertEqual((r.sh.vfs.read("/home/evo/f"), r.sh.vfs.read("/home/evo/g")), (text, text))
        self.assertEqual(A84NT.BUSY, [])

    def test_a_reader_that_is_too_slow_for_a_batch(self):
        # the calculator has only the newest message: what comes faster than 30 ms is never seen
        text = "".join("%d %d\n" % (i, i * i) for i in range(1500))
        r = self.rig({"/f": text.encode()})
        send = r.keys.send_frames
        slept = [0]
        real = r.bridge.sleep

        def sleep(s):
            slept[0] += s
            real(s)

        def only_the_last(frames):
            now, slept[0] = slept[0], 0
            if len(frames) > 1:
                frames = frames[-1:]
            elif now < 0.03:
                return
            send(frames)
        r.bridge.sleep = sleep
        r.keys.send_frames = only_the_last
        out = r.run("curl -s %s/f > f" % r.server.base)
        self.assertEqual(r.sh.vfs.read("/home/evo/f"), text, out)

    def test_a_job_leaves_a_picture_alone(self):
        import A84PJ
        r = self.rig()
        prompt = self.jobs(r)
        r.t.img[230 * 320 * 2] = 7
        was = bytes(r.t.img)
        r.run("ping &")
        prompt(lambda: not A84PJ.live())
        self.assertEqual(bytes(r.t.img), was)
        self.assertIn("covers", r.run("fg"))
        self.assertEqual(A84NT.BUSY, [])

    def test_no_bridge_leaves_a_clean_strip(self):
        r = self.rig()
        r.stop.set()
        r.thread.join(3)
        import A84NU
        out = []
        self.assertRaises(A84NT.NetError, A84NT.request, r.sh, A84NT.OP_PING, b"", out.append, 0.3, 0.3)
        self.assertFalse(any(r.t.img))


if __name__ == "__main__":
    unittest.main()
