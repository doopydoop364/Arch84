#!/usr/bin/env python3
"""Turn .mpy modules into packs whose code runs where it lies in flash (NATIVE_PLAN, update 10).

A .mpy cannot run in place: it says its names (qstrs) as text, and the loader puts their numbers into a copy of the code.
Here every name gets its number now. The numbers follow those of the firmware (its generated qstr list), so packs and
firmware belong together: the sum of the names says so, and port/pack.c refuses anything else.

Pack ('APK1', as the EVOKER loader wants it): u32 magic, u32 count, count x {name_off, name_len, data_off, data_len}, ...
  "#id"   u32 sum of the names, u32 number of this pack, u32 how many packs, u32 how many names the firmware has, u32 their sum
  "#qs"   (pack 0) u32 count, u16 bucket[257] (first name of each hash), u16 offset[count], names {hash, len, text, 0}
  "X.mpy" a function: uint code_len, uint n_obj, uint n_functions, code, u16 argument names, objects, functions
  object: 'q' u16 name | 's' or 'b' uint len, text, 0 | 'f' 8 bytes | 'i' uint len, digits | 'e'

Usage: mk_xip.py qstrdefs.generated.h outdir A84FS.mpy ... [--first N] [--core "NAMES"] [--optional "C=NAMES;K=NAMES"]
--first: the first N modules are the start-up ones; --core: these are never in the packs that may be missing
--optional: these modules go into opt_C.bin, opt_K.bin, ... (MP?C, MP?K): Arch84 starts without them too. Their names are in the table of pack 0,
  as one name must have one number everywhere. Their "#id" comes last: u32 sum of the names, u32 the letter, u32 CRC32 of all before the "#id"
"""
import ast, importlib.util, os, re, struct, sys, zlib
from pathlib import Path

LIMIT = int(os.environ.get("PACK_LIMIT", 64800))    # what stores and updates takes 65,000 (less: a test with more packs)
LISTED = 8               # their last letters are P, Q, R...: a ninth would be X, the header (native/mploader/pick.h). So the header says 8 at most,
MOST = 10                # and the interpreter finds MP?Y and MP?Z itself (port/pack.c). It starts without those two if it must
OPTIONAL = "ABCDEFGHIJKLNO"  # the loader looks for none of these letters, nor does an older updater
MP = Path(os.environ.get("MICROPYTHON", Path.home() / "arch84-mpflash" / "micropython"))
sys.path[:0] = [str(MP / "py"), str(MP / "tools")]
spec = importlib.util.spec_from_file_location("mpytool", MP / "tools" / "mpy-tool.py")
T = importlib.util.module_from_spec(spec)
spec.loader.exec_module(T)
T.config.native_arch = 0


def qhash(b):
    h = 5381
    for c in b:
        h = (h * 33 ^ c) & 0xffffffff
    return (h & 0xff) or 1


def firmware_names(path):
    out = []
    for m in re.finditer(r'^QDEF\(\w+, \(const byte\*\)("(?:[^"\\]|\\.)*") ("(?:[^"\\]|\\.)*")\)$', open(path).read(), re.M):
        head, text = (ast.literal_eval("b" + g) for g in m.groups())
        assert len(out) == 0 or (head[0] == qhash(text) and head[1] == len(text)), m.group()
        out.append(text)
    assert out[:2] == [b"", b""] and len(out) == len(re.findall(r"^QDEF\(", open(path).read(), re.M))
    return out


def uint(n):
    out = [n & 127]
    while n > 127:
        n >>= 7
        out.append(n & 127 | 128)
    return bytes(reversed(out))


def slots(rc):
    """Where the code has the number of a name."""
    yield rc.ip2
    yield rc.ip2 + 2
    ip = rc.ip
    while ip < len(rc.bytecode):
        f, size = T.mp_opcode_format(rc.bytecode, ip, True)
        if f == T.MP_BC_FORMAT_QSTR:
            yield ip + 1
        ip += size
    assert ip == len(rc.bytecode)


def name_of(rc, at):
    return T.global_qstrs[rc.bytecode[at] | rc.bytecode[at + 1] << 8].str.encode()


def walk(rc):
    yield rc
    for c in rc.raw_codes:
        yield from walk(c)


def encode(rc, num):
    code = bytearray(rc.bytecode)
    for at in slots(rc):
        struct.pack_into("<H", code, at, num[name_of(rc, at)])
    out = uint(len(code)) + uint(len(rc.objs)) + uint(len(rc.raw_codes)) + code
    out += b"".join(struct.pack("<H", num[T.global_qstrs[q].str.encode()]) for q in rc.qstrs)
    for o in rc.objs:
        if o is Ellipsis:
            out += b"e"
        elif isinstance(o, float):
            out += b"f" + struct.pack("<d", o)
        elif isinstance(o, int):
            out += b"i" + uint(len(str(o))) + str(o).encode()
        elif isinstance(o, bytes):
            out += b"b" + uint(len(o)) + o + b"\0"
        else:
            b = o.encode()
            out += b"q" + struct.pack("<H", num[b]) if b in num else b"s" + uint(len(b)) + b + b"\0"
    return bytes(out) + b"".join(encode(c, num) for c in rc.raw_codes)


