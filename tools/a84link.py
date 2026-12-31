"""The other end of the calculator's own network (native/netmod/link.c; docs/NETWORK_PLAN.md, "The frames"): packets in frames, and a router.

So far the router answers pings to its own address and nothing else: nothing gets to any network before the calculator has its firewall."""
import hashlib
import hmac
import os
import ipaddress
import struct

T_NET = 6
DATA, HELLO, WELCOME, NO, PAIR = 2, 3, 4, 5, 6
HEAD = struct.Struct(">BB8s8sIHH")      # kind, mask, the calculator's session, ours, counter, number of the first packet, number of the packet wanted next
TAG = 16
ROOM = 1786 - 7                         # characters of one USB message behind its own head (tools/a84bridge.py, usb_text)
MOST = (ROOM - 2 * 13) * 256 // 290 - 24 - TAG  # bytes of packets that always fit: averaged over all masks 34 of 256 bytes are doubled, so the best one is no worse
WAITS = 64                              # packets for the calculator that may wait: more are lost, as in any router
BURST = 8                               # frames before we look what has arrived
AGAIN = 0.5                             # seconds until what is not confirmed is sent again, at first

DOUBLE = bytes(b < 32 or b in (126, 127) for b in range(256))
CHANGE = [bytes(b ^ m for b in range(256)) for m in range(256)]


def masked(b):
    """-> the mask that makes these bytes the shortest in a USB message, which takes two characters for some, and what they become"""
    if len(b) < 400:
        return 0, b                     # (short enough in any case)
    count = [0] * 256
    for x in b:
        count[x] += 1
    seen = [(x, n) for x, n in enumerate(count) if n]
    m = min(range(256), key=lambda m: sum(n for x, n in seen if DOUBLE[x ^ m]))
    return m, b.translate(CHANGE[m])


def tag(key, way, plain):
    """way: b"u" from the calculator, b"d" to it. plain: the frame's payload without its tag"""
    body, h = plain[HEAD.size:], bytes(32)
    for i in range(0, len(body), 480):
        h = hashlib.sha256(h + body[i:i + 480]).digest()
    return hmac.new(key, way + plain[:1] + b"\0" + plain[2:HEAD.size] + len(body).to_bytes(4, "big") + h, "sha256").digest()[:TAG]


