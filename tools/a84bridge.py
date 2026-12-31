#!/usr/bin/env python3
"""Arch84 network bridge: gives the calculator internet access through this computer.

The calculator cannot open a socket, and any variable transfer over USB closes the running
Python app, so the two channels are the ones that leave it alone (docs/NETWORK.md):

  calculator -> PC   Arch84 draws its request as rows of characters; this program reads the
                     screen (tools/a84screen.py) a few times a second;
  PC -> calculator   the answer is typed: key presses injected over USB (32 harmless keys carry
                     5 bits each, in checksummed, compressed frames; lost chunks are resent).

    python3 tools/a84bridge.py                  run (what the systemd user service does)
    python3 tools/a84bridge.py --allow HOST     also allow downloads from HOST

Safety: only https/http downloads from hosts on the allowlist (default
doopydoop364.github.io; ~/.config/arch84/bridge.conf "allow = host host" adds more), redirects
are re-checked against it, bodies are capped at 2 MB, nothing listens on the network, and the
calculator can ask for nothing else (no files, no commands).

Keepalive: the calculator turns itself off after a while; every few minutes the bridge presses
the one key Arch84 ignores everywhere (scancode 0x28) to keep it awake.
"""
import hashlib
import http.client
import argparse
import difflib
import logging
import os
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import A84NT
from A84NT import T_FAST, T_REQ, T_STATUS, T_DATA, T_FIN
from a84link import Link, Router, T_NET
import a84pair
from a84nat import Nat
from a84pair import Pairs

VERSION = "2.0"
KEEPALIVE_KEY = 0x28        # positional 32: not mapped by any Arch84 key table, not a symbol key
CAS84_KEY = 0x20            # stat: CAS84 ignores it (the one above types x there)
CAS84_COLOURS = 0x29AA, 0x10A4      # its bar and its background, RGB565
PAUSE = 0.35                # seconds after a chunk: the calculator unpacks it and may write a list, deaf to keys meanwhile
FILL = [5] * 4              # after a chunk: a frame that lost a key takes these, not the start of the next one
LAST = 64                   # flag of the last chunk: no FIN needed. Only for requests numbered above:
LAST_SEQ = 16000001
CHUNK = 220                 # raw bytes per DATA frame: about one key in 800 gets lost, and its chunk with it
FAST_CHUNK = 1200           # raw bytes per frame the fast way (A84NU.MAXFAST)
FIELD, FIELDS = 94, 19      # what one USB message carries: so many attribute fields of so many characters
BATCH = 64                  # frames before the calculator is asked what it has
MAXBODY = 2 * 1024 * 1024
MAXRELEASE = 4000000
DEFAULT_HOSTS = ("doopydoop364.github.io",)
GIT_HOSTS = ("github.com", "gitlab.com", "codeberg.org")        # only for what git asks (GIT_PATH); more: `git_hosts =` in the settings
GIT_PATH = re.compile(r"(/[\w.~-]+){2,6}/(info/refs|git-upload-pack|git-receive-pack)|/login/device/code|/login/oauth/access_token")
MAXOUT = 1000000        # bytes of a request of git
MAXIN = 1500000         # and of the answer
INDEX_URL = "https://doopydoop364.github.io/arch84/pkgs/index2"      # signed
TEST_INDEX_URL = "https://doopydoop364.github.io/arch84/pkgs-testing/index2"      # signed, by the testing key too
SITE_URL = "https://doopydoop364.github.io/arch84/pkgs"             # packages: /pkgs/NAME and /pkgs-testing/NAME
SYS_URL = "https://doopydoop364.github.io/arch84/sys/"             # .../BUILD/parts and the parts of Arch84 in flash
OK, BAD_REQUEST, DENIED, FETCH_FAILED, HTTP_ERROR, TOO_BIG, UNKNOWN_OP = 0, 1, 2, 3, 4, 5, 6

log = logging.getLogger("a84bridge")


class Denied(Exception):
    pass


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **kw):
        return None                 # (the key must not follow to another place)


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        host = urllib.parse.urlsplit(newurl).hostname
        if host not in self.allowed:
            raise Denied("redirect to a host that is not allowed: " + str(host))
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def squeeze(piece, before=b""):
    """The shortest LZSS form of the piece (for A84CZ.lz_decompress). Matches may start in `before`, the bytes that
    came earlier. 9 bits for a byte, 17 for a match of 3-18 bytes at most 4096 back."""
    buf = before + piece
    s, n = len(before), len(buf)
    match = {}
    for i in range(s, n - 2):
        ln, at = 2, -1
        while ln < 18 and i + ln < n:
            j = buf.rfind(buf[i:i + ln + 1], max(0, i - 4096), i + ln)
            if j < 0:
                break
            ln, at = ln + 1, j
        if at >= 0:
            match[i] = ln, i - at - 1
    cost, step = [0] * (n + 1), [1] * n
    for i in range(n - 1, s - 1, -1):
        cost[i] = 9 + cost[i + 1]
        for k in range(3, match.get(i, (0,))[0] + 1):
            if 17 + cost[i + k] < cost[i]:
                cost[i], step[i] = 17 + cost[i + k], k
    out = bytearray()
    i = s
    while i < n:
        pos, ctl = len(out), 0
        out.append(0)
        for bit in range(8):
            if i >= n:
                break
            if step[i] == 1:
                ctl |= 1 << bit
                out.append(buf[i])
            else:
                v = match[i][1]
                out += bytes((v & 255, ((v >> 8) << 4) | (step[i] - 3)))
            i += step[i]
        out[pos] = ctl
    return bytes(out)


