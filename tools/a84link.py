"""The other end of the calculator's own network (native/netmod/link.c; docs/NETWORK_PLAN.md, "The frames"): packets in frames, and a router.

So far the router answers pings to its own address and nothing else: nothing gets to any network before the calculator has its firewall."""
import os
import struct

T_NET = 6
VERSION = 1
HEAD = struct.Struct(">BB8s8sIHH")      # version, mask, the calculator's session, ours, counter, number of the first packet, number of the packet wanted next
ROOM = 1786 - 7                         # characters of one USB message behind its own head (tools/a84bridge.py, usb_text)
MOST = (ROOM - 2 * 13) * 256 // 290 - 24        # bytes of packets that always fit: averaged over all masks 34 of 256 bytes are doubled, so the best one is no worse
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


class Link:
    """One calculator. frame() takes what is on its screen, frames() gives what to send now; `packets` are for it, `got` is called with each of its own."""
    def __init__(self, build, got, random=os.urandom):
        self.build, self.got, self.random = build, got, random
        self.theirs = None              # its session
        self.lost = 0
        self.packets = []

    def begin(self, theirs):
        self.theirs, self.mine = theirs, self.random(8)
        self.packets = []
        self.counter = self.first = self.want = self.seen = 0
        self.sent = 0                   # of self.packets: how many are on their way
        self.when, self.wait = 0.0, AGAIN
        self.say = True

    def frame(self, payload):
        """-> was it a new one?"""
        if len(payload) < HEAD.size or payload[0] != VERSION:
            return False
        payload = payload[:2] + payload[2:].translate(CHANGE[payload[1]])
        _, _, theirs, mine, counter, no, want = HEAD.unpack_from(payload)
        if theirs != self.theirs:
            self.begin(theirs)
        if mine != self.mine:
            # it does not know us yet (or only the bridge before this one): it hears our session, and nothing in here counts
            new, self.seen = counter != self.seen, counter
            self.say = self.say or new
            return new
        if counter <= self.seen:
            return False
        self.seen = counter
        done = (want - self.first) & 0xFFFF
        if done and done <= self.sent:
            del self.packets[:done]
            self.first = want
            self.sent -= done
            self.wait = AGAIN
        body = payload[HEAD.size:]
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

    def one(self, first, some):
        self.counter += 1
        self.say = False
        body = b"".join(len(p).to_bytes(2, "big") + p for p in some)
        plain = struct.pack(">8s8sIHH", self.theirs, self.mine, self.counter, (self.first + first) & 0xFFFF, self.want) + body
        m, plain = masked(plain)
        return self.build(T_NET, self.counter & 0xFFFFFF, bytes((VERSION, m)) + plain)

    def frames(self, now):
        """-> what to send to the calculator now, each for one USB message"""
        if self.theirs is None or not self.seen:
            return []
        if self.sent and now - self.when >= self.wait:
            self.sent = 0                               # not confirmed: again from there
            self.wait = min(4.0, self.wait * 2)
        out = []
        while self.sent < len(self.packets) and len(out) < BURST and self.sent < 6 * BURST:
            i, n = self.sent, 0
            while i < len(self.packets) and n + 2 + len(self.packets[i]) <= MOST:
                n += 2 + len(self.packets[i])
                i += 1
            if i == self.sent:
                del self.packets[i]                     # (longer than any message can be)
                self.lost += 1
                continue
            out.append(self.one(self.sent, self.packets[self.sent:i]))
            self.sent = i
            self.when = now
        if not out and self.say:
            out.append(self.one(self.sent, []))
        return out


def summed(b):
    """the checksum of the internet"""
    b += bytes(len(b) & 1)
    x = sum(struct.unpack(">%dH" % (len(b) // 2), b))
    while x >> 16:
        x = (x & 0xFFFF) + (x >> 16)
    return x ^ 0xFFFF


class Router:
    """10.84.0.1: answers pings. Everything else is dropped and counted."""
    OWN, CALC = bytes((10, 84, 0, 1)), bytes((10, 84, 0, 2))

    def __init__(self, send):
        self.send = send
        self.answered = self.dropped = 0

    def packet(self, p):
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