def decode(b, names):
    """The way port/pack.c reads it; as plain values, to compare."""
    pos = 0

    def take(n):
        nonlocal pos
        pos += n
        return b[pos - n:pos]

    def number():
        n = 0
        while True:
            c = take(1)[0]
            n = n << 7 | c & 127
            if c < 128:
                return n

    def u16():
        return struct.unpack("<H", take(2))[0]

    def fun():
        size, n_obj, n_fun = number(), number(), number()
        code = take(size)
        ip, ip2, prelude = T.extract_prelude(code, 0)
        args = [names[u16()] for _ in range(prelude[3] + prelude[4])]
        objs = []
        for _ in range(n_obj):
            k = take(1)
            if k == b"q":
                objs.append(names[u16()].decode())
            elif k == b"e":
                objs.append(Ellipsis)
            elif k == b"f":
                objs.append(struct.unpack("<d", take(8))[0])
            else:
                t = take(number())
                assert k == b"i" or take(1) == b"\0"
                objs.append(int(t) if k == b"i" else t if k == b"b" else t.decode())
        return code, args, objs, [fun() for _ in range(n_fun)]

    out = fun()
    assert pos == len(b)
    return out


def same(rc, d, names):
    code, args, objs, funs = d
    at = list(slots(rc))
    assert [name_of(rc, a) for a in at] == [names[code[a] | code[a + 1] << 8] for a in at]
    a, b = bytearray(rc.bytecode), bytearray(code)
    for i in at:
        a[i:i + 2] = b[i:i + 2] = b"\0\0"
    assert a == b and args == [T.global_qstrs[q].str.encode() for q in rc.qstrs]
    assert [(type(o), o) for o in objs] == [(type(o), o) for o in rc.objs] and len(funs) == len(rc.raw_codes)
    for c, f in zip(rc.raw_codes, funs):
        same(c, f, names)


def pack(entries):
    pos = 8 + 16 * len(entries)
    index, body = b"", b""
    for name, _ in entries:
        index += struct.pack("<II", pos + len(body), len(name))
        body += name.encode()
    out = b""
    for i, (name, data) in enumerate(entries):
        body += bytes(-(pos + len(body)) % 4)
        out += index[i * 8:i * 8 + 8] + struct.pack("<II", pos + len(body), len(data))
        body += data
    return b"APK1" + struct.pack("<I", len(entries)) + out + body


def spread(qs, blobs):
    packs, room = [[("#qs", qs)]], [LIMIT - len(qs) - 100]
    for name, b in blobs:
        need = 16 + len(name.encode()) + (len(b) + 3 & ~3)       # as pack() lays it out; the 100 are for its head and "#id"
        i = next((i for i, r in enumerate(room) if need <= r), len(packs))
        if i == len(packs):
            packs.append([])
            room.append(LIMIT - 100)
        packs[i].append((name, b))
        room[i] -= need
    return packs, room


def optional(build, letter, blobs):
    body = pack(blobs + [("#id", bytes(12))])
    data = body[:-12] + struct.pack("<III", build, ord(letter), zlib.crc32(body[:-12]))
    assert len(data) < 65000, "optional pack %s: %d bytes" % (letter, len(data))
    return data