def chunk_payloads(resp, size=CHUNK, first=0, start=0, history=0):
    """The answer from byte `start` cut into DATA payloads: idx(2) flag(1) rawlen(2) data (numbered from `first`).
    flag 0: as it is, 1: compressed, 2: compressed and refers to the `history` bytes before it."""
    out = []
    for i in range(start, len(resp), size):
        piece = resp[i:i + size]
        flag, data = 0, piece
        for f, c in ((1, squeeze(piece)), (2, squeeze(piece, resp[max(0, i - history):i]) if history and i else piece)):
            if len(c) < len(data):
                flag, data = f, c
        idx = first + len(out)
        out.append(bytes((idx >> 8, idx & 255, flag, len(piece) >> 8, len(piece) & 255)) + data)
    if not out and first == 0:
        out.append(bytes((0, 0, 0, 0, 0)))
    return out


def usb_text(frame, count):
    """a frame as the text that native/mpflash/port/arch84_usb.c looks for in the calculator's memory"""
    out = bytearray(b"A84>") + bytes((count, 48 + (len(frame) >> 6), 48 + (len(frame) & 63)))
    for b in frame:
        out += bytes((126, b ^ 64)) if b < 32 or b in (126, 127) else bytes((b,))
    return bytes(out)


def fast_frames(seq, resp, history):
    """The answer as DATA payloads that fit into one USB message each, whatever is in it."""
    size = FAST_CHUNK
    while True:
        out = chunk_payloads(resp, size, history=history)
        if all(len(usb_text(A84NT.build(T_DATA, seq, p), 65)) <= FIELD * FIELDS for p in out):
            return out
        size //= 2


def raw_length(payloads):
    return sum((p[3] << 8) | p[4] for p in payloads)


def text_sum(data):
    # the checksum of the package index and pacman (A84PM.Sum): over characters
    a, b = 1, 0
    for c in data.decode("utf-8", "replace"):
        a = (a + ord(c)) % 65521
        b = (b + a) % 65521
    return "%x-%x" % (b, a)


def index_diff(old, new):
    """what A84PC.patched() turns into `new` on a calculator that has `old`"""
    a, b = old.decode().split("\n")[:-1], new.decode().split("\n")[:-1]
    out = "ARCH84-DIFF " + text_sum(new) + "\n"
    for op, a0, a1, b0, b1 in difflib.SequenceMatcher(None, a, b, False).get_opcodes():
        if op == "equal":
            out += "=%d %d\n" % (a0, a1 - a0)
        else:
            out += "".join(x + "\n" for x in b[b0:b1])
    return out.encode()


class Kept:
    """the package indexes sent before, by checksum: a calculator that has one of them only gets what changed"""
    def __init__(self, path=None, limit=20):
        self.path, self.limit, self.mem = path, limit, {}
        if path:
            os.makedirs(path, exist_ok=True)

    def add(self, data):
        k = text_sum(data)
        if not self.path:
            self.mem[k] = data
        elif self.get(k) is None:
            with open(os.path.join(self.path, k + ".new"), "wb") as f:
                f.write(data)
            os.replace(os.path.join(self.path, k + ".new"), os.path.join(self.path, k))
            names = sorted((os.path.join(self.path, n) for n in os.listdir(self.path)), key=os.path.getmtime)
            for n in names[:-self.limit]:
                os.remove(n)

    def get(self, k):
        if not re.fullmatch("[0-9a-f]{1,4}-[0-9a-f]{1,4}", k):
            return None
        if not self.path:
            return self.mem.get(k)
        try:
            with open(os.path.join(self.path, k), "rb") as f:
                data = f.read()
        except OSError:
            return None
        return data if text_sum(data) == k else None


