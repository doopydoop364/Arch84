#!/usr/bin/env python3
"""One-shot validation: desktop unit tests, CPython-vs-MicroPython differential
fuzz, codec fuzz, key fuzz, power-cut sweep, leak check, all on the bundled
build that is shipped. Independent checks run side by side. Exit 1 on any failure.
   python3 emu/run_all.py [--quick]"""
import json, os, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from emu import find_mp
MP = find_mp()
if not MP:
    sys.exit("no MicroPython: see emu/README.md")
os.environ["A84_MICROPYTHON"] = MP
quick = "--quick" in sys.argv
PY = [sys.executable, "-B"]
WORKERS = max(2, (os.cpu_count() or 4) * 2 // 3)


def run(cmd):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=900)
    return r.returncode, r.stdout + r.stderr


def plain(*cmd):
    def f():
        rc, out = run(PY + list(cmd))
        i = out.find("FAIL")           # (the first failure in full: the end alone often shows only what passed)
        return rc == 0, (out[max(0, i - 200):i + 900] + "\n...\n" if i >= 0 else "") + out[-600:]
    return f


def both(script, good, *args):
    # the same output from desktop Python and MicroPython, and no error reported in it
    def f():
        a = run(PY + [script] + list(args))[1]
        b = run([MP, "-X", "heapsize=3000000", script] + list(args))[1]
        return a == b and good in a, "CPython: " + a[-250:] + "\nMicroPython: " + b[-250:]
    return f


SKIP = ("test_vm_pressure.py",)        # needs a MicroPython with os.listdir: run it on its own
jobs = [(t[:-3], plain(t)) for t in sorted(os.listdir(ROOT))
        if t.startswith("test_") and t.endswith(".py") and t not in SKIP and not (quick and t == "test_bigfiles.py")]
jobs += [("fuzz_shell %d" % s, both("fuzz_shell.py", "reload SAME bad 0", str(s), "150")) for s in range(1, 16 if quick else 61)]
jobs += [("codec_fuzz", both("codec_fuzz.py", "bad 0", "1", "100")),
         ("fuzz_pkg", both("fuzz_pkg.py", "dirty 0", "1", "60")),
         ("fuzz_archive", both("fuzz_archive.py", "bad 0", "1", "40"))]
jobs += [("keyfuzz %d" % s, plain("emu/keyfuzz.py", str(s), "1", "1500")) for s in range(1, 6 if quick else 21)]
jobs += [("keyfuzz low memory %d" % s, plain("emu/keyfuzz.py", str(s), "1", "2500", "--heap=110000"))
         for s in range(200, 204 if quick else 212)]
jobs += [("cmdfuzz %d" % s, plain("emu/cmdfuzz.py", str(s), "2", "100")) for s in range(1, 24 if quick else 48, 2)]
jobs += [("files back after a RAM clear", plain("emu/rescuetest.py")),
         ("flash repositories on device", plain("emu/flashtest.py")),
         ("backup system on its own", plain("emu/baktest.py")),
         ("game packages on emulated device", plain("emu/gametest.py")),
         ("packages over the network", plain("emu/nettest.py")),
        ("programs from packages", plain("emu/pkgtest.py")),
        ("packages that came with Arch84", plain("emu/slottest.py")),
        ("apps with key presses", plain("emu/apptest.py")),
         ("system update, interrupted", plain("emu/updtest.py")),
         ("CAS84 in its memory", plain("emu/castest.py")),
         ("without some of the parts", plain("emu/parttest.py")),
         ("editor on emulated device", plain("emu/edtest.py")),
         ("shell language on emulated device", plain("emu/shtest.py")),
         ("heavy commands, 135000", plain("emu/needtest.py", "135000")),
         ("heavy commands, 139000", plain("emu/needtest.py", "139000")),
         ("heap in one piece", plain("emu/heapcheck.py")),
         ("archive on emulated device", plain("emu/archtest.py")),
         ("powercut (40 files)", plain("emu/powercut.py", "40"))]
if not quick:
    jobs.append(("leak check", plain("emu/leak.py")))

# the checks that took longest the last time start first, so that none of them is still running alone at the end
TIMES = os.path.join(tempfile.gettempdir(), "arch84-check-times.json")
try:
    with open(TIMES) as f:
        times = json.load(f)
except (OSError, ValueError):
    times = {}


def timed(name, f):
    def g():
        t = time.time()
        r = f()
        times[name] = round(time.time() - t, 1)
        return r
    return g


jobs.sort(key=lambda j: -times.get(j[0], 0))
fails = []
with ThreadPoolExecutor(WORKERS) as pool:
    for name, res in [(n, pool.submit(timed(n, f))) for n, f in jobs]:
        try:
            ok, out = res.result()
        except Exception as e:
            ok, out = False, repr(e)
        print("%-34s %s" % (name, "ok" if ok else "FAIL"), flush=True)
        if not ok:
            fails.append(name)
            print(out)
with open(TIMES, "w") as f:
    json.dump(times, f)
print("%d checks" % len(jobs))
print("FAILED: " + ", ".join(fails) if fails else "ALL OK")
sys.exit(1 if fails else 0)
