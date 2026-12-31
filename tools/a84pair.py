"""The computer and a calculator agree on a key, once (docs/NETWORK_PLAN.md, "Pairing"; the calculator's side is native/netmod/pair.c).

    python3 tools/a84bridge.py --pair       asks the bridge that runs; then `sudo net pair` on the calculator
"""
import hashlib
import hmac
import json
import logging
import os
import socket
import socketserver
import threading
import time

HOME = os.path.expanduser("~/.local/share/arch84/pairs")
MINUTES = 3                             # so long a calculator may ask after --pair, and so long the question waits
TRIES = 3                               # different beginnings in one --pair (a calculator that was cancelled, say)
P = 2 ** 255 - 19


def x25519(k, u):
    """RFC 7748. (Plain Python: slow and not constant in time; used once for each pairing, with keys that are thrown away)"""
    n = int.from_bytes(k, "little") & ~7 & (1 << 255) - 1 | 1 << 254
    x1 = int.from_bytes(u, "little") & (1 << 255) - 1
    x2, z2, x3, z3 = 1, 0, x1, 1
    for t in range(254, -1, -1):
        bit = n >> t & 1
        if bit:
            x2, z2, x3, z3 = x3, z3, x2, z2
        a, b, c, d = x2 + z2, x2 - z2, x3 + z3, x3 - z3
        aa, bb, da, cb = a * a % P, b * b % P, d * a % P, c * b % P
        e = aa - bb
        x3, z3, x2, z2 = (da + cb) ** 2 % P, x1 * (da - cb) ** 2 % P, aa * bb % P, e * (aa + 121665 * e) % P
        if bit:
            x2, z2, x3, z3 = x3, z3, x2, z2
    return (x2 * pow(z2, P - 2, P) % P).to_bytes(32, "little")


class Pairs(dict):
    """{the calculator's name: (our name, key)}, kept in DIR/pairs.json, which only the user can read"""
    def __init__(self, folder=None):
        super().__init__()
        self.file = os.path.join(folder, "pairs.json") if folder else None
        self.me = os.urandom(8)
        if self.file and os.path.exists(self.file):
            with open(self.file) as f:
                d = json.load(f)
            self.me = bytes.fromhex(d["me"])
            for name, key in d["calculators"].items():
                self[bytes.fromhex(name)] = self.me, bytes.fromhex(key)

    def keep(self, name, key):
        self[name] = self.me, key
        self.save()

    def forget(self):
        n = len(self)
        self.clear()
        self.save()
        return n

    def save(self):
        if not self.file:
            return
        os.makedirs(os.path.dirname(self.file), mode=0o700, exist_ok=True)
        new = self.file + ".new"
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
            json.dump({"me": self.me.hex(), "calculators": {n.hex(): k.hex() for n, (_, k) in self.items()}}, f, indent=1)
            f.flush()
            os.fsync(f.fileno())
        os.replace(new, self.file)


class Pairing:
    """One calculator that asks. step() takes what it sends and gives the answer; then `number` is there, and accept() after somebody compared it"""
    def __init__(self, pairs, called="", random=os.urandom):
        self.pairs, self.called, self.random = pairs, called.encode("ascii", "replace")[:16], random
        self.one = self.number = None
        self.tries = 0

    def step(self, b):
        if len(b) == 41 and b[0] == 1 and self.number is None:
            if b != self.one:
                if self.tries == TRIES:
                    return None
                self.tries += 1
                self.one, self.secret = b, self.random(32)
                self.two = b"\2" + self.pairs.me + x25519(self.secret, bytes((9,)) + bytes(31)) + self.random(16) + self.called.ljust(16, b"\0")
            return self.two
        if len(b) == 49 and b[0] == 3 and self.one and self.number is None:
            if not hmac.compare_digest(hashlib.sha256(b[1:]).digest(), self.one[9:]):
                self.one = None                 # not the key that was announced
                return None
            s = x25519(self.secret, b[1:33])
            self.secret = None
            if not any(s):
                self.one = None
                return None
            self.key = hmac.new(s, b"arch84 pair" + hashlib.sha256(self.one + self.two + b[1:]).digest(), "sha256").digest()
            self.number = "%06d" % (int.from_bytes(hmac.new(self.key, b"arch84 number", "sha256").digest()[:4], "big") % 1000000)
        return None

    def accept(self):
        self.pairs.keep(self.one[1:9], self.key)


