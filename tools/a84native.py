"""Arch84 in flash, seen from the computer: its save records, its parts, and the way back to a screen where USB is safe.

A list NAME of its save is one Archive record NAMEA or NAMEB (native/mpflash/port/arch84_store.c): 'A' '8' turn count, count x 5
bytes, a sum. Here each becomes a list container as the calculator sends one, so a84backup and its backups need to know nothing
of this. Everything is asked for by exact name, after a fresh start of the calculator (never with EVOKER in memory)."""
import struct
import time

SIDES = ("A", "B")
SAVES = ["A84", "A84Q", "ZTM"] + ["SHIS%d" % i for i in range(10)]
PARTS = [m + chr(c) for m in ("mpi", "mqi") for c in range(ord("a"), ord("z") + 1)]
SLOTS = ["evp" + chr(c) for c in range(ord("a"), ord("p") + 1)]
FILLER = "evpz"


def item(evo, name):
    return {"type": 15, "tokName": evo.token_encode_name(name), "name": name}


def read(evo, name):
    """the bytes of an Archive record, or None"""
    try:
        raw = evo._get_request("hh01/get/hh01/xfr/" + evo.variable_resource_name(item(evo, name)))
    except RuntimeError as e:
        if "NF (" in str(e):
            return None
        raise
    data = evo.cbor_loads(raw).get("data")
    return bytes(data) if isinstance(data, (bytes, bytearray)) else b""


def body(raw):
    """-> (turn, numbers) of a whole save record, else None"""
    if raw is None or len(raw) < 8 or raw[:2] != b"A8" or raw[3] > 100 or len(raw) != 8 + raw[3] * 5:
        return None
    h = 2166136261
    for c in raw[:-4]:
        h = (h ^ c) * 16777619 & 0xFFFFFFFF
    if h != struct.unpack("<I", raw[-4:])[0]:
        return None
    return raw[2], [int.from_bytes(raw[4 + 5 * i:9 + 5 * i], "big") + 0.5 for i in range(raw[3])]


def record(nums, turn=0):
    b = bytes((0x41, 0x38, turn & 255, len(nums))) + b"".join(int(x).to_bytes(5, "big") for x in nums)
    h = 2166136261
    for c in b:
        h = (h ^ c) * 16777619 & 0xFFFFFFFF
    return b + struct.pack("<I", h)


def container(evo, name, nums):
    """a list of real numbers as the calculator sends it (a84backup.numbers reads it)"""
    def element(x):
        s = "%.17e" % x
        d = (s[0] + s[2:19]).rjust(18, "0")
        return bytes.fromhex(d)[::-1] + bytes((1, int(s[s.index("e") + 1:]) & 255, 0x23))
    data = b"\xe5" + b"".join(element(x) for x in reversed(nums)) + b"\0" * 9
    out = b"\xbf" + evo.cbor_text("metaData") + b"\xbf" + evo.cbor_text("type") + evo.cbor_uint(1)
    out += evo.cbor_text("name") + evo.cbor_bytes(b"6\xe8" + evo.token_encode_name(name)) + b"\xff"
    out += evo.cbor_text("type") + evo.cbor_uint(0) + evo.cbor_text("len") + evo.cbor_uint(len(nums))
    return out + evo.cbor_text("size") + evo.cbor_uint(len(data)) + evo.cbor_text("data") + evo.cbor_bytes(data) + b"\xff"


def get(evo, name):
    """the list NAME of a save in flash (the later side, if both are whole) as a list container, or None"""
    best = None
    for s in SIDES:
        b = body(read(evo, name + s))
        if b is not None and (best is None or 0 < (b[0] - best[0]) & 255 < 128):
            best = b
    return None if best is None else container(evo, name, best[1])


def there(evo):
    """is a save of Arch84 in flash on this calculator?"""
    return any(body(read(evo, "A84" + s)) is not None for s in SIDES)


def title(raw):
    return raw[12:28].split(b"\0", 1)[0]


def find(evo, say=lambda s: None):
    """-> [(name, bytes, ours?)] of all that belongs to Arch84 in flash: first what makes the save live, the loader last"""
    out = []

    def look(name):
        raw = read(evo, name)
        if raw is not None:
            out.append((name, raw, body(raw) is not None or raw[:2] == b"A8"))      # (or one that was cut off)
        return raw is not None

    def series(names, gap):
        miss = 0
        for n in names:
            miss = 0 if look(n + "A") | look(n + "B") else miss + 1
            if miss >= gap:
                return
    say("saved files")
    for n in SAVES:
        look(n + "A")
        look(n + "B")
    for p in "SQT":
        for slot in range(10):
            series(("%s%d%03d" % (p, slot, i) for i in range(1000)), 10)
    series(("X%04d" % i for i in range(10000)), 40)
    if any([look("VIX" + s) for s in SIDES] + [look("V010000" + s) for s in SIDES]):      # snapshots (A84D2)
        for n in range(1, 100):
            for name in ("VM%02d" % n, "VD%02d" % n):
                series([name], 1)
            series(("VU%02d%02d" % (n, i) for i in range(100)), 1)
            series(("V%02d0%03d" % (n, i) for i in range(1000) if (n, i) != (1, 0)), 1 if n > 1 else 2)
    say("parts of the system")
    parts = {n: read(evo, n) for n in PARTS}
    known = {n for n, raw in parts.items() if raw is not None and (raw[:4] == b"APK1" or n[3] == "x" and raw[:3] == b"MPX")}
    for n, raw in parts.items():
        if raw is None:
            continue
        out.append((n, raw, n in known or n[3] == "m" and any(k[:3] == n[:3] for k in known)))      # (mpim is code without a mark: ours beside the others)
    raw = read(evo, FILLER)
    if raw is not None:
        out.append((FILLER, raw, raw[:13] == b"ARCH84 filler"))
    for n in SLOTS + ["mploader"]:          # (EVOKER 1 names its apps by slots; ours for EVOKER 2 is the file MPLOADER, its title ARCH84)
        raw = read(evo, n)
        if raw is not None and title(raw) in (b"MPLOADER", b"ARCH84"):
            out.append((n, raw, True))
    return out


def restart(calc, limit=60):
    """from any screen (EVOKER, after `exit` in Arch84) to the home screen of a freshly started calculator. Clears its RAM."""
    calc.patient(calc.e.reboot)
    time.sleep(5)
    calc.wait(("home",), limit)             # "RAM cleared"
    calc.keys(0x0F)
    calm = 0
    for _ in range(30):                     # (the first screen, which looks like home, stays a moment before the menu comes)
        time.sleep(1)
        s = calc.state()
        calm = calm + 1 if s == "home" else 0
        if calm == 3:
            return
        if s == "menu":
            calc.keys(0x09)
    calc.wait(("home",), 1)


def closed(calc, limit=60):
    """waits until the black screen of Arch84 is gone"""
    t0 = time.time()
    n = 0
    while time.time() - t0 < limit:
        n = n + 1 if calc.state() not in ("arch", "none") else 0
        if n == 2:
            return
        time.sleep(1)
    raise RuntimeError("Arch84 is still on the screen")
