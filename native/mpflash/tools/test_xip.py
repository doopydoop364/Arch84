#!/usr/bin/env python3
"""The packs of build_flash.sh in the emulator: does every module load, is an incomplete or mixed set refused, how much
memory is free at the prompt, how deep does the stack go. (mk_xip.py itself compares each module with its .mpy.)"""
import os, re, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
T = Path(__file__).resolve().parent
SRC = T.parents[2]
ROOT = Path.home() / "arch84-mpflash"
IMG, MP = ROOT / "image", ROOT / "micropython"
QDEFS = MP / "ports/minimal/build/genhdr/qstrdefs.generated.h"
CODE = ["--code", IMG / "code3.bin"]
tmp = Path(tempfile.mkdtemp(prefix="a84xip"))
bad = []


def run(packs, keys="", heap="0x1A000", **env):
    k = subprocess.check_output([sys.executable, T / "typekeys.py", keys], text=True).strip() if keys else ""
    p = subprocess.run([ROOT / ".venv-emu/bin/python3", T / "emu2_heap.py", IMG / "mpim.bin", IMG / "mpix.bin", heap, *packs],
                       env=dict(os.environ, ARCH84_KEYS=k, **env), capture_output=True, text=True)
    return p.stdout + p.stderr


def check(name, ok, out=""):
    print("ok  " if ok else "FAIL", name, flush=True)
    if not ok:
        bad.append(name)
        print(out[-2500:])


def packs(d): return sorted(Path(d).glob("pack?.bin"))


def modules():
    # a start-up program that loads every module and lets it go again; nothing of it may differ from desktop names
    names = sorted(p.stem for p in SRC.glob("A84*.py"))
    d = tmp / "all"
    d.mkdir()
    (d / "ARCH84.py").write_text("""import sys, gc
n = 0
for m in %r:
    try:
        __import__(m)
        n += 1
    except Exception as e:
        print("<" + m, type(e).__name__, e.args, ">")
    for k in list(sys.modules):
        if k[:3] == "A84":
            del sys.modules[k]
    gc.collect()
print("<loaded", n, ">")
""" % (names,))
    files = []
    for f in [d / "ARCH84.py"] + [SRC / (n + ".py") for n in names]:
        files.append(d / (f.stem + ".mpy"))
        subprocess.run([MP / "mpy-cross/mpy-cross", "-s", f.name, "-o", files[-1], f], check=True)
    subprocess.run([sys.executable, T / "mk_xip.py", QDEFS, d, *files, *CODE], check=True, stdout=subprocess.DEVNULL)
    o = run(packs(d))
    check("all %d modules load at the real heap" % len(names), "<loaded %d >" % len(names) in o, o)
    e = tmp / "ten"
    e.mkdir()
    x = ["--head", IMG / "mpix.bin", e / "mpix", "7"]
    for limit in range(56000, 40000, -1000):        # smaller packs, until there are ten
        env = dict(os.environ, PACK_LIMIT=str(limit))
        subprocess.run([sys.executable, T / "mk_xip.py", QDEFS, e, *files, *CODE, *x, "--core", "ARCH84 A84YS A84SF"], check=True, stdout=subprocess.DEVNULL, env=env)
        if len(packs(e)) == 10:
            break
    maybe = b"".join(p.read_bytes() for p in packs(e)[8:])
    check("ten packs: the header says 8, and what must be there is in those",
          len(packs(e)) == 10 and (e / "mpix").read_bytes()[68] == 8 and not [n for n in (b"ARCH84.mpy", b"A84YS.mpy", b"A84SF.mpy") if n in maybe])
    o = run(packs(e))
    check("ten packs: all modules load", "<loaded %d >" % len(names) in o, o)


def refused():
    p, d = packs(IMG), tmp / "other"
    shutil.copytree(IMG, d, ignore=lambda a, b: [n for n in b if not n.startswith("pack")])
    b = bytearray((d / "pack2.bin").read_bytes())
    at = int.from_bytes(b[16:20], "little")         # data of the first entry, "#id": the build id
    b[at] ^= 1
    (d / "pack2.bin").write_bytes(b)
    for name, s in (("a pack is missing", p[:-1]), ("a pack of another build", p[:2] + [d / "pack2.bin"] + p[3:]),
                    ("packs in the wrong order", [p[1], p[0]] + p[2:])):
        o = run(s)
        check("refused: " + name, "Send them all again" in o, o)
    # the third part of the code: nothing may run into a damaged one, or one of another build with the same names
    c = (IMG / "code3.bin").read_bytes()
    j, last = next((j, f.read_bytes()) for j, f in enumerate(p) if c in f.read_bytes())
    at = last.index(c)
    for i, (name, k, x) in enumerate((("the third part of the code is damaged", len(c) - 9, 4), ("its list of places too", 9, 1), ("its size", 4, 255))):
        b = bytearray(last)
        b[at + k] ^= x
        (d / ("third%d.bin" % i)).write_bytes(b)
        o = run(p[:j] + [d / ("third%d.bin" % i)] + p[j + 1:])
        check("refused: " + name, "Send them all again" in o, o)
    e = tmp / "without"
    e.mkdir()
    (e / "ARCH84.py").write_text("print(1)")
    subprocess.run([MP / "mpy-cross/mpy-cross", "-o", e / "ARCH84.mpy", e / "ARCH84.py"], check=True)
    subprocess.run([sys.executable, T / "mk_xip.py", QDEFS, e, e / "ARCH84.mpy"], check=True, stdout=subprocess.DEVNULL)
    o = run(packs(e))
    check("refused: packs without it", "Send them all again" in o, o)
    o = run(p + [p[1]], r"exit\n")                   # left over from an earlier, larger set
    check("an old pack after the last one does no harm", "VERDICT: PASS" in o, o)


