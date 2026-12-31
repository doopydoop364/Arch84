"""From the calculator's own network to the internet (docs/NETWORK_PLAN.md, "Through the computer"). The calculator does its TCP itself; its connections end here,
and this opens an ordinary one for each. Only Python's own library: nothing to install, no root, the same on every system, and one place, allowed(), that every
connection passes. The cable (a84link.Link) keeps the order and loses little, so the TCP here can be simple: go back to the first byte that is not confirmed."""
import logging
import os
import selectors
import socket
import struct
import threading
import time

from a84link import public, summed

log = logging.getLogger("arch84-bridge")
OWN, CALC = bytes((10, 84, 0, 1)), bytes((10, 84, 0, 2))
ICMP, TCP, UDP = 1, 6, 17
FIN, SYN, RST, PSH, ACK = 1, 2, 4, 8, 16
MSS = 1160                  # native/netmod/lwipopts.h
ROOM = 16384                # so much waits on either side of a connection
MANY = 16                   # connections, and as many others
AGAIN, TRIES = 3.0, 8       # not confirmed after so many seconds: send again, each time a little later, so often
OPENING, IDLE_TCP, HALF, IDLE_UDP = 30, 7200, 120, 120
M = 0xFFFFFFFF


def mine(address):
    """is this an address of this computer? Then a socket can be bound to it. (No list to read, and it is right after a VPN came or went)"""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.bind((socket.inet_ntoa(address), 0))
            return True
        except OSError:
            return False


def allowed(address):
    return public(address) and not mine(address)


def packet(proto, a, b, body, ident=0):
    if proto != ICMP:
        at = 16 if proto == TCP else 6
        c = summed(a + b + struct.pack(">BBH", 0, proto, len(body)) + body)
        body = body[:at] + struct.pack(">H", c or 0xFFFF) + body[at + 2:]
    h = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(body), ident & 0xFFFF, 0x4000, 64, proto, 0, a, b)
    return h[:10] + struct.pack(">H", summed(h)) + h[12:] + body


class Refused(Exception):
    pass


