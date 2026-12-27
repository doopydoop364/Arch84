#!/usr/bin/env python3
"""Do files survive? Boots the built image (build_flash.sh, KEY_INPUT=1) in the emulator, where the calculator's own
archive code writes to a flash image (emu2_heap.py, ARCHIVE=); types commands and starts again with the same flash."""
import os, random, re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
T = Path(__file__).resolve().parent
ROOT = Path.home() / "arch84-mpflash"
IMG = ROOT / "image"
tmp = Path(tempfile.mkdtemp(prefix="a84persist"))
bad = []


def run(arch, text, heap="0x1A000", **env):
    keys = subprocess.check_output([sys.executable, T / "typekeys.py", text], text=True).strip()
    e = dict(os.environ, ARCHIVE=str(arch), ARCH84_KEYS=keys, **{k: str(v) for k, v in env.items()})
    p = subprocess.run([ROOT / ".venv-emu/bin/python3", T / "emu2_heap.py", IMG / "mpim.bin", IMG / "mpix.bin", heap,
                        *sorted(IMG.glob("pack?.bin"))], env=e, capture_output=True, text=True)
    return p.stdout + p.stderr


def check(name, ok, out=""):
    print("ok  " if ok else "FAIL", name, flush=True)
    if not ok:
        bad.append(name)
        print(out[-1500:])


def good(o): return "VERDICT: PASS" in o




def basic():
    a = tmp / "a.bin"
    o = run(a, r"echo one > keep\nexit\n")
    check("save on a new archive", good(o), o)
    base = a.read_bytes()
    o = run(a, r"cat keep\nexit\n")
    check("there after a restart", good(o) and "cat keepone" in o, o)
    # a power cut at every flash write of the next save: the old text or the new one, never neither
    c = tmp / "count.bin"
    c.write_bytes(base)
    total = int(re.search(r"archive: (\d+) writes", run(c, r"echo two > keep\nexit\n")).group(1))

    def cut(k):
        f = tmp / ("cut%d.bin" % k)
        f.write_bytes(base)
        if "power cut" not in run(f, r"echo two > keep\nexit\n", CUT=k): return "no cut"
        o = run(f, r"cat keep\nexit\n")
        m = re.search(r"cat keep(one|two)", o)
        return m.group(1) if good(o) and m else o[-600:]
    r = [f.result() for f in [pool.submit(cut, k) for k in range(1, total + 1)]]
    check("power cut at each of %d writes: %s" % (total, " ".join(x if len(x) < 7 else "LOST" for x in r)),
          set(r) == {"one", "two"}, "\n".join(x for x in r if len(x) > 6))


def clock():
    # the date set by hand: known as long as the calculator is not restarted, however long the chip has run after a restart
    a = tmp / "k.bin"
    o = run(a, r"date -s 2026-12-26 20:00\nexit\n")
    check("date -s", good(o) and "2026" in o.split("20:00", 1)[1], o)
    r = re.search(r"clock: (.*)", o).group(1)
    later = "9," + r.split(",", 1)[1]
    b = tmp / "k2.bin"
    b.write_bytes(a.read_bytes())
    o = run(a, r"date\nexit\n", CLOCK=later)
    check("the date after leaving Arch84 and coming back", good(o) and "2026" in o and "lost" not in o, o)
    o = run(b, r"date\nexit\n", CLOCK="9,1,2,4,0,0,0")
    check("no date after a restart, though the chip has passed the old count", good(o) and "clock lost" in o, o)


def many():
    # the real heap, a save after each file: twelve of 70 characters, four of 150 (before update 10, memory ended at the sixth)
    a, rnd = tmp / "m.bin", random.Random(7)
    txt = ["".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(70 if i < 12 else 150)) for i in range(16)]
    o = run(a, "".join(r"echo %s > f%d\nsync\n" % (t, i) for i, t in enumerate(txt)) + r"exit\n")
    check("sixteen saves in a session", good(o), o)
    o = run(a, r"history\nexit\n")
    check("the history is there", txt[15][-20:] + " > f15" in o, o)

    def whole(i):
        f = tmp / ("m%d.bin" % i)
        f.write_bytes(a.read_bytes())
        return "cat f%d%s" % (i, txt[i]) in run(f, r"cat f%d\nexit\n" % i)
    r = [f.result() for f in [pool.submit(whole, i) for i in range(16)]]
    check("all sixteen files are whole", all(r), str(r))


