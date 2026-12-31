# A84IP: the calculator's own network (Arch84 module, lazily loaded). TCP/IP is C code of its own (native/netmod, called with time.net);
# this only carries its frames: what NET_OUT gives is drawn, what usb_frame finds goes to NET_IN. Nothing in here looks into them.
# And it cannot make one: they are signed, and the key stays in C (native/netmod/link.c, pair.c). docs/NETWORK_PLAN.md.
import time
from A84FS import TI, ms_since, now_ms
from A84CD import BUSY, HELD, UNSIGNED
from A84NS import CANCEL, NetError
import A84NT
import A84NU

NET_WAIT, NET_SHUT, NET_CUT = -2, -5, -6
NET_UP, NET_IN, NET_OUT, NET_STATE, NET_PING, NET_PONG, NET_PAIR, NET_WHO, NET_FORGET = 1, 2, 3, 4, 5, 6, 7, 8, 9
NET_LOOK, NET_FOUND, NET_OPEN, NET_WRITE, NET_READ, NET_END, NET_LEFT = 10, 11, 12, 13, 14, 15, 16
WALL = "the firewall does not let it out: not a public address"
HOST = (10, 84, 0, 2)
GATE = (10, 84, 0, 1)


def address(s):
    # "10.84.0.1" -> its 4 numbers, or None
    p = s.split(".")
    if len(p) != 4:
        return None
    for x in p:
        if not x.isdigit() or len(x) > 3 or int(x) > 255:
            return None
    return tuple([int(x) for x in p])


class NotHere(NetError):
    # no signed link with this computer, and nothing was sent yet
    pass


class Net:
    # while it is up it has the strip and the USB messages for itself
    def __init__(self, sh):
        if not hasattr(time, "net"):
            raise NetError("only Arch84 in flash has a network of its own")
        A84NT.free(sh)
        self.sh = sh
        self.buf = bytearray(2880)      # a frame, up or down: the strip holds 2,860 bytes
        BUSY.append("net")
        try:
            if time.net(NET_UP, bytearray(HOST + GATE)):
                raise NetError("the network does not start")
        except OSError:
            BUSY.remove("net")
            raise NetError("this Arch84 came without the network part")
        except BaseException:
            self.close()
            raise

    def close(self):
        time.net()
        if "net" in BUSY:
            BUSY.remove("net")
        A84NU.show(self.sh)

    def turn(self):
        # once around: a key (this is also when the calculator takes the next message), a frame that came, or one that goes
        sh = self.sh
        if hasattr(sh.term, "job"):
            A84NU.nap(0)
        elif sh.term.ti.get_key(0) == CANCEL:
            raise NetError("cancelled")
        if TI.usb_frame(self.buf):
            time.net(NET_IN, self.buf)
        elif time.net(NET_OUT, self.buf) > 0:
            TI.bar(self.buf)            # (False: something covers it. What nobody confirms comes again by itself)
        else:
            sh.k.tick()

    def until(self, what, number, ready, seconds):
        # turns until time.net(what) says something in `ready`; -> that, or None
        t0 = now_ms()
        while ms_since(t0) < seconds * 1000:
            self.turn()
            r = time.net(what, bytearray((number,)))
            if r in ready:
                return r

    def connect(self):
        r = self.until(NET_STATE, 0, (0, 2, 3), 8)
        if r != 3:
            if r is None:
                UNSIGNED[0] = now_ms()
            raise NotHere("no answer from the bridge: is arch84-bridge running on the computer?" if r is None else
                          "not paired with this computer: sudo net pair")

    def find(self, name):
        # -> the address of a name, or of "1.2.3.4"
        who = address(name)
        if who:
            return who
        if time.net(NET_LOOK, bytearray(name.encode())):
            raise NetError("not a name: " + name)
        t0 = now_ms()
        b = bytearray(4)
        r = NET_WAIT
        while r == NET_WAIT and ms_since(t0) < 20000:
            self.turn()
            r = time.net(NET_FOUND, b)
        if r:
            raise NetError("no answer about the name " + name if r == NET_WAIT else "no public address for " + name)
        return tuple(b)