class Tcp:
    """one connection: the calculator's side is made here, the other one is a socket"""
    def __init__(self, nat, key, seq, mss):
        self.nat, (self.port, self.to, self.dport) = nat, key
        self.got = seq + 1 & M                  # next byte of the calculator
        self.first = self.next = struct.unpack(">I", nat.random(4))[0]      # first byte that is not confirmed, next one to send
        self.mss, self.window = max(1, min(mss, MSS)), 0
        self.up, self.down = bytearray(), bytearray()       # to the internet; to the calculator, from `first` on
        self.open = self.ended = self.closed = self.shut = False    # connected; the calculator's end came; the other one's; and that was passed on
        self.tell, self.tries, self.sent, self.seen = False, 0, 0, nat.clock()
        if self.to == OWN:                      # a service of the bridge: a thread at the other end of a pair of sockets
            self.s, far = socket.socketpair()
            threading.Thread(target=nat.services[self.dport], args=(far,), daemon=True).start()
        else:
            self.s = nat.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.s.setblocking(False)
        if self.to != OWN:
            self.s.connect_ex((socket.inet_ntoa(self.to), self.dport))

    def put(self, flags, seq, data=b"", more=b""):
        self.tell = False
        self.nat.out(TCP, self.to, struct.pack(">HHIIBBHHH", self.dport, self.port, seq & M, self.got, (20 + len(more)) // 4 << 4, flags | ACK, max(0, ROOM - len(self.up)), 0, 0) + more + data)

    def fail(self):
        self.put(RST, self.next)
        self.end()

    def end(self):
        self.s.close()
        self.nat.flows.pop((self.port, self.to, self.dport), None)

    def packet(self, seq, ack, flags, window, data):
        self.seen = self.nat.clock()
        if flags & RST:
            if (seq - self.got & M) < ROOM:
                self.end()
            return
        if flags & SYN:                         # again: our answer got lost, or is still to come
            if self.open:
                self.next, self.sent = self.first, 0
            return
        if not flags & ACK or not self.open:
            return
        n = ack - self.first & M
        if n and n <= (self.next - self.first & M):
            if self.hello:
                self.hello, n, self.first = False, n - 1, self.first + 1 & M
            last = n > len(self.down)           # (our end has a number too)
            self.first = ack
            del self.down[:n]
            self.tries, self.sent = 0, self.seen
            if last:
                self.done = True
        self.window = window
        if not window:
            self.tries = 0                      # (it is there, it only has no room)
        skip = self.got - seq & M               # what we have already
        if skip > M >> 1:                       # something before it is missing
            self.tell = True
            return
        if data or flags & FIN:
            self.tell = True
        if skip < len(data) and not self.ended:
            new = data[skip:][:ROOM - len(self.up)]
            self.up += new
            self.got = self.got + len(new) & M
        if flags & FIN and not self.ended and self.got == (seq + len(data) & M):
            self.got = self.got + 1 & M
            self.ended = True

    hello = True                                # our SYN is not confirmed
    done = False                                # our end is

    def wants(self):
        r = self.open and not self.closed and len(self.down) < ROOM
        return r, not self.open or bool(self.up)

    def turn(self, r, w, now):
        if not self.open:
            if w:
                if self.s.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR):
                    return self.fail()
                self.open = True
            elif now - self.seen > OPENING:
                return self.fail()
            else:
                return
        try:
            if r:
                b = self.s.recv(ROOM - len(self.down))
                self.down += b
                self.closed = not b
                self.seen = now
            if self.up and w:
                n = self.s.send(self.up)
                full = ROOM - len(self.up) < MSS
                del self.up[:n]
                self.tell = self.tell or full       # there is room again
            if self.ended and not self.up and not self.shut:
                self.shut = True
                self.s.shutdown(socket.SHUT_WR)
        except (BlockingIOError, InterruptedError):
            pass
        except OSError:
            return self.fail()
        if now - self.seen > (HALF if self.ended or self.closed else IDLE_TCP):
            return self.fail()
        if self.done and self.ended:
            if self.tell:
                self.put(0, self.next)
            return self.end()
        if self.next != self.first and now - self.sent > AGAIN * (1 + self.tries):
            self.tries += 1
            if self.tries > TRIES:
                return self.fail()
            self.next = self.first
        if self.hello:
            if self.next == self.first:
                self.sent = now
                self.put(SYN, self.first, b"", struct.pack(">BBH", 2, 4, MSS))
                self.next = self.first + 1 & M
            return
        while self.nat.room():
            at = self.next - self.first & M
            left = self.window - at
            # (a window of 0: one byte now and then, else nobody would hear that there is room again)
            if left <= 0 and not at and self.down and now - self.sent > AGAIN:
                left = 1
            b = bytes(self.down[at:at + min(self.mss, max(left, 0))])
            end = self.closed and at + len(b) == len(self.down) and not self.done
            if not b and not end:
                break
            if self.next == self.first:
                self.sent = now
            self.put((PSH if b else 0) | (FIN if end else 0), self.next, b)
            self.next = self.next + len(b) + end & M
            if end:
                break
        if self.tell:
            self.put(0, self.next)


class Other:
    """UDP and ping: a socket for each pair of ports"""
    def __init__(self, nat, key, proto):
        self.nat, (self.port, self.to, self.dport), self.proto, self.seen = nat, key, proto, nat.clock()
        self.s = nat.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP if proto == ICMP else 0)
        self.s.setblocking(False)
        self.s.connect((socket.inet_ntoa(self.to), self.dport or 1))

    def send(self, data):
        self.seen = self.nat.clock()
        try:
            self.s.send(data)
        except OSError:
            pass                                # lost, as it can be with these

    def wants(self):
        return self.nat.room(), False

    def end(self):
        self.s.close()
        self.nat.flows.pop((self.proto, self.port, self.to, self.dport), None)

    def turn(self, r, w, now):
        if r:
            try:
                b = self.s.recv(2048)
            except OSError:
                b = b""
            if self.proto == UDP and b and len(b) <= 1172:
                self.nat.out(UDP, self.to, struct.pack(">HHHH", self.dport, self.port, 8 + len(b), 0) + b)
            if self.proto == ICMP:
                b = b[20:] if b[:1] == b"\x45" else b       # (macOS gives the head too)
                if b[:2] == b"\0\0" and 8 <= len(b) <= 1180:
                    b = b"\0\0\0\0" + struct.pack(">H", self.port) + b[6:]          # (the system had put in a number of its own)
                    self.nat.out(ICMP, self.to, b[:2] + struct.pack(">H", summed(b)) + b[4:])
        if now - self.seen > IDLE_UDP:
            self.end()