def lists():
    a, rnd = tmp / "l.bin", random.Random(84)       # a large heap, text that does not compress
    txt = ["".join(rnd.choice("abcdefghijklmnopqrstuvwxyz") for _ in range(120)) for _ in range(12)]
    o = run(a, "".join(r"echo %s > f%d\nsync\n" % (t, i) for i, t in enumerate(txt)) + r"exit\n", heap="0x40000")
    check("twelve saves in a session", good(o), o)
    print("    ", re.search(r"archive:.*", o).group())
    def whole(i):
        f = tmp / ("l%d.bin" % i)
        f.write_bytes(a.read_bytes())
        return "cat f%d%s" % (i, txt[i]) in run(f, r"cat f%d\nexit\n" % i, heap="0x40000")
    r = [f.result() for f in [pool.submit(whole, i) for i in range(12)]]
    check("all twelve files are whole", all(r), str(r))
    o = run(a, r"df\nexit\n", heap="0x40000")
    m = re.search(r"rootfs +\d+ +\d+ +(\d+)", o)
    check("they take more than one list: %s" % (m and m.group(1)), bool(m) and int(m.group(1)) > 1, o)


def big():
    a = tmp / "b.bin"               # a large heap: with the real one the shell has no memory for such a file (F2)
    o = run(a, r"seq 1 1900 > big\nsync\nseq 1 1900 > big2\nrm big2\nexit\n", heap="0x40000")
    check("a large file (kept in lists of its own)", good(o), o)
    print("    ", re.search(r"archive:.*", o).group())
    o = run(a, r"wc big\ntail -n 1 big\nexit\n", heap="0x40000")
    check("large file is whole", good(o) and re.search(r"1900 +1900 +8393 big", o) and "big1900" in o, o)


def full():
    # nearly full: an error, no crash, and the old files stay
    f = tmp / "full.bin"
    o = run(f, r"echo one > keep\nexit\n", ARCHIVE_KB=8)
    check("small archive: first save", good(o), o)
    o = run(f, "".join(r"echo %d > keep\nsync\n" % i for i in range(20)) + r"exit\nexit\n")
    check("full: says so", "archive full" in o and "OS ERROR" not in o and "GARBAGE" not in o, o)
    o = run(f, r"cat keep\nexit\n")
    check("full: the last good save is there", re.search(r"cat keep(one|\d+)", o) is not None, o)


def other_os():
    o = run(tmp / "os.bin", r"echo hi\nexit\n", OSBUILD="0x9999")
    check("another OS: nothing written, no crash", "archive: 0 writes" in o and "ABNORMAL" not in o, o)


def parts():
    # ti_system.part: a new version is written beside the one that runs (A84SF)
    a = tmp / "p.bin"
    o = run(a, "python -c 'import ti_system as t; print(t.part(), t.part(\"MQIM\")); t.part(\"MQIM\", 5003); x = bytearray(range(251)); "
               "[t.part(\"MQIM\", i, x) for i in range(0, 4769, 251)]; t.part(\"MQIM\", 5000, bytearray(b\"end\"))'\\nexit\\n", ARCHIVE_KB=1024)
    check("a part is written", good(o) and "None None" in o and "Error" not in o, o)
    base = a.read_bytes()
    import zlib
    want = bytearray(b"\xff" * 5003)
    for i in range(0, 4769, 251): want[i:i + 251] = bytes(range(251))
    want[5000:] = b"end"
    s = zlib.adler32(bytes(want))
    o = run(a, "python -c 'import ti_system as t; p = t.part(\"MQIM\"); print(len(p), t.adler(1, 0, p))'\\nexit\\n")
    check("and is there after a restart", "5003 (%d, %d)" % (s & 65535, s >> 16) in o, o)
    o = run(a, "python -c 'import ti_system as t; t.part(\"MQIM\", 0); print(t.part(\"MQIM\"))'\\nexit\\n")
    check("and away", good(o) and "None" in o, o)
    for name, what in (("other names are refused", 't.part("MPXX", 0)'), ("a part that is too large", 't.part("MQIX", 65001)'),
                       ("writing past the end", 't.part("MQIM", 5000, bytearray(4))'), ("a second time in the same place", 't.part("MQIM", 0, b"abc")')):
        f = tmp / (name.replace(" ", "") + ".bin")
        f.write_bytes(base)
        o = run(f, "python -c 'import ti_system as t; %s'\\nexit\\n" % what)
        check(name, "Error" in o and "OS ERROR" not in o and "ABNORMAL" not in o, o)


pool = ThreadPoolExecutor(6)        # emulators at a time
with ThreadPoolExecutor(6) as top:
    for f in [top.submit(t) for t in (basic, clock, many, lists, big, full, other_os, parts)]: f.result()
print("FAILED: " + ", ".join(bad) if bad else "PASS")
sys.exit(bool(bad))