class Talk:
    # a TCP connection
    def __init__(self, net, who, port):
        self.net = net
        r = time.net(NET_OPEN, bytearray(who + (port >> 8, port & 255)))
        if r < 0:
            raise NetError(WALL if r == NET_SHUT else "too many connections")
        self.i = r
        t0 = now_ms()
        try:
            while True:
                net.turn()
                r = self.write(b"")
                if r != NET_WAIT:
                    break
                if ms_since(t0) > 30000:
                    raise NetError("no answer")
        except BaseException:
            self.close()
            raise

    def write(self, b):
        # -> how much of it was taken now: 0, no room, or NET_WAIT, not connected yet
        r = time.net(NET_WRITE, bytearray(bytes((self.i, 0, 0, 0)) + b[:1160]))
        if r == NET_CUT:
            raise NetError("the connection is broken or refused")
        return r

    def read(self):
        # -> what came; b"": that was all; None: nothing now
        b = self.net.buf
        b[0] = self.i
        r = time.net(NET_READ, b)
        if r == NET_CUT:
            raise NetError("the connection is broken")
        return bytes(b[:r]) if r >= 0 else None

    def end(self):
        # we send nothing more; what the other side says still comes
        time.net(NET_END, bytearray((self.i, 0, 0, 0)))

    def settle(self):
        # until the other side has confirmed everything
        t0 = now_ms()
        while time.net(NET_LEFT, self.net.buf) > 0 and ms_since(t0) < 5000:
            self.net.turn()

    def close(self):
        time.net(NET_END, bytearray((self.i, 1, 0, 0)))


def paired():
    # with any computer; None: this Arch84 cannot. (The network must be free: A84NT.free)
    try:
        return not time.net(NET_WHO, bytearray(24)) if hasattr(time, "net") else None
    except OSError:
        return None
    finally:
        if hasattr(time, "net"):
            time.net()


def ask(sh, op, args, sink, wait, idle):
    # what A84NT.request does, over the signed link: port 84 of the computer (tools/a84bridge.py, serve)
    mine = HELD[0] if HELD and HELD[0][0] is sh.term else [None, None]
    t = mine[1]
    mine[1] = None
    if t and ms_since(t.used) > 40000:
        shut(t)                         # (the bridge has forgotten it, or will soon)
        t = None
    b = bytes(((len(args) + 1) >> 24, (len(args) + 1) >> 16 & 255, (len(args) + 1) >> 8 & 255, (len(args) + 1) & 255, op)) + args
    if t:
        try:
            t.write(b"")
        except NetError:
            shut(t)
            t = None
    if not t:
        net = Net(sh)
        try:
            net.connect()
            t = Talk(net, GATE, 84)
        except BaseException:
            net.close()
            raise
    try:
        answer(t, b, sink, wait, idle)
        if op in (A84NT.OP_UPDATE, A84NT.OP_UNINSTALL):         # the bridge goes on only when it knows that we have the answer
            t.write(b"k")
            t.end()
            t.settle()
        elif mine[0]:
            for i in range(3):          # (it hears that all came)
                t.net.turn()
            t.used = now_ms()
            mine[1] = t
    finally:
        if not mine[1]:
            shut(t)


def shut(t):
    t.close()
    t.net.close()


def answer(t, b, sink, wait, idle):
    # sends b; the pieces that come back go to sink
    from A84CZ import lz_decompress
    H = A84NT.HISTORY
    past = bytearray(H + 1200)
    got = b""
    t0 = now_ms()
    flag = 0
    while not flag & 64:
        if b:
            n = t.write(b)
            if n:
                b = b[n:]
                t0 = now_ms()
        t.net.turn()
        x = t.read()
        if x is None:
            if ms_since(t0) > (wait or idle) * 1000:
                raise NetError("no answer from the bridge" if wait else "the answer stalled")
            continue
        if not x:
            raise NetError("the answer ended too early")
        wait = 0
        got += x
        x = None
        while len(got) > 1:
            n = 2 + (got[0] << 8 | got[1])
            if len(got) < n:
                break
            flag = got[4]
            ln = got[5] << 8 | got[6]
            if n < 7 or ln > 1200:
                raise NetError("the answer is damaged")
            if flag & 3:
                try:
                    lz_decompress(got, ln, 7, n, past, H)
                except ValueError:
                    raise NetError("the answer is damaged")
            else:
                past[H:H + ln] = got[7:n]
            got = got[n:]
            sink(bytes(past[H:H + ln]))
            past[0:H] = past[ln:ln + H]
        t0 = now_ms()                   # (writing it can take a while)


