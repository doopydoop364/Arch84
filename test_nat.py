# tools/a84nat.py: the calculator's connections end in the bridge. Here with a small TCP of its own as the calculator, and servers on this computer
import os
import random
import socket
import struct
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "tools"))
import a84link
import a84nat
from a84nat import ACK, CALC, FIN, ICMP, M, OWN, RST, SYN, TCP, UDP, packet, summed

HERE = bytes((127, 0, 0, 1))
FAR = bytes((1, 1, 1, 1))


def tcp(port, to, dport, seq, ack, flags, data=b"", window=4640, more=b""):
    return packet(TCP, CALC, to, struct.pack(">HHIIBBHHH", port, dport, seq & M, ack & M, (20 + len(more)) // 4 << 4, flags, window, 0, 0) + more + data)


def udp(port, to, dport, data):
    return packet(UDP, CALC, to, struct.pack(">HHHH", port, dport, 8 + len(data), 0) + data)


def ping(to, number, data=b"hello"):
    b = struct.pack(">BBHHH", 8, 0, 0, number, 1) + data
    return packet(ICMP, CALC, to, b[:2] + struct.pack(">H", summed(b)) + b[4:])


class Client:
    """the calculator's end of a connection; go(): one look of the bridge"""
    def __init__(self, test, dport, to=HERE, port=4000, loss=0.0, rnd=None):
        self.t, self.dport, self.to, self.port, self.loss, self.rnd = test, dport, to, port, loss, rnd or random.Random(1)
        self.seq = self.una = 0xFFFFFF00            # (it goes past 2^32 soon)
        self.ack, self.got, self.queue = 0, b"", b""
        self.up = self.reset = self.ended = self.fin = self.fined = False
        self.window = 4640
        self.send(SYN, more=struct.pack(">BBH", 2, 4, 1160))

    def send(self, flags, data=b"", seq=None, more=b""):
        if self.rnd.random() >= self.loss:
            self.t.nat.packet(tcp(self.port, self.to, self.dport, self.seq if seq is None else seq, self.ack, flags, data, self.window, more))

    def take(self, p):
        self.t.assertEqual((summed(p[:20]), p[12:20]), (0, self.to + CALC))
        b = p[20:]
        self.t.assertEqual(summed(p[12:20] + struct.pack(">BBH", 0, TCP, len(b)) + b), 0)
        port, me, seq, ack, n, flags = struct.unpack_from(">HHIIBB", b)
        self.t.assertEqual((port, me), (self.dport, self.port))
        data = b[(n >> 4) * 4:]
        if self.rnd.random() < self.loss:
            return
        if flags & RST:
            self.reset = True
        elif flags & SYN:
            if not self.up:
                self.up, self.ack, self.una = True, seq + 1 & M, ack
                self.seq = ack
            self.send(ACK)
        elif self.up:
            done = ack - self.una & M
            if 0 < done <= len(self.queue) + 1:
                self.fined = done > len(self.queue)
                self.queue, self.una = self.queue[done:], ack
            if data or flags & FIN:
                if data and not self.window:        # (somebody only looks whether there is room again)
                    self.t.assertEqual(len(data), 1)
                elif seq == self.ack:
                    self.t.assertLessEqual(len(data), self.window)
                    self.got += data
                    self.ended = bool(flags & FIN)
                    self.ack = seq + len(data) + self.ended & M
                self.send(ACK, b"", self.una)

    def go(self):
        if not self.up and not self.reset:
            self.send(SYN, more=struct.pack(">BBH", 2, 4, 1160))
        elif self.up and (self.queue or self.fin and not self.fined):
            for i in range(0, len(self.queue), 1160):
                self.send(ACK, self.queue[i:i + 1160], self.una + i)
            if self.fin and not self.fined:
                self.send(ACK | FIN, b"", self.una + len(self.queue))
        self.t.turn()


class NatTests(unittest.TestCase):
    def setUp(self):
        self.ms, self.sent, self.waiting = 0.0, [], []
        self.nat = a84nat.Nat(self.sent.append, lambda: len(self.sent) < 8, lambda a: a == HERE, lambda: self.ms, random.Random(2).randbytes, self.look)
        self.addCleanup(self.nat.clear)
        self.clients = []

    def look(self, host, *_):
        if host == "slow.org":
            time.sleep(0.2)
        if host == "none.org":
            raise socket.gaierror(socket.EAI_NONAME, "no")
        return [(0, 0, 0, "", (a, 0)) for a in {"here.org": ["127.0.0.1", "192.168.1.1", "1.1.1.1"], "home.org": ["192.168.1.1"], "slow.org": ["127.0.0.1"]}[host]]

    def server(self, serve):
        s = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(s.close)

        def run():
            try:
                while True:
                    c = s.accept()[0]
                    with c:
                        serve(c)
            except OSError:
                pass
        threading.Thread(target=run, daemon=True).start()
        return s.getsockname()[1]

    def client(self, *a, **k):
        c = Client(self, *a, **k)
        self.clients.append(c)
        return c

    def turn(self, step=1.0):
        self.ms += step
        self.nat.turn()
        now, self.sent[:] = list(self.sent), []
        for p in now:
            for c in self.clients:
                if p[9] == TCP and struct.unpack_from(">HH", p, 20) == (c.dport, c.port):
                    c.take(p)
        return now

    def until(self, what, c, seconds=20):
        t = time.time()
        while not what():
            self.assertLess(time.time() - t, seconds)
            c.go()
            time.sleep(0.001)

    def test_there_and_back(self):
        heard = []

        def serve(c):
            b = b""
            while not b.endswith(b"END"):
                b += c.recv(5000)
            heard.append(b)
            c.sendall(b[::-1])
        port = self.server(serve)
        for loss in (0.0, 0.3):
            data = random.Random(5).randbytes(30000) + b"END"
            c = self.client(port, HERE, 4000 + int(loss * 10), loss)
            c.queue = data[:4000]
            rest = data[4000:]
            while rest or c.queue:
                if len(c.queue) < 3000:
                    c.queue += rest[:1500]
                    rest = rest[1500:]
                self.until(lambda n=len(c.queue): len(c.queue) < n or not c.queue, c)
            self.until(lambda: c.ended, c)
            c.fin = True
            self.until(lambda: not self.nat.flows, c)
            self.assertEqual((heard.pop() == data, c.got == data[::-1], c.reset), (True, True, False))

    def test_the_calculator_ends_first(self):
        def serve(c):
            n = 0
            while b := c.recv(1000):
                n += len(b)
            c.sendall(b"%d" % n)
        c = self.client(self.server(serve))
        c.queue, c.fin = b"x" * 2500, True
        self.until(lambda: c.ended, c)
        self.assertEqual(c.got, b"2500")
        self.until(lambda: not self.nat.flows, c)

    def test_a_calculator_without_room(self):
        c = self.client(self.server(lambda s: s.sendall(b"y" * 9000)))
        self.until(lambda: c.got, c)
        c.window = 0
        c.send(ACK)
        n = len(c.got)
        for i in range(60):                         # a minute without room: now and then one byte is tried, and nobody gives up
            self.turn()
            time.sleep(0.001)
        c.window = 4640
        self.assertEqual((len(c.got), len(self.nat.flows)), (n, 1))
        c.send(ACK)
        self.until(lambda: c.ended, c)
        self.assertEqual(c.got, b"y" * 9000)

    def test_nobody_there(self):
        with socket.create_server(("127.0.0.1", 0)) as s:
            port = s.getsockname()[1]
        c = self.client(port)
        self.until(lambda: c.reset, c)
        self.assertEqual(self.nat.flows, {})
        self.nat.packet(tcp(5000, HERE, port, 7, 9, ACK, b"old"))       # a connection nobody knows
        self.assertEqual(self.sent.pop()[33] & RST, RST)
        self.nat.packet(tcp(5000, HERE, port, 7, 9, RST))
        self.nat.packet(tcp(5000, OWN, 22, 7, 0, SYN))                  # nothing of the computer itself
        self.assertEqual((len(self.sent), self.sent[0][33] & RST, self.nat.flows), (1, RST, {}))

    def test_a_calculator_that_is_gone(self):
        port = self.server(lambda s: (s.sendall(b"z" * 100), s.recv(1)))
        c = self.client(port)
        self.until(lambda: c.up, c)
        self.clients.clear()                        # (its battery is empty)
        for i in range(300):
            self.turn()
            time.sleep(0.0005)
        self.assertEqual(self.nat.flows, {})

    def test_clear(self):
        c = self.client(self.server(lambda s: s.recv(1)))
        self.until(lambda: c.up, c)
        s = next(iter(self.nat.flows.values())).s
        self.nat.clear()
        self.assertEqual((self.nat.flows, s.fileno()), ({}, -1))

    def test_too_many(self):
        port = self.server(lambda s: s.recv(1))
        for i in range(20):
            self.nat.packet(tcp(5000 + i, HERE, port, 7, 0, SYN))
        self.assertEqual((len(self.nat.flows), len(self.sent)), (16, 4))
        for i in range(20):
            self.nat.packet(udp(6000 + i, HERE, port, b"x"))
        self.assertEqual(len(self.nat.flows), 32)

    def test_udp(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            s.settimeout(5)
            port = s.getsockname()[1]
            self.nat.packet(udp(4001, HERE, port, b"hello"))
            data, who = s.recvfrom(100)
            s.sendto(data[::-1], who)
            s.sendto(b"x" * 1400, who)              # (too long for the cable)
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
                other.sendto(b"not asked", who)
            time.sleep(0.05)
            got = self.turn() + self.turn() + self.turn()
            self.assertEqual([p[20:24] + p[28:] for p in got], [struct.pack(">HH", port, 4001) + b"olleh"])
            self.ms += 200
            self.turn()
            self.assertEqual(self.nat.flows, {})

    def test_ping(self):
        try:
            socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP).close()
        except OSError:
            self.skipTest("this system lets no user ping")
        self.nat.packet(ping(HERE, 77))
        time.sleep(0.05)
        p, = self.turn()
        self.assertEqual((p[20:22], summed(p[20:]), p[24:]), (b"\0\0", 0, struct.pack(">HH", 77, 1) + b"hello"))

    def ask(self, host, kind=1, number=b"\x12\x34"):
        q = number + b"\1\0\0\1\0\0\0\0\0\0" + b"".join(bytes((len(x),)) + x for x in host.encode().split(b".")) + struct.pack(">BHH", 0, kind, 1)
        self.nat.packet(udp(4002, OWN, 53, q))
        for i in range(500):
            for p in self.turn(0):
                b = p[28:]
                self.assertEqual((p[12:24], b[:2], b[12:len(q)]), (OWN + CALC + struct.pack(">HH", 53, 4002), number, q[12:]))
                rest, n = b[len(q):], b[7]
                self.assertEqual(len(rest), 16 * n)
                return b[3] & 15, [rest[16 * i + 12:16 * i + 16] for i in range(n)]
            time.sleep(0.002)

    def test_names(self):
        self.assertEqual(self.ask("here.org"), (0, [HERE]))                 # only what may be reached
        self.assertEqual(self.ask("home.org"), (0, []))
        self.assertEqual((self.ask("none.org"), self.ask("here.org", 28), self.ask("a b.org")), ((3, []), (0, []), (2, [])))
        for q in (b"", b"\0" * 20, b"\1\2\1\0\0\1\0\0\0\0\0\0\xc0\x0c\0\1\0\1", b"\1\2\1\0\0\1\0\0\0\0\0\0\x3fabc", b"\1\2\x81\0\0\1\0\0\0\0\0\0\1a\0\0\1\0\1"):
            self.nat.packet(udp(4002, OWN, 53, q))
        self.assertEqual(self.sent, [])

    def test_an_answer_of_before(self):
        q = b"\1\2\1\0\0\1\0\0\0\0\0\0\4slow\3org\0\0\1\0\1"
        self.nat.packet(udp(4002, OWN, 53, q))
        self.nat.clear()
        time.sleep(0.3)
        self.assertEqual(self.turn(), [])

    def test_only_where_it_may_go(self):
        nat = a84nat.Nat(self.sent.append)          # with the real rule; no socket may be made
        nat.socket = lambda *a: self.fail("connects")
        for to in ("127.0.0.1", "10.0.0.68", "10.84.0.3", "192.168.1.1", "172.16.0.1", "169.254.169.254", "100.100.1.1", "224.0.0.1", "255.255.255.255", "0.0.0.0"):
            to = socket.inet_aton(to)
            for p in (tcp(4000, to, 80, 1, 0, SYN), udp(4000, to, 53, b"x"), ping(to, 5)):
                nat.packet(p)
        self.assertEqual((self.sent, nat.refused), ([], 30))
        for a in (HERE, socket.inet_aton("0.0.0.0")):
            self.assertTrue(a84nat.mine(a))
        self.assertFalse(a84nat.mine(FAR))
        old, a84nat.mine = a84nat.mine, lambda a: a == FAR      # (a computer that has a public address itself)
        self.addCleanup(setattr, a84nat, "mine", old)
        nat.packet(tcp(4000, FAR, 80, 1, 0, SYN))
        self.assertEqual((self.sent, nat.flows), ([], {}))

    def test_rubbish(self):
        port = self.server(lambda s: s.recv(1))
        rnd = random.Random(3)
        good = [tcp(4000, HERE, port, 7, 0, SYN), udp(4000, OWN, 53, b"\1\2\1\0\0\1\0\0\0\0\0\0\4here\3org\0\0\1\0\1"), tcp(4000, HERE, port, 8, 9, ACK, b"data"), ping(HERE, 5)]
        ports = set()
        for i in range(6000):
            b = bytearray(rnd.choice(good))
            for k in range(rnd.randrange(3)):
                b[rnd.randrange(20, len(b))] = rnd.randrange(256)
            body = bytes(b[20:rnd.choice((len(b), len(b), rnd.randrange(20, len(b))))])
            if b[9] == ICMP and len(body) > 3:
                body = body[:2] + b"\0\0" + body[4:]
                body = body[:2] + struct.pack(">H", summed(body)) + body[4:]
            if len(body) >= 18 and b[9] == TCP:     # (to that server only: a changed port could be any program here)
                body = body[:2] + struct.pack(">H", port) + body[4:]
            elif b[9] == UDP and len(body) >= 8:
                body = body[:2] + b"\0\x35" + body[4:]
            elif b[9] == TCP or len(body) < 8:
                continue
            self.nat.packet(packet(b[9], CALC, bytes(b[16:20]), body))
            self.nat.packet(bytes(rnd.randbytes(rnd.randrange(60))))
            self.nat.packet(bytes(b))
            if i % 20 == 0:
                self.turn(0.1)
        self.assertLessEqual(len(self.nat.flows), 32)


class BridgeTests(unittest.TestCase):
    def test_router(self):
        sent = []
        r = a84link.Router(sent.append)
        r.world = type("W", (), {"packet": lambda self, p: sent.append("world")})()
        r.packet(ping(OWN, 5))
        r.packet(ping(FAR, 5))
        r.packet(udp(4000, OWN, 53, b"x"))
        self.assertEqual((sent[0][12:20], sent[1:]), (OWN + CALC, ["world", "world"]))

    def test_a_new_session_ends_the_old_connections(self):
        import a84bridge
        b = a84bridge.Bridge(None, None)
        cleared = []
        b.world.clear = lambda: cleared.append(1)
        for theirs in (None, b"a", b"a", b"b", None):
            b.link.theirs = theirs
            b.link.frame, b.link.frames = lambda p: True, lambda now: []
            b.carry(b"")
        self.assertEqual(len(cleared), 3)


if __name__ == "__main__":
    unittest.main()