class Link:
    """One calculator. frame() takes what is on its screen, frames() gives what to send now; `packets` are for it, `got` is called with each of its own.
    pairs: {the calculator's name: (our name, key)}, 8, 8 and 32 bytes"""
    def __init__(self, build, got, pairs, random=os.urandom):
        self.build, self.got, self.pairs, self.random = build, got, pairs, random
        self.theirs = None              # its session
        self.met = False                # it has signed something in this session
        self.lost = self.refused = 0
        self.packets = []
        self.answer = self.hello = None # a frame that is no DATA; the last hello
        self.pairing = lambda: None     # the a84pair.Pairing that is allowed now

    def begin(self, theirs, name):
        self.theirs, self.mine = theirs, self.random(8)
        self.name, (self.us, self.key) = name, self.pairs[name]
        self.packets = []
        self.counter = self.first = self.want = self.seen = 0
        self.sent = 0                   # of self.packets: how many are on their way
        self.when, self.wait = 0.0, AGAIN
        self.met = self.say = False     # met: it has signed something in this session

    def no(self, theirs, why, counter):
        """-> was this frame a new one?"""
        new = self.answer != (theirs, why, counter)
        self.answer = theirs, why, counter
        self.refused += new
        self.tell = new
        return new

    def frame(self, payload):
        """-> was it a new one?"""
        if len(payload) < HEAD.size:
            return False
        payload = payload[:2] + payload[2:].translate(CHANGE[payload[1]])
        kind, _, theirs, mine, counter, no, want = HEAD.unpack_from(payload)
        if kind == HELLO and len(payload) == HEAD.size + 8:
            name = payload[HEAD.size:]
            if name not in self.pairs:
                return self.no(theirs, 1, counter)
            if theirs != self.theirs or self.pairs[name] != (self.us, self.key):    # (paired again meanwhile: another key)
                self.begin(theirs, name)
            new, self.hello = (theirs, counter) != self.hello, (theirs, counter)
            if new and not self.met:
                self.answer = WELCOME
            return new
        if kind == PAIR:
            p = self.pairing()
            if p is None:
                return self.no(theirs, 3, counter)
            new, self.hello = (theirs, counter) != self.hello, (theirs, counter)
            b = p.step(payload[HEAD.size:]) if new else None
            if b:
                self.answer, self.tell = (theirs, b, counter), True
            return new
        if kind != DATA or len(payload) < HEAD.size + TAG:
            return False
        if self.theirs and self.name not in self.pairs:
            self.theirs, self.packets = None, []            # (forgotten since)
        if theirs != self.theirs or mine != self.mine:
            return self.no(theirs, 2, counter)
        if not hmac.compare_digest(tag(self.key, b"u", payload[:-TAG]), payload[-TAG:]):
            self.refused += 1
            return False
        if counter <= self.seen:
            return False
        self.seen = counter
        self.met = True
        done = (want - self.first) & 0xFFFF
        if done and done <= self.sent:
            del self.packets[:done]
            self.first = want
            self.sent -= done
            self.wait = AGAIN
        body = payload[HEAD.size:-TAG]
        at = 0
        while at + 2 <= len(body):
            n = body[at] << 8 | body[at + 1]
            at += 2
            if not n or at + n > len(body):
                break
            self.say = True
            if no == self.want:
                self.want = (no + 1) & 0xFFFF
                self.got(body[at:at + n])
            no = (no + 1) & 0xFFFF
            at += n
        return True

    def put(self, packet):
        if self.theirs is None or len(self.packets) >= WAITS:
            self.lost += 1
        else:
            self.packets.append(packet)

    def one(self, first, body, kind=DATA):
        self.counter += 1
        plain = HEAD.pack(kind, 0, self.theirs, self.mine, self.counter, (self.first + first) & 0xFFFF, self.want) + body
        plain += tag(self.key, b"d", plain)
        m, rest = masked(plain[2:])
        return self.build(T_NET, self.counter & 0xFFFFFF, bytes((kind, m)) + rest)

    def frames(self, now):
        """-> what to send to the calculator now, each for one USB message"""
        a = self.answer
        if a == WELCOME:
            self.answer = None
            return [self.one(0, self.us, WELCOME)]
        if a and self.tell:
            self.tell = False
            return [self.build(T_NET, a[2] & 0xFFFFFF, HEAD.pack(PAIR if type(a[1]) is bytes else NO, 0, a[0], bytes(8), 0, 0, 0) + (a[1] if type(a[1]) is bytes else bytes((a[1],))))]
        if self.theirs is None or not self.met:
            return []
        if self.sent and now - self.when >= self.wait:
            self.sent = 0                               # not confirmed: again from there
            self.wait = min(4.0, self.wait * 2)
        out = []
        while self.sent < len(self.packets) and len(out) < BURST and self.sent < 6 * BURST:
            i, body = self.sent, b""
            while i < len(self.packets) and len(body) + 2 + len(self.packets[i]) <= MOST:
                body += len(self.packets[i]).to_bytes(2, "big") + self.packets[i]
                i += 1
            if i == self.sent:
                del self.packets[i]                     # (longer than any message can be)
                self.lost += 1
                continue
            out.append(self.one(self.sent, body))
            self.sent = i
            self.when = now
        if not out and self.say:
            out.append(self.one(self.sent, b""))
        self.say = False
        return out


def summed(b):
    """the checksum of the internet"""
    b += bytes(len(b) & 1)
    x = sum(struct.unpack(">%dH" % (len(b) // 2), b))
    while x >> 16:
        x = (x & 0xFFFF) + (x >> 16)
    return x ^ 0xFFFF


SHUT = [ipaddress.ip_network(n) for n in (
    "0.0.0.0/8", "10.0.0.0/8", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "172.16.0.0/12", "192.0.0.0/24", "192.0.2.0/24", "192.88.99.0/24", "192.168.0.0/16",
    "198.18.0.0/15", "198.51.100.0/24", "203.0.113.0/24", "224.0.0.0/3")]


def public(address, own=()):
    """may the calculator reach these 4 bytes through this computer? own: the addresses of this computer, which can be public ones"""
    a = ipaddress.IPv4Address(bytes(address))
    return bytes(address) not in own and not any(a in n for n in SHUT)


class Router:
    """10.84.0.1: answers pings. Everything else is for `world` (a84nat.Nat), or dropped and counted"""
    OWN, CALC = bytes((10, 84, 0, 1)), bytes((10, 84, 0, 2))

    def __init__(self, send):
        self.send = send
        self.answered = self.dropped = 0
        self.world = None

    def packet(self, p):
        if self.world and len(p) >= 28 and (p[16:20] != self.OWN or p[9] != 1):
            return self.world.packet(p)
        n = (p[0] & 15) * 4 if p else 0
        if (len(p) < 20 or p[0] >> 4 != 4 or n < 20 or len(p) < n + 8 or struct.unpack_from(">H", p, 2)[0] != len(p) or summed(p[:n])
                or p[12:16] != self.CALC or p[16:20] != self.OWN or p[9] != 1 or p[6] & 0x3F or p[7] or p[n] != 8 or p[n + 1] or summed(p[n:])):
            self.dropped += 1
            return
        body = b"\0\0\0\0" + p[n + 4:]
        body = body[:2] + summed(body).to_bytes(2, "big") + body[4:]
        head = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(body), self.answered & 0xFFFF, 0, 64, 1, 0, self.OWN, self.CALC)
        self.answered += 1
        self.send(head[:10] + summed(head).to_bytes(2, "big") + head[12:] + body)