class Bridge:
    def __init__(self, screen, keys, hosts=DEFAULT_HOSTS, clock=time.time, fetch=None, ttl=90,
                 sleep=time.sleep, settle=0.9, updater=None, kept=None, pairs=None):
        self.kept = kept or Kept()
        self.screen = screen        # .frame() -> (type, seq, payload) or None
        self.keys = keys            # .send(symbols)
        self.hosts = set(hosts)
        self.git_hosts = set(GIT_HOSTS)
        self.web_home = set()       # what the browser may open in the network at home (settings: web_home)
        self.plain = False          # http without s: only for tests
        self.next = None            # a request that was seen while the answer before it was looked after
        self.out = None             # the request of git that is being put together
        self.clock = clock
        self.fetch_body = fetch or self.http_get
        self.ttl = ttl
        self.sleep = sleep
        self.settle = settle        # seconds the calculator gets to process a batch before we look
        self.cache = {}
        self.last_seq = None
        self.updater = updater      # a84update.Updater
        self.uninstaller = None     # called when Arch84 has closed after `uninstall`
        self.leaving = False
        self.started = clock()
        self.served = 0
        self.lost = 0               # chunks the calculator did not get at first
        self.busy = False           # an answer is on its way: no other key presses now
        self.router = Router(lambda p: self.link.put(p))        # the calculator's own network
        self.pairs = Pairs() if pairs is None else pairs        # the calculators that are paired with this computer
        self.link = Link(A84NT.build, self.router.packet, self.pairs)
        self.heard = 0
        self.world = self.router.world = Nat(self.link.put, lambda: len(self.link.packets) < 8)
        self.session = None
        self.world.services[84] = self.serve
        self.one = threading.Lock()     # one request of the service at a time
        self.signed = False             # the calculator that is plugged in has signed something: it is paired
        self.done = []                  # answered there; what follows is done by poll_once

    # ---------------------------------------------------------------- network
    def http_get(self, url, limit=0):
        limit = limit or MAXBODY
        parts = urllib.parse.urlsplit(url)
        if parts.scheme not in ("http", "https") or parts.hostname not in self.hosts:
            raise Denied("host not allowed: " + str(parts.hostname))
        opener = urllib.request.build_opener(_CheckedRedirects(self.hosts))
        req = urllib.request.Request(url, headers={"User-Agent": "Arch84-bridge/" + VERSION})
        with opener.open(req, timeout=20) as r:
            body = r.read(limit + 1)
        if len(body) > limit:
            raise OverflowError("body larger than %d bytes" % limit)
        return body

    def body(self, url):
        now = self.clock()
        hit = self.cache.get(url)
        if hit is not None and now - hit[0] < self.ttl:
            return hit[1]
        data = self.fetch_body(url)
        self.cache = {k: v for k, v in self.cache.items() if now - v[0] < self.ttl}
        self.cache[url] = (now, data)
        return data

    def check_index(self, url, data):
        # our own mirror's package index is signed with the release key
        import a84update
        try:
            a84update.verify(data, self.body(url + ".sig"), testing=url == TEST_INDEX_URL)
        except a84update.UpdateError as e:
            self.cache.pop(url, None)
            self.cache.pop(url + ".sig", None)
            raise Denied("package index: " + str(e))

    def is_stable(self, build):
        # does the index for everyone name it? Then only the release key will do: who has the testing key could else put other parts there
        data = self.body(INDEX_URL)
        self.check_index(INDEX_URL, data)
        return any(build in ln.split("\t")[:3] for ln in data.decode().split("\n") if ln[:7] == "arch84\t")

    def check_part(self, url, data):
        # Arch84 in flash: the list of a version's parts is signed and has the SHA-256 of each (tools/a84nrelease.py)
        import a84update
        base, _, name = url.rpartition("/")
        try:
            text = data if name == "parts" else self.body(base + "/parts")
            a84update.verify(text, self.body(base + "/parts.sig"), testing=not self.is_stable((base[:-4] if base.endswith(("/opt", "/net")) else base).rpartition("/")[2]))
            rows = {r[0]: r for r in (ln.split() for ln in text.decode().splitlines()) if len(r) == 4}
            if name != "parts" and (name not in rows or rows[name][3] != hashlib.sha256(data).hexdigest()):
                raise a84update.UpdateError(name + " is not the one that was signed")
        except a84update.UpdateError as e:
            for u in (url, base + "/parts", base + "/parts.sig"):
                self.cache.pop(u, None)
            raise Denied("update: " + str(e))

    def check_package(self, url, data):
        # the signed index names the SHA-256 of each package. The sum that the calculator compares is easy to forge
        folder, _, name = url.rpartition("/")
        index = folder + "/index2"
        for again in 0, 1:
            text = self.body(index)
            self.check_index(index, text)
            for ln in text.decode().split("\n"):
                f = ln.split("\t")
                if len(f) > 10 and f[2] == name and f[10] == hashlib.sha256(data).hexdigest():
                    return
            self.cache.pop(index, None)         # (it may be from before the package was published)
            self.cache.pop(index + ".sig", None)
        self.cache.pop(url, None)
        raise Denied("package: " + name + " is not the one in the signed index")

    # ------------------------------------------------------------------ ops
    def handle(self, op, args, signed=False):
        """-> the answer: one status byte, then data. signed: it came over the link of a paired calculator"""
        if self.signed and self.pairs and not signed and op in (A84NT.OP_GET, A84NT.OP_UPDATE, A84NT.OP_UNINSTALL, A84NT.OP_HTTP, A84NT.OP_WEB):
            # Arch84 itself signs here. So this was drawn by a program that goes round the calculator's firewall
            return bytes((DENIED,)) + b"not signed, but this calculator is paired. (After net unpair: unplug it for a moment)"
        if op == A84NT.OP_PING:
            return bytes((OK,)) + ("pong %s %d" % (VERSION, int(self.clock()))).encode()
        if op == A84NT.OP_TIME:
            lt = time.localtime(self.clock())
            return bytes((OK,)) + ("%d %d %s" % (int(self.clock()), lt.tm_gmtoff or 0, lt.tm_zone or "")).encode()
        if op == A84NT.OP_ECHO:
            return bytes((OK,)) + args
        if op == A84NT.OP_STAT:
            return bytes((OK,)) + ("arch84-bridge %s\nup %d\nserved %d\nhosts %s" % (
                VERSION, int(self.clock() - self.started), self.served,
                " ".join(sorted(self.hosts)))).encode()
        if op == A84NT.OP_GET:
            return self.op_get(args)
        if op == A84NT.OP_UPDATE:
            return self.op_update(args)
        if op == A84NT.OP_HTTP:
            return self.op_http(args)
        if op == A84NT.OP_WEB:
            return self.op_web(args)
        if op == A84NT.OP_UNINSTALL and self.uninstaller is not None:
            if args not in (b"all", b"native"):
                return bytes((BAD_REQUEST,))
            self.leaving = args.decode()
            return bytes((OK,)) + b"ok"
        return bytes((UNKNOWN_OP,)) + b"unknown operation"

    def op_get(self, args):
        try:
            url = args.decode("utf-8")
        except UnicodeDecodeError:
            return bytes((BAD_REQUEST,)) + b"bad URL"
        url, _, have = url.partition("#")       # "#SUM": what the calculator has already (A84PN); "+": see poll_once
        have = have.rstrip("+")
        try:
            data = self.body(url)
            if url in (INDEX_URL, TEST_INDEX_URL):
                self.check_index(url, data)
            elif url.startswith(SYS_URL):
                self.check_part(url, data)
            elif url.startswith(SITE_URL) and url.endswith(".ar84"):
                self.check_package(url, data)
            diff = have[-1:] == "="                 # this calculator can put a changed index together
            have = have.rstrip("=")
            if have and have == text_sum(data):
                return bytes((HTTP_ERROR,)) + b"304"
            if url.endswith("/index2"):
                self.kept.add(data)
                old = self.kept.get(have) if diff else None
                if old is not None:
                    part = index_diff(old, data)
                    if len(part) < len(data):
                        return bytes((OK,)) + part
            return bytes((OK,)) + data
        except Denied as e:
            return bytes((DENIED,)) + str(e).encode()[:120]
        except urllib.error.HTTPError as e:
            e.close()
            return bytes((HTTP_ERROR,)) + str(e.code).encode()
        except OverflowError as e:
            return bytes((TOO_BIG,)) + str(e).encode()[:120]
        except (urllib.error.URLError, OSError, ValueError) as e:
            return bytes((FETCH_FAILED,)) + str(e).encode("utf-8", "replace")[:120]

    def op_http(self, args):
        """What git on the calculator says to its server. This is only the cable: nothing is stored here, and the key in the header is not
        looked at, kept or logged. args: a letter, then data. N TEXT: a new request ("METHOD URL", header lines, an empty line, the first bytes
        of the body); D NNNNNNNN DATA: more of the body, from that byte on; G: send it. Answer to G: "CODE TYPE\n", then the body."""
        what, data = args[:1], args[1:]
        if what == b"N":
            self.out = bytearray(data)
            return bytes((OK,)) + b"ok dense"       # (six bits in a dot: a84screen.read_strip)
        if what == b"D" and self.out is not None and data[:8].isdigit():
            at = int(data[:8])
            if at > len(self.out) or at + len(data) > MAXOUT:       # (the same piece twice does no harm)
                return bytes((BAD_REQUEST,)) + b"out of order, or too large"
            self.out[at:] = data[8:]
            return bytes((OK,)) + b"ok"
        if what != b"G" or self.out is None:
            return bytes((BAD_REQUEST,))
        out, self.out = bytes(self.out), None
        try:
            head, _, body = out.partition(b"\n\n")
            first, *rest = head.decode("ascii").split("\n")
            method, _, url = first.partition(" ")
            u = urllib.parse.urlsplit(url)
            if u.scheme != "https" and not self.plain or u.netloc not in self.git_hosts:
                raise Denied("no git server that this computer allows: " + u.netloc)
            if method not in ("GET", "POST") or not GIT_PATH.fullmatch(u.path):
                raise Denied("not a request of git")
            heads = {"User-Agent": "git/2.0 (Arch84-bridge/" + VERSION + ")"}
            for ln in rest:
                k, _, v = ln.partition(": ")
                if k.lower() not in ("accept", "content-type", "git-protocol", "authorization"):
                    raise Denied("header " + k[:30])
                heads[k] = v
            req = urllib.request.Request(url, headers=heads, method=method, data=body if method == "POST" else None)
            try:
                r = urllib.request.build_opener(_NoRedirects()).open(req, timeout=60)
            except urllib.error.HTTPError as e:
                r = e
            with r:
                got = r.read(MAXIN + 1)
                if len(got) > MAXIN:
                    raise OverflowError("answer larger than %d KB" % (MAXIN // 1024))
                where = r.headers.get("Location", "") if 300 <= r.status < 400 else ""
                return bytes((OK,)) + ("%d %s\n" % (r.status, where or r.headers.get("Content-Type", ""))).encode() + got
        except Denied as e:
            return bytes((DENIED,)) + str(e).encode()[:120]
        except OverflowError as e:
            return bytes((TOO_BIG,)) + str(e).encode()[:120]
        except (urllib.error.URLError, OSError, ValueError) as e:
            return bytes((FETCH_FAILED,)) + type(e).__name__.encode()       # (never the request itself: the key is in it)

    def op_web(self, args):
        """GET a page for the browser on the calculator: any public address, nothing of this computer's own network (a84web.py)"""
        import a84web
        try:
            return bytes((OK,)) + a84web.page(args.decode("ascii"), home=self.web_home)
        except a84web.Refused as e:
            return bytes((DENIED,)) + str(e).encode()[:120]
        except (OSError, ValueError, UnicodeDecodeError) as e:      # (http.client's errors are none of these)
            return bytes((FETCH_FAILED,)) + (str(e) or type(e).__name__).encode("utf-8", "replace")[:120]
        except http.client.HTTPException as e:
            return bytes((FETCH_FAILED,)) + type(e).__name__.encode()

    def op_update(self, args):
        # `pacman -Syu`: everything is downloaded and checked before the calculator hears "ok"
        from a84update import UpdateError
        if self.updater is None:
            return bytes((UNKNOWN_OP,)) + b"this bridge cannot update"
        try:
            return bytes((OK,)) + self.updater.prepare(args).encode()
        except UpdateError as e:
            return bytes((DENIED,)) + str(e).encode()[:120]
        except urllib.error.HTTPError as e:
            e.close()
            return bytes((HTTP_ERROR,)) + str(e.code).encode()
        except (Denied, urllib.error.URLError, OSError, ValueError, OverflowError) as e:
            return bytes((FETCH_FAILED,)) + str(e).encode("utf-8", "replace")[:120]

    # -------------------------------------------------------------- the wire
    def poll_once(self):
        """Serve the request on the screen, if there is a new one. True when one was handled."""
        if self.done and (not self.world.flows or self.clock() - self.done[0][0] > 3):      # (first the calculator hears that we heard it)
            return self.after(*self.done.pop(0)[1:])
        fr, self.next = self.next or self.screen.frame(), None
        if fr is not None and fr[0] == T_NET:
            return self.carry(fr[2])
        if self.world.flows and self.clock() - self.heard > 60:
            self.world.clear()          # (the program there was stopped, or the calculator switched off)
        if fr is None or fr[0] not in (T_REQ, T_FAST) or fr[1] == self.last_seq or len(fr[2]) < 1:
            return False
        seq, payload = fr[1], fr[2]
        self.last_seq = seq
        self.leaving = False
        t0 = time.time()
        resp = self.handle(payload[0], payload[1:])
        # a download ("...#+") may refer to earlier bytes: older versions of Arch84 cannot unpack that
        self.busy = True
        try:
            ok = (self.deliver_fast if fr[0] == T_FAST else self.deliver)(seq, resp, A84NT.HISTORY if payload[0] == A84NT.OP_GET and b"#" in payload and payload[-1:] == b"+" else 0,
                              # these two must not take a cancelled request for a delivered one: there a FIN asks
                              seq > LAST_SEQ and payload[0] not in (A84NT.OP_UPDATE, A84NT.OP_UNINSTALL))
        except BaseException:
            if self.updater is not None:
                self.updater.rel = None     # nobody knows whether the calculator heard the answer
            raise
        finally:
            self.busy = False
        return self.after("seq %d" % seq, payload[0], resp, ok, t0)

    def after(self, how, op, resp, ok, t0):
        """An answer was given: ok, the calculator has it."""
        self.served += 1
        log.info("%s op %d -> status %d, %d bytes, %s (%.1fs)", how, op, resp[0], len(resp) - 1,
                 "delivered" if ok else "NOT delivered", time.time() - t0)
        if self.updater is not None and self.updater.rel is not None:
            if ok:
                self.updater.go()           # Arch84 is saving and closing: this waits for it
            else:
                self.updater.rel = None     # the calculator never heard the answer: it stays as it is
        if self.leaving:
            leaving, self.leaving = self.leaving, False
            if ok:
                self.busy = True            # (no keepalive key in between)
                try:
                    self.uninstaller(leaving == "native")
                except (Exception, SystemExit) as e:
                    log.error("uninstall stopped: %r", e)
                finally:
                    self.busy = False
        return True

    def serve(self, s):
        """TCP port 84 of 10.84.0.1, the same operations over the signed link: length (4 bytes), operation, its data -> pieces, each with its length
        (2 bytes) and as chunk_payloads makes them, LAST in the last one. To an update or `uninstall` it says "k" when it has everything.
        More requests may follow."""
        with s:
            s.settimeout(300)               # (it may write what it gets into its Archive meanwhile)
            try:
                f = s.makefile("rb")
                while self.request(s, f):
                    pass
            except OSError as e:
                log.info("service: %s", e)

    def request(self, s, f):
        """one of them -> False: there is none"""
        n = int.from_bytes(f.read(4), "big")
        q = f.read(n) if 0 < n <= MAXOUT else b""
        if not q or len(q) < n:
            return False
        with self.one:
            self.leaving, ok, t0 = False, False, time.time()
            resp = self.handle(q[0], q[1:], True)
            try:
                for i in range(0, len(resp), FAST_CHUNK):
                    p, = chunk_payloads(resp[:i + FAST_CHUNK], FAST_CHUNK, i // FAST_CHUNK & 0xFFFF, i, A84NT.HISTORY)
                    if i + FAST_CHUNK >= len(resp):
                        p = p[:2] + bytes((p[2] | LAST,)) + p[3:]
                    s.sendall(len(p).to_bytes(2, "big") + p)
                ok = q[0] not in (A84NT.OP_UPDATE, A84NT.OP_UNINSTALL) or f.read(1) == b"k"
            finally:
                self.done.append((self.clock(), "signed", q[0], resp, ok, t0))
        return True

    def carry(self, payload):
        """The calculator's own network is up (a84link.py): take its packets, send what waits for it. True: look again at once"""
        now = self.clock()
        if self.link.frame(payload):
            self.heard = now
            self.signed = self.signed or self.link.theirs is not None and self.link.met
        if self.link.theirs != self.session:
            self.session = self.link.theirs
            self.world.clear()          # (connections of a time before must not send into this one)
        self.world.turn()
        out = self.link.frames(now)
        if out:
            self.keys.send_frames(out)
            self.heard = now
        return now - self.heard < (10 if self.world.flows else 3)

    def send_frame(self, ftype, seq, payload):
        self.keys.send(list(A84NT.SYNC) + A84NT.frame_symbols(ftype, seq, payload) + (
            FILL if ftype == T_DATA and not payload[2] & LAST else []))    # (after the last one they would end up in the command line)

    def see(self):
        """The frame on the screen. One picture that fails (the calculator was busy, the link out of step after a key press
        that it refused) must not end an answer that is half-way: nobody would come back to this request."""
        for i in range(4):
            try:
                return self.screen.frame()
            except (Exception, SystemExit) as e:    # (evo_usb.connect() exits when it finds no calculator)
                if i == 3 or "NAK'd" in str(e):     # (main() ends the transfer that was cut off)
                    raise
                log.info("no picture of the screen: %s (again)", e)
                self.sleep(1.0 + i)

    def look(self, seq, quick=False):
        """The frame of this request; None when it is really gone (one that is just being drawn cannot be read)."""
        gone = 0
        for i in range(4):
            fr = self.see()
            if fr is not None:
                if fr[1] != seq and fr[0] == T_FAST:
                    self.next = fr              # (its next request is up already: no second picture of it)
                return fr if fr[1] == seq else None
            gone = gone + 1 if quick and getattr(self.screen, "black", False) else 0
            if gone == 2:
                return None                 # (dots are drawn at once: a black strip means that it is through)
            self.sleep(0.05 if gone else 0.4)
        return None

    def deliver_fast(self, seq, resp, history=0, quick=False):
        """Whole frames in USB messages: many at once, then ask what arrived and go on from there."""
        chunks = fast_frames(seq, resp, history)
        total = len(chunks)
        start = stuck = 0
        short = quick and total == 1        # one message: the calculator goes on at once
        self.sleep(0.02 if short else 0.1)  # it has only just drawn the request
        for rounds in range(1, 100000):
            if stuck > 12:
                return False
            slow = stuck > 1                # the same batch at the same speed would be lost the same way
            end = min(total, start + (3 if slow else BATCH))
            batch = [A84NT.build(T_DATA, seq, c[:2] + bytes((c[2] | (LAST if quick and i == total - 1 else 0),)) + c[3:])
                     for i, c in enumerate(chunks[start:end], start)]
            rnd = 1 + rounds % 255
            fin = A84NT.build(T_FIN, seq, bytes((total >> 8, total & 255, rnd)))
            if not (quick and end == total):
                batch.append(fin)
            if slow:
                for f in batch:
                    self.keys.send_frames([f])
                    self.sleep(min(0.4, 0.05 * stuck))      # (the calculator only has the newest message)
            else:
                self.keys.send_frames(batch)
            st = None
            for i in range(8):
                self.sleep(0.02 if short and not i else 0.1 + 0.1 * i)      # (it may still be writing)
                st = self.look(seq, True)
                if st is None:
                    if rounds == 1 and end < total:
                        log.warning("seq %d: the calculator left the request", seq)
                    return end == total     # it has the whole answer and took the frame down (or was cancelled in between)
                if st[0] == T_STATUS and len(st[2]) >= 4 and st[2][3] == rnd:
                    break
                if i in (2, 5):
                    self.keys.send_frames([fin])
                st = None
            have = start if st is None else (st[2][0] << 8) | st[2][1]
            if st is not None and st[2][2] == 1 and have >= total:
                return True
            if have < end:
                self.lost += 1
                log.info("seq %d: the calculator has %d of %d frames, sending the rest again", seq, have, total)
            stuck = 0 if have > start else stuck + 1
            start = max(0, min(have, total - 1))
        return False

    def deliver(self, seq, resp, history=0, quick=False):
        # quick: this calculator knows LAST
        size = CHUNK
        chunks = chunk_payloads(resp, size, history=history)
        total = len(chunks)
        start = 0                   # what the calculator has
        stuck = 0                   # rounds without progress
        self.sleep(PAUSE)           # it has only just drawn the request
        window = 6                  # chunks sent before it is asked what it has: a lost key spoils all that follow
        resend = True
        rounds = 0
        told, missing = b"", -1
        while stuck < 20:
            fr = self.see()
            if fr is None or fr[1] != seq:
                if rounds > 0:
                    return True         # it had the whole answer and took the frame down
                log.warning("seq %d: the calculator left the request (nothing more is sent)", seq)
                return False
            end = min(total, start + window)
            if resend:
                for i in range(start, end + 1):
                    if i > start:
                        if i == total:
                            break
                        cur = self.look(seq)           # still waiting for us? (it gives the screen back when it quits)
                        if cur is None:
                            log.warning("seq %d: the calculator left the request, stopping", seq)
                            return False
                        if cur[0] == T_STATUS and cur[2][3:4] == b"\0" and cur[2] != told:
                            told = cur[2]              # a chunk got lost: the rest of the batch would be for nothing
                            missing = (told[0] << 8) | told[1]
                            break
                    if i == end:
                        break
                    c = chunks[i]
                    if quick and i == total - 1:
                        c = c[:2] + bytes((c[2] | LAST,)) + c[3:]
                    self.send_frame(T_DATA, seq, c)
                    self.sleep(PAUSE)
                if quick and missing < 0 and end == total:
                    for _ in range(4):
                        cur = self.look(seq)
                        if cur is None:
                            return True                # it has everything
                        if cur[0] == T_STATUS and cur[2][3:4] == b"\0" and cur[2] != told:
                            told = cur[2]
                            missing = (told[0] << 8) | told[1]
                            break
                        self.sleep(0.4)                # (nothing came of it? then ask with a FIN)
            if missing >= 0:
                self.lost += 1
                log.info("seq %d: chunk %d of %d got lost", seq, missing, total)
                stuck = 0 if missing > start else stuck + 1
                start, missing, window = max(0, min(missing, total - 1)), -1, max(2, window // 2)
                continue
            rounds += 1
            rnd = 1 + rounds % 255                     # the status must answer THIS round (0: see above)
            self.send_frame(T_FIN, seq, bytes((total >> 8, total & 255, rnd)))
            self.sleep(self.settle)
            st = None
            blank = 0
            for _ in range(6):
                st = self.see()
                if st is None:
                    blank += 1
                    if blank >= 2:
                        return True             # no frame twice in a row: the calculator finished and took it down
                elif st[1] != seq:
                    return True                 # its next request is up already
                else:
                    blank = 0
                if st is not None and st[0] == T_STATUS and st[1] == seq and len(st[2]) >= 4 and st[2][3] == rnd:
                    break
                st = None
                self.sleep(0.4)
            if st is None:
                stuck += 1                             # no status: the FIN itself may be lost, try it alone
                resend = stuck % 2 == 0
                continue
            nxt = (st[2][0] << 8) | st[2][1]
            if st[2][2] == 1 and nxt >= total:
                return True
            if nxt < end:
                self.lost += 1
                log.info("seq %d: the calculator has %d of %d chunks, resending", seq, nxt, total)
            window = min(8, window + 1) if nxt >= end else max(1, window // 2)
            if nxt > start:
                stuck = 0                              # progress
            else:
                stuck += 1
                if stuck >= 2 and size > 60:           # a chunk keeps failing: send the rest in smaller pieces
                    size = max(60, size // 2)
                    off = raw_length(chunks[:nxt])
                    chunks = chunks[:nxt] + chunk_payloads(resp, size, nxt, off, history)
                    total = len(chunks)
                    log.info("seq %d: chunk %d keeps failing, now %d byte chunks", seq, nxt, size)
                    stuck = 0
            start = max(0, min(nxt, total - 1))
            resend = True
        return False


def uninstall(native=False):
    """Arch84 is closing: wait for that, go to the home screen, copy its files to this computer and delete it.
    native: Arch84 in flash leaves to EVOKER, and with that in memory no transfer is safe: the calculator starts anew."""
    import a84uninstall
    from a84update import Calculator
    calc = Calculator()
    if native:
        import a84native
        a84native.closed(calc)
        a84native.restart(calc)
    else:
        calc.leave()
    calc.patient(a84uninstall.remove, calc.e, True, say=log.info)       # (can start again where it was stopped)


def unstick():
    """A program that was stopped in the middle of a USB transfer leaves the calculator waiting for its next packet, and
    it refuses every new transfer ("NAK'd"), also minutes later. A Kermit error packet ends the old one."""
    import evo_usb
    from usblock import usb_lock
    with usb_lock(timeout=60):
        dev = evo_usb.connect()
        try:
            dev.write(evo_usb.make_packet(0, "E", b"cancel", session=evo_usb.KermitSession()), timeout=1000)
            dev.read(timeout=500)
        except Exception:
            pass                    # (it does not answer this one)
        finally:
            evo_usb.release(dev)


class RealScreen:
    black = False               # was the strip of Arch84 in flash empty, in the last picture?

    def frame(self):
        import a84screen
        rgb = a84screen.grab()
        self.black = a84screen.read_strip(rgb) is False
        return a84screen.read_frame(rgb)


class RealKeys:
    count = 0

    def send_frames(self, frames):
        """Each frame in the attribute fields of a message that presses the key nothing reacts to: 28 ms for 1.7 KB. A
        calculator that is busy (writing what it got) refuses; then this waits a little and goes on with the same frame."""
        import evo_usb as e
        from usblock import usb_lock
        done, t0 = 0, time.time()
        base = e.file_attr('"', "B8") + e.file_attr("1", "4") + e.file_attr("@")

        def talk(kind, data):
            nonlocal seq
            dev.write(e.make_packet(seq, kind, data, session=s), timeout=3000)
            r = e.parse_packet(bytes(dev.read(timeout=3000)), session=s)
            if r[1] != "Y":
                raise RuntimeError("%s refused: %s" % (kind, e.transfer_error_text(r[2]) if r[1] == "E" else r[1]))
            seq += 1
            return r[2]
        while done < len(frames):
            try:
                with usb_lock():
                    dev, s, seq = e.connect(), e.KermitSession(), 0
                    try:
                        s.update_from_send_init(talk("S", e.S_INIT))
                        while done < len(frames):
                            RealKeys.count = RealKeys.count % 60 + 1
                            t = usb_text(frames[done], 64 + RealKeys.count).ljust(FIELD * 2, b" ")      # (a short packet has another header)
                            fields = b"".join(b"/" + bytes([32 + len(t[i:i + FIELD])]) + t[i:i + FIELD] for i in range(0, len(t), FIELD))
                            for kind, data in (("F", b"hh01/sys/scancode"), ("A", base + fields),
                                               ("D", e.encode(e.scancode_payload(KEEPALIVE_KEY))), ("Z", b"")):
                                talk(kind, data)
                            done += 1
                            t0 = time.time()
                        talk("B", b"")
                    finally:
                        e.release(dev)
            except (RuntimeError, TimeoutError) as x:
                if "BZ" not in str(x) and "BUSY" not in str(x) and "timed out" not in str(x) or time.time() - t0 > 20:
                    raise
                time.sleep(0.2)

    def send(self, symbols):
        import evo_usb
        from csc import GK2CSC
        from usblock import usb_lock
        codes = [GK2CSC[A84NT.KEYS[s]] for s in symbols]
        for i in range(0, len(codes), 200):
            with usb_lock():
                try:
                    evo_usb.send_scancodes(codes[i:i + 200], delay=0.0)
                except (RuntimeError, TimeoutError) as e:
                    if "BZ" not in str(e) and "timed out" not in str(e):
                        raise
                    log.info("the calculator was busy, some keys are missing")      # as if they got lost: sent again
                    time.sleep(1)
                    return


class Keepalive(threading.Thread):
    """Press the one key Arch84 ignores (0x28) now and then so the calculator does not switch itself off."""
    def __init__(self, every, press, busy=lambda: False):
        super().__init__(daemon=True)
        self.busy = busy
        self.every = every
        self.press = press
        self.stop = threading.Event()

    def run(self):
        while not self.stop.wait(self.every):
            if self.busy():
                continue                    # an answer is being typed: those keys keep it awake
            try:
                self.press()
                log.debug("keepalive")
            except BaseException as e:      # SystemExit comes from evo_usb.connect()
                log.warning("keepalive failed: %s", e)


def awake_key(raw):
    # raw: the screen, RGB565. The bottom corners of CAS84 have a colour of their own on each of its screens
    at = [raw[(y * 320 + x) * 2:(y * 320 + x) * 2 + 2] for x, y in ((318, 236), (318, 232), (1, 238))]
    return CAS84_KEY if all(int.from_bytes(b, "little") in CAS84_COLOURS for b in at) else KEEPALIVE_KEY


def press_keys():
    import a84screen
    import evo_usb
    from usblock import usb_lock
    key = awake_key(a84screen.grab())
    with usb_lock():
        evo_usb.send_scancodes([key], delay=0.0)


def settings(name):
    """the words of "NAME = ..." in the settings"""
    conf = os.path.expanduser("~/.config/arch84/bridge.conf")
    out = []
    if os.path.isfile(conf):
        with open(conf) as f:
            for line in f:
                k, _, x = line.split("#")[0].partition("=")
                if k.strip() == name:
                    out += x.split()
    return out


def load_hosts(extra):
    hosts = list(DEFAULT_HOSTS)
    conf = os.path.expanduser("~/.config/arch84/bridge.conf")
    if os.path.isfile(conf):
        for line in open(conf):
            line = line.split("#")[0].strip()
            if line.startswith("allow"):
                hosts += line.split("=", 1)[1].split()
    return hosts + list(extra)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--allow", action="append", default=[], metavar="HOST")
    ap.add_argument("--interval", type=float, default=0.5, help="seconds between screen checks")
    ap.add_argument("--keepalive", type=float, default=150.0, help="seconds between key presses (0 = off)")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--pair", action="store_true", help="pair a calculator with this computer, through the bridge that runs")
    ap.add_argument("--unpair", action="store_true", help="forget all paired calculators; the old requests work again")
    ap.add_argument("--pairs", default=a84pair.HOME, metavar="DIR", help="where the keys of paired calculators are (%(default)s)")
    a = ap.parse_args(argv)
    if a.pair or a.unpair:
        return a84pair.ask(a.pairs, forget=a.unpair)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(message)s")
    bridge = Bridge(RealScreen(), RealKeys(), load_hosts(a.allow), kept=Kept(os.path.expanduser("~/.local/share/arch84/indexes")), pairs=Pairs(a.pairs))
    bridge.link.pairing = a84pair.desk(bridge.pairs, a.pairs)
    from a84update import Updater
    bridge.updater = Updater(lambda url: bridge.http_get(url, MAXRELEASE))
    bridge.uninstaller = uninstall
    bridge.git_hosts.update(settings("git_hosts"))
    bridge.web_home.update(settings("web_home"))
    log.info("arch84-bridge %s, hosts: %s", VERSION, " ".join(sorted(bridge.hosts)))
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *x: stop.set())
    signal.signal(signal.SIGINT, lambda *x: stop.set())
    if a.keepalive:
        Keepalive(a.keepalive, press_keys, lambda: bridge.busy).start()
    quiet = 0
    failures = 0
    while not stop.is_set():
        try:
            busy = bridge.poll_once()
            failures = 0
        except BaseException as e:          # SystemExit: evo_usb.connect() exits when the calculator is absent
            if isinstance(e, KeyboardInterrupt):
                break
            failures += 1
            if isinstance(e, SystemExit):
                bridge.signed = False       # unplugged: the next one may be another
            if "NAK'd" in str(e):
                log.info("the calculator waits for a transfer that was cut off: ending that")
                try:
                    unstick()
                except BaseException as x:
                    log.warning("could not end it: %s", x)
            if failures in (1, 10, 100):
                log.warning("calculator link: %s (retrying)", e)
            stop.wait(min(30.0, 1.0 * failures))
            continue
        quiet = 0 if busy else quiet + 1
        if bridge.next is None:
            stop.wait(0.02 if quiet < 4 else a.interval if quiet < 30 else 1.5)    # idle for a while: look less often
    log.info("stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