def nc(sh, to, port, b, half):
    # b: what to send first; half: and then end our side (some servers take that for hanging up: example.org). Then what comes is printed, until the other side ends
    net = Net(sh)
    try:
        net.connect()
        t = Talk(net, net.find(to), port)
        rest = b""
        fresh = False
        try:
            while True:
                if b:
                    b = b[t.write(b):]
                    if half and not b:
                        t.end()
                net.turn()
                x = t.read()
                if x is None:
                    if fresh:           # (on the screen when nothing more is coming just now)
                        say(sh, "")
                        fresh = False
                    continue
                rest += x
                k = rest.rfind(b"\n") + 1 if x else len(rest)
                if len(rest) - k > 2000:    # (a line without end)
                    k = len(A84NT.utf8_split(rest)[0])
                if x and not k:
                    continue            # (the screen begins a new line each time: only whole ones)
                text = rest[:k]
                rest = rest[k:]
                try:
                    sh.out(text.decode())
                    fresh = True
                except (ValueError, UnicodeError):
                    raise NetError("not text (binary data)")
                if not x:
                    break
            t.end()
            t.settle()
        finally:
            t.close()
    finally:
        net.close()


def say(sh, s):
    # now, not when the command ends: somebody waits for it
    sh.out(s)
    sh.flush_out()
    sh.term.busy()


def pair(sh):
    if hasattr(sh.term, "job"):
        raise NetError("not in the background: it asks something")
    net = Net(sh)
    try:
        if time.net(NET_PAIR, bytearray(1)):
            raise NetError("too many tries: restart the calculator")
        say(sh, "Now on the computer: python3 tools/a84bridge.py --pair\n")
        r = net.until(NET_PAIR, 1, (2, 3), 60)
        if r != 3:
            raise NetError("the computer does not pair now: first start --pair there" if r == 2 else "no answer from the bridge")
        t0 = now_ms()
        while ms_since(t0) < 1500:      # (it needs our last frame before it can show the number)
            net.turn()
        yes = time.net(NET_PAIR, bytearray((2,)))
        A84NT.give_back(sh.term)        # (C has drawn over the text)
        if yes != 1:
            sh.err("net: not paired")
            return 1
        say(sh, "Waiting for the yes on the computer\n")
        if net.until(NET_STATE, 0, (3,), 90) != 3:
            raise NetError("no yes from the computer. sudo net pair again, or net unpair")
        sh.out("Paired\n")
    finally:
        net.close()


def pairs():
    out = []
    while True:
        b = bytearray(24)
        b[0] = len(out)
        try:
            if time.net(NET_WHO, b):
                return out
        except OSError:
            raise NetError("this Arch84 came without the network part")
        out.append((bytes(b[:8]), "".join([chr(c) if 32 < c < 127 else "" for c in b[8:]]) or "?"))


def command(sh, args):
    if args == ["pair"]:
        if sh.vfs.uid:
            raise NetError("only root may do this: sudo net pair")
        return pair(sh)
    if args[0] not in ("pairs", "unpair") or len(args) != (1 if args[0] == "pairs" else 2):
        sh.err("net: usage: net [pair | pairs | unpair NAME]")
        return 1
    if not hasattr(time, "net"):
        raise NetError("only Arch84 in flash has a network of its own")
    A84NT.free(sh)
    try:
        all = pairs()
        if args[0] == "pairs":
            for who, name in all:
                sh.out(name + "  " + "".join(["%02x" % c for c in who[:3]]) + "\n")
            return 0
        if sh.vfs.uid:
            raise NetError("only root may do this: sudo net unpair " + args[1])
        for who, name in all:
            if args[1] in (name, "".join(["%02x" % c for c in who[:3]])):
                if time.net(NET_FORGET, bytearray(who + bytes(16))):
                    raise NetError("it cannot be stored")
                return 0
        raise NetError("not paired with " + args[1])
    finally:
        time.net()


def ping(sh, to, count):
    who = address(to)
    net = Net(sh)
    got = 0
    try:
        if who != HOST:
            net.connect()
        if not who:
            who = net.find(to)
            to = ".".join([str(x) for x in who])
        sh.out("PING " + to + "\n")
        for i in range(1, count + 1):
            t0 = now_ms()
            r = time.net(NET_PING, bytearray(who + tuple(range(56))))
            if r:
                raise NetError(WALL if r == NET_SHUT else "cannot send")
            ms = -2
            while ms < 0 and ms_since(t0) < 5000:
                net.turn()
                ms = time.net(NET_PONG, net.buf)
            if ms < 0:
                sh.out("no answer (" + str(i) + ")\n")
                continue
            got += 1
            sh.out(to + ": seq=" + str(i) + " time=" + str(ms) + " ms\n")
            while i < count and ms_since(t0) < 1000:
                net.turn()
    finally:
        net.close()
    sh.out(str(count) + " sent, " + str(got) + " received\n")
    return 0 if got else 1
