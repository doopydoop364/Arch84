"""Arch84 in flash, seen from the computer: its save records, its parts, and the way back to a screen where USB is safe.

A list NAME of its save is one Archive record NAMEA or NAMEB (native/mpflash/port/arch84_store.c): 'A' '8' turn count, count x 5
bytes, a sum. After `cryptsetup encrypt` it is NAMEC or NAMED: 'A' '9' turn count, 12 random bytes, the hidden ones, 16 that only the
key can make, the sum; A84E is the real A84 then, and A84K holds the key, locked with the passphrase (A84QD.py). Here each becomes a list container as the calculator sends one, so a84backup and its backups need to know nothing
of this. Everything is asked for by exact name, after a fresh start of the calculator (never with EVOKER in memory)."""
import hashlib
import hmac
import struct
import time

SIDES = ("A", "B")
HIDDEN = ("C", "D")                     # the same two of an encrypted list
SAVES = ["A84", "A84E", "A84K", "A84C", "A84Q", "ZTM"] + ["SHIS%d" % i for i in range(10)]
PARTS = [m + chr(c) for m in ("mpi", "mqi") for c in range(ord("a"), ord("z") + 1)]
SLOTS = ["evp" + chr(c) for c in range(ord("a"), ord("p") + 1)]
FILLER = "evpz"
PAIRS = ["NETKEYE", "NETKEYF", "NETSSHE", "NETSSHF", "NETOWNE", "NETOWNF"]    # the keys of paired computers, of the servers that ssh knows, and the user's (arch84_keys.c)


def item(evo, name):
    return {"type": 15, "tokName": evo.token_encode_name(name), "name": name}


PAUSE = 0.05


def read(evo, name, again=True):
    """the bytes of an Archive record, or None"""
    try:
        raw = evo._get_request("hh01/get/hh01/xfr/" + evo.variable_resource_name(item(evo, name)))
    except TimeoutError:
        if not again:
            raise
        return read(evo, name, False)       # (a read changes nothing: once more)
    except RuntimeError as e:
        if "NF (" in str(e):
            return None
        raise
    time.sleep(PAUSE)       # the last "received" is still on its way; the next request empties the line, and the calculator would wait for it
    data = evo.cbor_loads(raw).get("data")
    return bytes(data) if isinstance(data, (bytes, bytearray)) else b""


def fnv(b):
    h = 2166136261
    for c in b:
        h = (h ^ c) * 16777619 & 0xFFFFFFFF
    return struct.pack("<I", h)


def whole(raw):
    """is this a save record, encrypted or not, that was finished?"""
    return (raw is not None and len(raw) >= 8 and raw[:2] in (b"A8", b"A9") and raw[3] <= 100
            and len(raw) == 8 + raw[3] * 5 + (28 if raw[1:2] == b"9" else 0) and fnv(raw[:-4]) == raw[-4:])


def unpack(b):
    return [int.from_bytes(b[i:i + 5], "big") + 0.5 for i in range(0, len(b), 5)]


def body(raw):
    """-> (turn, numbers) of a whole save record that is not encrypted, else None"""
    return (raw[2], unpack(raw[4:-4])) if whole(raw) and raw[1:2] == b"8" else None


def record(nums, turn=0):
    b = bytes((0x41, 0x38, turn & 255, len(nums))) + b"".join(int(x).to_bytes(5, "big") for x in nums)
    return b + fnv(b)