def memory():
    o = run(packs(IMG), r"free\nexit\n")
    m = re.search(r"Mem: +(\d+) +(\d+) +(\d+)", o)
    check("free at the prompt: %s of %s" % (m and m.group(3), m and m.group(1)), bool(m) and int(m.group(3)) > 60000, o)


def commands():
    # "..." % x, .count(), reversed(), memoryview(): switched off in the port once, and Arch84 needs them
    o = run(packs(IMG), r'find / -name "p*" | head -4\nseq 3 | tac\necho a,b | tr , -\nexit\n')
    check("commands that format text", "VERDICT: PASS" in o and "internal error" not in o and "/proc" in o and "a-b" in o, o)
    d = tmp / "mv"
    d.mkdir()
    (d / "ARCH84.py").write_text("""a = memoryview(b"abcdef")[2:4]
import time
t = time.ticks_ms()
time.sleep(1.5)
n = time.ticks_diff(time.ticks_ms(), t)
print("<", 1500 <= n < 1540, time.ticks_diff(3, 0x3FFFFFFE), time.monotonic(), "%d %s" % (5, "x"), "aba".count("a"), list(reversed([1, 2])), bytes(a), ">")
import math, urandom
urandom.seed(3)
print("[", "%.6f %.6f %.4f" % (math.sin(1), math.atan2(1, 2), 2.0 ** 0.5), sorted({3, 1, 2} | {5} - {1}), sorted(map(math.floor, (2.5, 1.5))), 0 <= urandom.getrandbits(8) < 256, "]")
""")
    subprocess.run([MP / "mpy-cross/mpy-cross", "-o", d / "ARCH84.mpy", d / "ARCH84.py"], check=True)
    subprocess.run([sys.executable, T / "mk_xip.py", QDEFS, d, d / "ARCH84.mpy", *CODE], check=True, stdout=subprocess.DEVNULL)
    o = run(packs(d))
    check("what the interpreter must have", "< True 5 266465 5 x 2 [2, 1] b'cd' >" in o, o)
    check("the third part: called, through tables, and calling back", "[ 0.841471 0.463648 1.4142 [1, 2, 3, 5] [1, 2] True ]" in o, o)


def way_out():
    o = run(packs(IMG), r"while true; do true; done\n", HELD="15 54")
    check("2ND and CLEAR held leave an endless loop", "left by 2ND+CLEAR" in o and "VERDICT: PASS" in o, o)
    o = run(packs(IMG), r"sleep 60\\n", HELD="15 54")
    check("and a sleep", "left by 2ND+CLEAR" in o and "VERDICT: PASS" in o, o)
    o = run(packs(IMG), "echo", HELD="15 54")
    check("and a prompt that waits for a key", "left by 2ND+CLEAR" in o and "VERDICT: PASS" in o, o)
    o = run(packs(IMG), r"echo a > f\nexit\n", HELD="54")
    check("one of them alone does not", "left by" not in o and "VERDICT: PASS" in o, o)


def stack():
    o = run(packs(IMG), r"echo a | wc\necho b > f\nsync\nexit\n", DEPTH="1", ARCHIVE=str(tmp / "s.bin"))
    m = re.search(r"depth=(\d+)", o)
    check("stack: %s bytes" % (m and m.group(1)), "VERDICT: PASS" in o and 0 < int(m.group(1)) < 12000, o)      # (the calculator has 30 KB; a save takes 4 of them for the compressor)


with ThreadPoolExecutor(6) as pool:
    for f in [pool.submit(t) for t in (modules, refused, memory, commands, way_out, stack)]:
        f.result()
shutil.rmtree(tmp)
print("FAILED: " + ", ".join(bad) if bad else "PASS")
sys.exit(bool(bad))
