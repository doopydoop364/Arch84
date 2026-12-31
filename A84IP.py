# A84IP: the calculator's own network (Arch84 module, lazily loaded). TCP/IP is C code of its own (native/netmod, called with time.net);
# this only carries its frames: what NET_OUT gives is drawn, what usb_frame finds goes to NET_IN. Nothing in here looks into them.
# docs/NETWORK_PLAN.md. So far the computer answers pings and lets nothing further: first comes the firewall.
import time
from A84FS import TI, ms_since, now_ms
from A84CD import BUSY
from A84NS import CANCEL, NetError
import A84NT
import A84NU

NET_UP, NET_IN, NET_OUT, NET_TICK, NET_PING, NET_PONG = 1, 2, 3, 4, 5, 6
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


def ping(sh, to, count):
    who = address(to)
    if not who:
        raise NetError("names do not work here yet, only addresses: ping 10.84.0.1 is the computer")
    net = Net(sh)
    got = 0
    try:
        sh.out("PING " + to + "\n")
        for i in range(1, count + 1):
            t0 = now_ms()
            if time.net(NET_PING, bytearray(who + tuple(range(56)))):
                raise NetError("cannot send")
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