def chacha(key, nonce, data):
    """ChaCha20 (RFC 8439), the first block is number 1"""
    out = b""
    for at in range(0, len(data), 64):
        s = list(struct.unpack("<4I", b"expand 32-byte k") + struct.unpack("<8I", key) + (at // 64 + 1,) + struct.unpack("<3I", nonce))
        w = s[:]
        for _ in range(10):
            for q in ((0, 4, 8, 12), (1, 5, 9, 13), (2, 6, 10, 14), (3, 7, 11, 15), (0, 5, 10, 15), (1, 6, 11, 12), (2, 7, 8, 13), (3, 4, 9, 14)):
                a, b, c, d = q
                for x, y, z, r in ((a, b, d, 16), (c, d, b, 12), (a, b, d, 8), (c, d, b, 7)):
                    w[x] = w[x] + w[y] & 0xFFFFFFFF
                    v = w[z] ^ w[x]
                    w[z] = (v << r | v >> 32 - r) & 0xFFFFFFFF
        out += bytes(a ^ b for a, b in zip(data[at:at + 64], struct.pack("<16I", *[(x + y) & 0xFFFFFFFF for x, y in zip(w, s)])))
    return out


def unlock(header, word):
    """the key that A84K (its numbers) holds, or None: another passphrase"""
    n = [int(x) for x in header]
    if len(n) != 78 or n[0] != 8487 or max(n[2:]) > 255:
        raise ValueError("the header of the encryption (A84K) is damaged")
    b = bytes(n[2:])
    key = bytes(x ^ y for x, y in zip(b[12:44], hashlib.pbkdf2_hmac("sha256", word.encode(), b[:12], n[1])))
    return key if hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", key, b[:12], 1), b[44:]) else None


def reveal(evo, name, raw, key):
    """the numbers in the encrypted record of the list NAME; ValueError: not what was stored under this name"""
    sub = lambda what: hmac.new(key, what, "sha256").digest()
    if not hmac.compare_digest(hmac.new(sub(b"arch84 mac"), evo.token_encode_name(name) + raw[:-20], "sha256").digest()[:16], raw[-20:-4]):
        raise ValueError("list " + name + " is damaged")
    return unpack(chacha(sub(b"arch84 cipher"), raw[4:16], raw[16:-20]))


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


def newest(evo, name, sides=SIDES):
    """-> (name with its side, bytes) of the later one that is whole, or None"""
    best = None
    for s in sides:
        raw = read(evo, name + s)
        if whole(raw) and (best is None or 0 < (raw[2] - best[1][2]) & 255 < 128):
            best = name + s, raw
    return best


def get(evo, name):
    """the list NAME of a save in flash as a list container, or None"""
    best = newest(evo, name)
    b = best and body(best[1])
    return container(evo, name, b[1]) if b else None


def encrypted(evo):
    """has `cryptsetup encrypt` run on this calculator? (A84QD.on)"""
    best = newest(evo, "A84")
    b = best and body(best[1])
    return b is not None and len(b[1]) == 6 and int(b[1][1]) == 3


def there(evo):
    """is a save of Arch84 in flash on this calculator?"""
    return any(body(read(evo, "A84" + s)) is not None for s in SIDES)


def title(raw):
    return raw[12:28].split(b"\0", 1)[0]


def saves(evo, gap=40, sides=None, live=False):
    """-> [(name, bytes, ours?)] of all saved lists, both sides, what makes the save live first. `gap`: so many file lists that are
    missing in a row are the end of them; `sides`: these names, whether files were ever encrypted or not; `live`: only what a
    backup of encrypted files needs, a question takes 0.05 to 0.1 s"""
    out = []

    def look(name):
        raw = read(evo, name)
        if raw is not None:
            out.append((name, raw, raw[:2] in (b"A8", b"A9")))      # (whole or cut off)
        return raw is not None

    def both(name):
        return any([look(name + s) for s in sides])

    def series(names, gap):
        miss = 0
        for n in names:
            miss = 0 if both(n) else miss + 1
            if miss >= gap:
                return
    every, sides = sides, SIDES + HIDDEN
    for n in SAVES[:4]:
        both(n)
    if not every and not any(n[:4] in ("A84E", "A84K", "A84C") for n, raw, my in out):
        sides = SIDES                       # (never encrypted: half as many questions)
    if live and not any(n[:4] == "A84C" for n, raw, my in out):
        sides = HIDDEN                      # (all are converted)
    for n in SAVES[4:]:
        both(n)
    for p in "SQT":
        for slot in range(10):
            series(("%s%d%03d" % (p, slot, i) for i in range(1000)), 1 if live else 10)
    series(("X%04d" % i for i in range(10000)), gap)
    if any([both("VIX"), both("V010000")]):      # snapshots (A84D2)
        for n in range(1, 100):
            for name in ("VM%02d" % n, "VD%02d" % n):
                series([name], 1)
            series(("VU%02d%02d" % (n, i) for i in range(100)), 1)
            series(("V%02d0%03d" % (n, i) for i in range(1000) if (n, i) != (1, 0)), 1 if n > 1 else 2)
    return out


def records(evo):
    """-> {name: bytes} of an encrypted save as it is: of each list the side that counts, with all snapshots. Nobody can see without the
    key whether a list behind a long gap is missing (a84backup.check with a key does)"""
    best = {}
    for n, raw, my in saves(evo, 200, live=True):
        old = best.get(n[:-1])
        if whole(raw) and (old is None or (n[-1] in HIDDEN) > (old[0][-1] in HIDDEN)
                           or (n[-1] in HIDDEN) == (old[0][-1] in HIDDEN) and 0 < (raw[2] - old[1][2]) & 255 < 128):
            best[n[:-1]] = n, raw
    return dict(best.values())


def native(evo):
    """is Arch84 in flash on this calculator (with a save or without)?"""
    return there(evo) or (read(evo, "mpix") or b"")[:3] == b"MPX"


def put(evo, name, data):
    """an Archive record, as the calculator itself keeps it"""
    tok = evo.token_encode_name(name) + b"\0\0"
    b = b"\xbf" + evo.cbor_text("metaData") + b"\xbf"
    for k, v in (("type", 15), ("version", 1), ("flags", 0)):
        b += evo.cbor_text(k) + evo.cbor_uint(v)
    b += evo.cbor_text("name") + evo.cbor_bytes(tok) + b"\xff" + evo.cbor_text("version") + evo.cbor_uint(1)
    b += evo.cbor_text("size") + evo.cbor_uint(len(data)) + evo.cbor_text("data") + evo.cbor_bytes(data) + b"\xff"
    evo._put_request("hh01/xfr/" + evo.variable_resource_name(item(evo, name)) + "&memtarget=1&policy=1", b + evo.evo_checksum(b).to_bytes(2, "big"))
    time.sleep(PAUSE)
    if read(evo, name) != data:
        raise ValueError("record " + name + " did not read back correctly: run restore again")


def replace(evo, new):
    """{name: bytes} in place of the save that is there (and of its snapshots). Cut short, there is none: A84 goes first and comes last"""
    old = saves(evo, sides=SIDES + HIDDEN)
    for n, raw, my in old:
        if n in new and not my:
            raise ValueError(n + " belongs to another program")
    for n, raw, my in old:
        if my:
            evo._put_request("hh01/del/" + evo.variable_resource_name(item(evo, n)), b"\x00")
            time.sleep(PAUSE)
            if read(evo, n) is not None:
                raise ValueError(n + " could not be deleted: run restore again")
    for n in sorted(new, key=lambda n: (n[:-1] == "A84", n[:3] == "A84", n)):
        put(evo, n, new[n])


def find(evo, say=lambda s: None):
    """-> [(name, bytes, ours?)] of all that belongs to Arch84 in flash: first what makes the save live, the loader last"""
    say("saved files")
    out = saves(evo)

    say("parts of the system")
    parts = {n: read(evo, n) for n in PARTS}
    known = {n for n, raw in parts.items() if raw is not None and (raw[:4] in (b"APK1", b"A84M") or n[3] == "x" and raw[:3] == b"MPX")}
    for n, raw in parts.items():
        if raw is None:
            continue
        out.append((n, raw, n in known or n[3] == "m" and any(k[:3] == n[:3] for k in known)))      # (mpim is code without a mark: ours beside the others)
    for n in PAIRS:
        raw = read(evo, n)
        if raw is not None:
            out.append((n, raw, raw[:2] in (b"K1", b"K2")))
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