class Nat:
    """send(packet): towards the calculator. room(): may more wait for the cable? allowed(4 bytes): may it go there?"""
    def __init__(self, send, room=lambda: True, allowed=allowed, clock=time.monotonic, random=None, look=socket.getaddrinfo):
        self.send, self.room, self.allowed, self.clock, self.look, self.random = send, room, allowed, clock, look, random or os.urandom
        self.socket = socket.socket
        self.flows = {}
        self.services = {}                      # of the computer itself (OWN): {port: function(socket)}, called in a thread
        self.answers, self.asking = [], 0       # of the threads that look up names
        self.ident = self.refused = 0

    def out(self, proto, a, body):
        self.ident += 1
        self.send(packet(proto, a, CALC, body, self.ident))

    def clear(self):
        for f in list(self.flows.values()):
            f.end()
        self.answers, self.asking = [], 0       # (a new list: a thread that comes later writes into the old one)

    def packet(self, p):
        """one of the calculator. The same rules as its firewall (native/netmod/wall.c), looked at again"""
        try:
            self.take(p)
        except Refused as e:
            self.refused += 1
            log.debug("not passed on: %s", e)
        except OSError as e:
            log.info("network: %s", e)

    def take(self, p):
        if len(p) < 28 or p[0] != 0x45 or struct.unpack_from(">H", p, 2)[0] != len(p) or struct.unpack_from(">H", p, 6)[0] & 0xBFFF or summed(p[:20]) or p[12:16] != CALC:
            raise Refused("not a whole packet of the calculator")
        proto, to, b = p[9], bytes(p[16:20]), bytes(p[20:])
        if proto == TCP and len(b) < 20 or proto not in (TCP, UDP, ICMP):
            raise Refused("protocol %d" % proto)
        if summed(b if proto == ICMP else p[12:20] + struct.pack(">BBH", 0, proto, len(b)) + b):
            raise Refused("damaged")
        port, dport = struct.unpack_from(">HH", b)
        if to == OWN:
            if proto == UDP and dport == 53 and len(b) == struct.unpack_from(">H", b, 4)[0]:
                return self.name(port, b[8:])
            if proto != TCP:
                raise Refused("the computer itself")
            if dport not in self.services:
                return self.reset(to, port, dport, b)
        if proto == ICMP:
            if b[:2] != b"\x08\0":
                raise Refused("a ping only")
            port, dport = struct.unpack_from(">H", b, 4)[0], 0
        key = (port, to, dport) if proto == TCP else (proto, port, to, dport)
        f = self.flows.get(key)
        if f is None:
            if proto == TCP and (b[13] & (SYN | ACK | RST | FIN)) != SYN:
                return self.reset(to, port, dport, b)
            if not dport and proto != ICMP or to != OWN and not self.allowed(to):
                raise Refused("%s port %d" % (socket.inet_ntoa(to), dport))
            same = [x for x in self.flows.values() if isinstance(x, Tcp) == (proto == TCP)]
            if len(same) >= MANY:
                if proto == TCP:
                    return self.reset(to, port, dport, b)
                min(same, key=lambda x: x.seen).end()
            f = self.flows[key] = Tcp(self, key, struct.unpack_from(">I", b, 4)[0], self.mss(b)) if proto == TCP else Other(self, key[1:], proto)
            log.log(logging.DEBUG if to == OWN else logging.INFO, "network: %s %s port %d", {TCP: "TCP", UDP: "UDP", ICMP: "ping"}[proto], socket.inet_ntoa(to), dport)
        if proto != TCP:
            return f.send(b[8:] if proto == UDP else b)
        n = (b[12] >> 4) * 4
        if 20 <= n <= len(b):
            f.packet(*struct.unpack_from(">II", b, 4), b[13], struct.unpack_from(">H", b, 14)[0], b[n:])

    @staticmethod
    def mss(b):
        at, end = 20, min(len(b), (b[12] >> 4) * 4)
        while at + 1 < end and b[at]:
            if b[at] == 1:
                at += 1
                continue
            if b[at] == 2 and b[at + 1] == 4 and at + 4 <= end:
                return struct.unpack_from(">H", b, at + 2)[0]
            at += max(2, b[at + 1])
        return 536

    def reset(self, to, port, dport, b):
        seq, ack = struct.unpack_from(">II", b, 4)
        if b[13] & RST:
            return
        n = len(b) - (b[12] >> 4) * 4 + bool(b[13] & SYN) + bool(b[13] & FIN)
        self.out(TCP, to, struct.pack(">HHIIBBHHH", dport, port, ack if b[13] & ACK else 0, seq + n & M, 0x50, RST | ACK, 0, 0, 0))

    # ---- names: asked with the system's own means, so it knows what the computer knows. Only addresses that may be reached are told
    def name(self, port, q):
        if len(q) < 17 or q[2] & 0xF8 or struct.unpack_from(">H", q, 4)[0] != 1:
            raise Refused("not a question for a name")
        at, parts = 12, []
        while at < len(q) and q[at]:
            if q[at] > 63:
                raise Refused("not a name")
            parts.append(q[at + 1:at + 1 + q[at]])
            at += 1 + q[at]
        if at + 5 > len(q) or at > 266:
            raise Refused("not a name")
        kind = q[at + 1:at + 5]
        question, host = q[12:at + 5], b".".join(parts)

        def answer(code, found=()):
            self.out(UDP, OWN, (lambda d: struct.pack(">HHHH", 53, port, 8 + len(d), 0) + d)(
                q[:2] + struct.pack(">HHHHH", 0x8180 | code, 1, len(found), 0, 0) + question + b"".join(b"\xc0\x0c\0\1\0\1\0\0\0\x3c\0\4" + a for a in found)))
        if kind != b"\0\1\0\1":
            return answer(0)                    # (only IPv4 addresses are known)
        if self.asking >= 4 or not all(33 <= c < 127 for c in host):
            return answer(2)
        self.asking += 1
        answers = self.answers

        def ask():
            try:
                found, code = [socket.inet_aton(x[4][0]) for x in self.look(host.decode(), None, socket.AF_INET, socket.SOCK_STREAM)][:8], 0
            except (OSError, UnicodeError) as e:
                found, code = [], 3 if getattr(e, "errno", 0) == socket.EAI_NONAME else 2
            answers.append((answer, code, found))
        threading.Thread(target=ask, daemon=True).start()

    def turn(self):
        """what came from the internet, and the clock. Never waits"""
        now = self.clock()
        while self.answers:
            answer, code, found = self.answers.pop(0)
            self.asking -= 1
            answer(code, [a for a in found if self.allowed(a)])
        with selectors.DefaultSelector() as p:
            for f in self.flows.values():
                r, w = f.wants()
                if r or w:
                    p.register(f.s, (selectors.EVENT_READ if r else 0) | (selectors.EVENT_WRITE if w else 0), f)
            ready = {k.data: e for k, e in p.select(0)} if self.flows else {}
        for f in list(self.flows.values()):
            e = ready.get(f, 0)
            f.turn(bool(e & selectors.EVENT_READ), bool(e & selectors.EVENT_WRITE), now)
