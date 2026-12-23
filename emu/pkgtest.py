"""Every package installed over the network on an emulated calculator, and each of its programs run there with the
memory a calculator has left after some use. Run: python3 emu/pkgtest.py [heap ...]"""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nettest
from emu import Emu

FILES = ["seq 60 > n", "seq 60 | sed '3d;40s/$/x/' > m", "head -n 9 n > s"]
# package: [(command, what must be on the screen)]
TRY = {
    "coreutils-extra": [("tac n | tail -n 1", "1"), ("shuf n | sort -n | tail -n 1", "60"), ("paste -d: s s | tail -n 1", "9:9"),
                        ("join s s | tail -n 1", "9"), ("comm -12 s s | tail -n 1", "9"), ("fold -w 1 n | tail -n 1", "0"),
                        ("expand -t 4 n | tail -n 1", "60"), ("factor 999983 1001", "1001: 7 11 13"), ("realpath n", "/home/evo/n"),
                        ("echo a b b c | tsort | tail -n 1", "c"), ("truncate -s 3 s; wc -c s", "3 s"),
                        ("mktemp", "/tmp/tmp."), ("split -l 30 n; tail -n 1 xab", "60"), ("nproc", "1")],
    "diffutils": [("diff n m | tail -n 1", "> 40x"), ("diff -u n m | tail -n 1", "43"), ("cmp n m", "n m differ: byte 5, line 3")],
    "hashsums": [("base64 s | base64 -d | tail -n 1", "9"), ("cksum s", "2343152234 18 s"), ("md5sum s", "MD5"),
                 ("sha256sum s", "SHA")],
    "util-linux-extra": [("cal 12 2026 | grep -c '27 28 29 30 31'", "1"), ("hexdump -C s", "00000012"), ("echo a bb c | column -t -o : | tail -n 1", "a:bb:c"),
                         ("look 5 n | tail -n 1", "59")],
    "quest": [("quest | tail -n 1", "(solved? type quest. Stuck? ques"),
              ("quest > n; cd quest; pwd > here; quest | head -n 1", "Solved!")],
    "tree": [("tree /etc", "director")],
    "cowsay": [("cowsay moo", "||----w |")],
}


def sums():
    import hashlib
    import subprocess
    t = "".join("%d\n" % i for i in range(1, 10)).encode()
    return {"MD5": hashlib.md5(t).hexdigest()[:20], "SHA": hashlib.sha256(t).hexdigest()[:20],
            "2343152234 18 s": subprocess.run("cksum", input=t, capture_output=True).stdout.decode().split()[0]}


def one(job):
    heap, pkg = job
    out = []
    e = Emu(heap=heap, cpu_s=100)
    # with the calculator's memory an install sometimes runs out and is rolled back: again then, as a user would
    for n in range(1, 4 if heap < 150000 else 2):
        net = nettest.Net()
        try:
            e.run([s.replace("%s", net.server.base) for s in nettest.SETUP], fresh=n == 1)
            r = e.run(["pacman -Sy --noconfirm " + pkg], net=net.dir, exit_at_end=False)
        finally:
            net.close()
        text = "\n".join(r.get("screen", [])) + r["stderr"]
        good = "installed " + pkg in text and r["error"] is None
        if good:
            break
    out.append(("pacman -Sy " + pkg + (" (%d tries)" % n if n > 1 else ""), good, text))
    r = e.run(FILES)
    known = sums()
    for cmd, want in TRY[pkg]:
        r = e.run(["clear", "sed -n 's/^5/x/p' n | tail -n 1", "clear", cmd], exit_at_end=False)
        text = "\n".join(r.get("screen", [])) + r["stderr"]
        w = known.get(want, want)
        # (short answers must be a whole line: the command itself is on the screen too)
        ok = any(ln.strip() == w or len(w) > 4 and w in ln and cmd not in ln for ln in text.split("\n"))
        out.append((cmd, ok and "memory" not in text and r["error"] is None, text))
    return heap, out


if __name__ == "__main__":
    heaps = [int(a) for a in sys.argv[1:]] or [139000, 156880, 158500]
    bad = 0
    with ThreadPoolExecutor(6) as p:
        for heap, out in p.map(one, [(h, k) for h in heaps for k in TRY]):
            for cmd, ok, text in out:
                if not ok:
                    print("%d %s FAIL\n%s" % (heap, cmd, text[-600:]))
                    bad += 1
            print("%d %-38s %d programs" % (heap, out[0][0], len(out) - 1))
    print("ALL OK" if not bad else "%d FAILED" % bad)
    sys.exit(1 if bad else 0)