def main(argv):
    first = 0
    extra = {}                                                  # module -> letter
    if "--optional" in argv:
        i = argv.index("--optional")
        for part in argv[i + 1].split(";"):
            letter, names = part.strip().split("=")
            assert letter in OPTIONAL and letter not in extra.values(), part
            extra.update((m + ".mpy", letter) for m in names.split())
        del argv[i:i + 2]
    if "--first" in argv:
        i = argv.index("--first")
        first = int(argv[i + 1])
        del argv[i:i + 2]
    code = head = None
    core = set()
    if "--core" in argv:
        i = argv.index("--core")
        core = {m + ".mpy" for m in argv[i + 1].split()}
        del argv[i:i + 2]
    if "--code" in argv:                                        # FILE: the third part of the interpreter (mk_mpimage2.py), as "#c"
        i = argv.index("--code")
        code = Path(argv[i + 1]).read_bytes()
        del argv[i:i + 2]
    if "--head" in argv:                                        # IN OUT TIME: mpix, which says how many packs there are and when it was built
        i = argv.index("--head")
        head = argv[i + 1:i + 4]
        del argv[i:i + 4]
    fw, outdir = firmware_names(argv[1]), Path(argv[2])
    mods = [(os.path.basename(p), T.read_mpy(p)) for p in argv[3:]]
    num = {b: i for i, b in enumerate(fw) if i}                 # (0 is "no name", 1 the empty one)
    table, size = [], 4 + 514

    def add(b):
        nonlocal size
        if b in num:
            return
        assert len(b) < 256, b
        num[b] = -1
        table.append(b)
        size += len(b) + 5

    for _, m in mods:
        for rc in walk(m):
            for at in slots(rc):
                add(name_of(rc, at))
            for q in rc.qstrs:
                add(T.global_qstrs[q].str.encode())
    # A text as a name needs no memory at all (else 16 bytes): those of the start-up modules, as many as fit.
    for _, m in mods[:first]:
        for rc in walk(m):
            for o in rc.objs:
                # (not the build id: a new name moves the numbers of the others, and with them every pack)
                if isinstance(o, str) and not re.match(r"\d{9,}\.\w+\+?$", o) and len(o.encode()) < 256 and size + len(o.encode()) + 5 < LIMIT - 200:
                    add(o.encode())
    table.sort(key=lambda b: (qhash(b), b))
    for i, b in enumerate(table):
        num[b] = len(fw) + i
    names = fw + table
    assert len(names) < 65536

    hashes = [qhash(b) for b in table]
    text, offs = b"", []
    start = 4 + 514 + 2 * len(table)
    for b in table:
        offs.append(start + len(text))
        text += bytes([qhash(b), len(b)]) + b + b"\0"
    assert not offs or offs[-1] < 65536
    qs = struct.pack("<I", len(table)) + struct.pack("<257H", *[sum(h < k for h in hashes) for k in range(257)])
    qs += struct.pack("<%dH" % len(offs), *offs) + text

    blobs = []
    for name, m in mods:
        b = encode(m, num)
        same(m, decode(b, names), names)
        blobs.append((name, b))
    fsum = 0
    for b in fw[1:]:
        for c in bytes([qhash(b), len(b)]) + b:
            fsum = (fsum * 33 ^ c) & 0xffffffff
    # Packs fit together when their names have the same numbers. (Not a sum of all the code: then a change in one module
    # would change every pack, and an update would have to download them all)
    build = zlib.crc32(qs, fsum)

    assert not [m for m in extra if m not in dict(blobs) or m in core or m in [n for n, _ in mods[:first]]], "optional: not there, or needed"
    apart = [(n, b) for n, b in blobs if n in extra]
    blobs = [(n, b) for n, b in blobs if n not in extra]

    # Each into the first pack that has room, in this order: no gaps, and a change moves few modules to another pack.
    blobs += [("#c", code)] if code else []
    packs, room = spread(qs, blobs)
    if len(packs) > LISTED:                 # the large one first, small ones fill the rest: that can save a pack
        packs, room = spread(qs, sorted(blobs, key=lambda x: x[0] != "#c"))
    for small in (1000, 2000, 3000, 4000, 6000, 8000):     # or the small ones at the end, by size, into the gaps: as few as that takes
        if len(packs) > LISTED:
            packs, room = spread(qs, sorted(blobs, key=lambda x: (0, 0) if x[0] == "#c" else (1, 0) if len(x[1]) >= small else (2, -len(x[1]))))
    if len(packs) > LISTED:
        packs, room = spread(qs, sorted(blobs, key=lambda x: x[0] != "#c" and x[0] not in core))
        late = [n for p in packs[LISTED:] for n, _ in p if n == "#c" or n in core]
        assert not late, "in a pack that may be missing: %s" % late
    assert len(packs) <= MOST, "%d packs, the loader takes %d" % (len(packs), MOST)
    for old in outdir.glob("pack*.bin"):
        old.unlink()
    for i, e in enumerate(packs):
        data = pack([("#id", struct.pack("<5I", build, i, len(packs), len(fw), fsum))] + e)
        assert len(data) < 65000
        (outdir / ("pack%d.bin" % i)).write_bytes(data)
    for old in outdir.glob("opt_?.bin"):
        old.unlink()
    for letter in sorted(set(extra.values())):
        (outdir / ("opt_%s.bin" % letter)).write_bytes(optional(build, letter, [e for e in apart if extra[e[0]] == letter]))
    if head:
        x = bytearray(Path(head[0]).read_bytes())
        x[64:72] = struct.pack("<II", int(head[2]), min(len(packs), LISTED))
        Path(head[1]).write_bytes(x)
    print("%d modules in %d packs, %d bytes (room for %d); %d names (+%d of the firmware), build %08x" % (
        len(mods), len(packs), sum(p.stat().st_size for p in outdir.glob("pack*.bin")), sum(room) + (MOST - len(packs)) * LIMIT, len(table), len(fw), build))


if __name__ == "__main__":
    main(sys.argv[:])
