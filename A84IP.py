# A84IP: the calculator's own network (Arch84 module, lazily loaded). TCP/IP is C code of its own (native/netmod, called with time.net);
# this only carries its frames: what NET_OUT gives is drawn, what usb_frame finds goes to NET_IN. Nothing in here looks into them.
# And it cannot make one: they are signed, and the key stays in C (native/netmod/link.c, pair.c). docs/NETWORK_PLAN.md. So far the computer answers pings and lets nothing further: first comes the firewall.
import time
from A84FS import TI, ms_since, now_ms
from A84CD import BUSY
from A84NS import CANCEL, NetError
import A84NT
import A84NU

NET_SHUT = -5
NET_UP, NET_IN, NET_OUT, NET_STATE, NET_PING, NET_PONG, NET_PAIR, NET_WHO, NET_FORGET = 1, 2, 3, 4, 5, 6, 7, 8, 9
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
            raise NetError("no answer from the bridge: is arch84-bridge running on the computer?" if r is None else
                           "not paired with this computer: sudo net pair")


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
    if not who:
        raise NetError("names do not work here yet, only addresses: ping 10.84.0.1 is the computer")
    net = Net(sh)
    got = 0
    try:
        if who != HOST:
            net.connect()
        sh.out("PING " + to + "\n")
        for i in range(1, count + 1):
            t0 = now_ms()
            r = time.net(NET_PING, bytearray(who + tuple(range(56))))
            if r:
                raise NetError("the firewall does not let it out: not a public address" if r == NET_SHUT else "cannot send")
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