def desk(pairs, folder):
    """-> what gives the Pairing that is allowed now. Without a place for the socket there is no pairing, but the bridge goes on"""
    try:
        d = Desk(pairs, folder)
    except OSError as e:
        logging.getLogger("arch84-bridge").warning("no pairing: %s", e)
        return lambda: None
    return lambda: d.now


class Desk:
    """Where --pair and the bridge meet: a socket that only the user can open. One pairing at a time"""
    def __init__(self, pairs, folder, called=None):
        self.pairs, self.called = pairs, socket.gethostname() if called is None else called
        self.now = None                         # the Pairing that is allowed at the moment
        self.lock = threading.Lock()
        os.makedirs(folder, mode=0o700, exist_ok=True)
        path = os.path.join(folder, "ask")
        if os.path.exists(path):
            os.remove(path)
        desk = self

        class Visitor(socketserver.StreamRequestHandler):
            timeout = MINUTES * 60              # (for the yes: who sits in between has no more time than this)

            def handle(self):
                desk.serve(self.rfile, self.wfile)

        class Server(socketserver.ThreadingUnixStreamServer):
            daemon_threads = True
        old = os.umask(0o177)
        try:
            self.server = Server(path, Visitor)
        finally:
            os.umask(old)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def serve(self, r, w):
        say = lambda s: (w.write(s.encode() + b"\n"), w.flush())
        what = r.readline().strip()
        if what == b"unpair":
            return say("forgot %d" % self.pairs.forget())
        if what != b"pair" or not self.lock.acquire(blocking=False):
            return say("busy")
        try:
            p = self.now = Pairing(self.pairs, self.called)
            say("wait")
            t = time.time() + MINUTES * 60
            while p.number is None:
                if time.time() > t:
                    return say("late")
                time.sleep(0.05)
            say("number " + p.number)
            if r.readline().strip() == b"yes":
                p.accept()
                return say("done")
            say("no")
        except OSError:                         # --pair was ended
            pass
        finally:
            self.now = None
            self.lock.release()


def ask(folder=HOME, read=input, out=print, forget=False):
    """--pair -> 0: paired. --unpair (forget) -> 0: no calculator is paired any more"""
    s = socket.socket(socket.AF_UNIX)
    try:
        s.connect(os.path.join(folder, "ask"))
    except OSError:
        out("The bridge does not run (or it is older): systemctl --user start arch84-bridge")
        return 1
    f = s.makefile("rw")

    def say(x):
        f.write(x + "\n")
        f.flush()
    if forget:
        say("unpair")
        a = f.readline().split()
        out("Forgotten: %s. pacman, git, curl and lynx work as before" % a[1] if a[:1] == ["forgot"] else "The bridge did not answer")
        return 0 if a[:1] == ["forgot"] else 1
    say("pair")
    if f.readline().strip() != "wait":
        out("Somebody else is pairing already")
        return 1
    out("Restart the calculator first and run nothing else before: a bad program could draw the question itself.")
    out("On the calculator, within %d minutes: sudo net pair" % MINUTES)
    a = f.readline().split()
    if a[:1] != ["number"]:
        out("No calculator asked")
        return 1
    out("\n    " + a[1] + "\n")
    out("From then on this computer refuses requests that are not signed: pacman, git, curl and lynx stop until they use the new network.")
    yes = read("Does the calculator show the same number, and shall they be paired? [y/N] ").strip().lower() in ("y", "yes")
    try:
        say("yes" if yes else "no")
        ok = f.readline().strip() == "done"
    except OSError:                         # (the bridge waits only MINUTES)
        out("Too late")
        ok = False
    out("Paired. Now press ENTER on the calculator, if you have not yet" if ok else "Not paired")
    return 0 if ok else 1
