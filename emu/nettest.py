"""pacman over the network on the emulated calculator, answered by the real bridge code
(tools/a84bridge.py): the memory it needs with frames being received. Run: python3 emu/nettest.py [heap ...]"""
import os
import sys
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, os.path.join(ROOT, "tools")]
os.chdir(ROOT)
import test_net as N
sys.path.insert(0, HERE)
from emu import Emu

PKGS = os.path.join(ROOT, "repo", "pkgs")


class FileTerm:
    # the calculator's screen, as emu/ti_system.py writes it
    def __init__(self, d):
        self.path = d + "/screen"

    @property
    def rows(self):
        try:
            with open(self.path) as f:
                return f.read().split("\n")[:11]
        except OSError:
            return None


class FileKeys:
    def __init__(self, d):
        self.f = open(d + "/keys", "a")

    def send(self, symbols):
        self.f.write("".join("%03d\n" % N.A84NT.KEYS[s] for s in symbols))
        self.f.flush()


class Net:
    """A mirror and a bridge for one Emu; pass .dir as run(net=...)."""
    def __init__(self, files=None):
        if files is None:
            files = {"/pkgs/" + n: open(os.path.join(PKGS, n), "rb").read() for n in os.listdir(PKGS)}
        self.server = N.Server(files)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.keys = FileKeys(self.dir)
        self.bridge = N.a84bridge.Bridge(N.SimScreen(FileTerm(self.dir)), self.keys, ("127.0.0.1",),
                                         sleep=lambda s: time.sleep(s / 20.0), settle=0.03)
        self.stop = False
        self.t = threading.Thread(target=self.loop, daemon=True)
        self.t.start()

    def loop(self):
        while not self.stop:
            self.bridge.poll_once()
            time.sleep(0.01)

    def close(self):
        self.stop = True
        self.t.join(5)
        self.server.close()
        self.keys.f.close()
        self.tmp.cleanup()


SETUP = ["mkdir -p /etc/pacman.d", "echo %s/pkgs > /etc/pacman.d/mirror"]
def install(e, heap, pkg):
    """pacman -Sy pkg on the Emu e -> (installed?, the screen, how many times it was asked for). With the calculator's memory
    an install now and then runs out and is undone; only there it is asked for up to three times, as a user would."""
    for n in range(1, 4 if heap < 150000 else 2):
        net = Net()
        try:
            e.run([s.replace("%s", net.server.base) for s in SETUP], fresh=n == 1)
            r = e.run(["pacman -Sy --noconfirm " + pkg], net=net.dir, exit_at_end=False)
        finally:
            net.close()
        text = "\n".join(r.get("screen", [])) + r["stderr"]
        # (it can run out right after the installation: then the next one finds it done, and what is tried with it shows it)
        good = ("installed " + pkg in text or n > 1 and pkg + " is up to date" in text) and r["error"] is None
        if good:
            break
    return good, text, n


BEFORE = ["seq 60 > n", "grep '^4' n | tail -n 1", "sed -n 's/^5/x/p' n | tail -n 1"]


def many(k):
    """the repository with k more packages in its index"""
    files = {"/pkgs/" + n: open(os.path.join(PKGS, n), "rb").read() for n in os.listdir(PKGS)}
    files["/pkgs/index2"] += b"".join(b"package%02d\t1.%d\tpackage%02d-1.%d.ar84\t2000\t1234-5678\tarch84>=0.0.7\tapps\t20000\tcommand%02d"
                                      b"\tA program number %d that does something useful\n" % (i, i, i, i, i, i) for i in range(k))
    return files


def one(heap):
    out = []
    # (commands before, the command, what must be on the screen after it)
    here = sum(n.endswith(".ar84") for n in os.listdir(PKGS))
    for cmd, want, more in (("pacman -Sy", "synchronized %d packages" % here, 0), ("pacman -Sy --noconfirm snake", "installed snake", 0),
                            ("pacman -Sy --noconfirm tree", "installed tree", 60)):
        net = Net(many(more))
        e = Emu(heap=heap, cpu_s=60)
        try:
            e.run([s.replace("%s", net.server.base) for s in SETUP], fresh=True)
            r = e.run(BEFORE + [cmd], net=net.dir, exit_at_end=False)
        finally:
            net.close()
        text = "\n".join(r.get("screen", [])) + r["stderr"]
        ok = want in text and r["error"] is None
        out.append((cmd, ok, "" if ok else text[-500:]))
    return heap, out


if __name__ == "__main__":
    heaps = [int(a) for a in sys.argv[1:]] or [154000, 156880, 158500, 161000]
    bad = 0
    with ThreadPoolExecutor(5) as p:
        for heap, out in p.map(one, heaps):
            for cmd, ok, text in out:
                print("%d %-30s %s" % (heap, cmd, "ok" if ok else "FAIL\n" + text))
                bad += not ok
    print("ALL OK" if not bad else "%d FAILED" % bad)
    sys.exit(1 if bad else 0)
