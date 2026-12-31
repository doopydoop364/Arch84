#!/usr/bin/env python3
"""The native module (native/netmod) and what loads it (port/arch84_mod.c), built for the calculator and run in an emulated processor.

Needs devkitARM, and unicorn and pyelftools as the build does:  ~/arch84-mpflash/.venv-emu/bin/python3 native/mpflash/tools/test_mod.py"""
import hashlib, random, struct, subprocess, sys, tempfile
from pathlib import Path
from unicorn import *
from unicorn.arm_const import *

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "tools"), str(ROOT)]
import A84NS
import a84link
import a84pair
CC = "/opt/devkitpro/devkitARM/bin/arm-none-eabi-"
CPU = "-mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft -Os -std=c99 -Wall -Wextra -Werror -ffreestanding".split()
CODE, FILE, RAM, STACK, RET = 0x24000000, 0x00B00000, 0x24100000, 0x24200000, 0x10000000
R = [UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_R4, UC_ARM_REG_R5, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8, UC_ARM_REG_R9, UC_ARM_REG_R10, UC_ARM_REG_R11]
STUBS = """
#include <stdint.h>
#include <string.h>
void *memcpy(void *a, const void *b, size_t n) { uint8_t *x = a; const uint8_t *y = b; while (n--) *x++ = *y++; return a; }
void *memset(void *a, int c, size_t n) { uint8_t *x = a; while (n--) *x++ = (uint8_t)c; return a; }
__attribute__((naked)) int arch84_sha(const void *p, uint32_t n, uint8_t *to) { __asm__("nop\\n bx lr"); }
__attribute__((naked)) uint32_t clock_ms(void) { __asm__("nop\\n bx lr"); }
__attribute__((naked)) int random_(void) { __asm__("nop\\n bx lr"); }
__attribute__((naked)) int sha_(void) { __asm__("nop\\n bx lr"); }
__attribute__((naked)) int keys_(void) { __asm__("nop\\n bx lr"); }
__attribute__((naked)) int ask_(void) { __asm__("nop\\n bx lr"); }
"""


def sh(*a): subprocess.run([str(x) for x in a], check=True)


def build(t):
    sh("bash", ROOT / "native/netmod/build.sh", t, sys.executable)
    (t / "stubs.c").write_text(STUBS)
    sh(CC + "gcc", *CPU, "-Wno-unused-parameter", "-DMOD_ALONE", "-fno-builtin", "-fno-ipa-icf", "-nostdlib", "-I", ROOT / "native/netmod", "-I", t, ROOT / "native/mpflash/port/arch84_mod.c", t / "stubs.c",
       "-Wl,-Ttext=%#x" % CODE, "-Wl,-e,arch84_mod_load", "-o", t / "door.elf")
    sh(CC + "objcopy", "-O", "binary", t / "door.elf", t / "door.bin")
    names = {}
    for ln in subprocess.run([CC + "nm", t / "door.elf"], capture_output=True, text=True, check=True).stdout.splitlines():
        a, _, n = ln.split()
        names[n] = int(a, 16)
    return (t / "net.bin").read_bytes(), (t / "door.bin").read_bytes(), names


class Machine:
    def __init__(self, door, names, file):
        self.names, self.why = names, ""
        uc = self.uc = Uc(UC_ARCH_ARM, UC_MODE_THUMB | UC_MODE_MCLASS)
        uc.mem_map(CODE, 0x10000, UC_PROT_READ | UC_PROT_EXEC)
        uc.mem_map(FILE, 0x10000, UC_PROT_READ | UC_PROT_EXEC)          # (the Archive: nobody writes there)
        uc.mem_map(RAM, 0x20000, UC_PROT_READ | UC_PROT_WRITE)          # (and nothing runs from here)
        uc.mem_map(STACK, 0x4000, UC_PROT_READ | UC_PROT_WRITE)
        uc.mem_map(RET, 0x1000)
        uc.mem_write(CODE, door)
        uc.mem_write(FILE, file)
        uc.mem_write(RAM, b"\xaa" * 0x20000)
        self.ms, self.rnd = 1234, random.Random(7)
        self.pairs, self.asked, self.yes = {}, [], 1
        for n, f in ("arch84_sha", self.sha), ("clock_ms", lambda uc, *_: uc.reg_write(R[0], self.ms)), ("random_", self.random), ("sha_", self.sha2), ("keys_", self.keys), ("ask_", self.ask):
            uc.hook_add(UC_HOOK_CODE, f, begin=names[n] & ~1, end=names[n] & ~1)

    def random(self, uc, *_):
        uc.mem_write(uc.reg_read(R[1]), self.rnd.randbytes(uc.reg_read(R[2])))
        uc.reg_write(R[0], 1)

    def sha2(self, uc, *_):
        p, n, to = (uc.reg_read(r) for r in R[1:4])
        uc.reg_write(R[0], int(n <= 544))
        if n <= 544: uc.mem_write(to, hashlib.sha256(bytes(uc.mem_read(p, n))).digest())

    def keys(self, uc, *_):
        what, p = uc.reg_read(R[1]), uc.reg_read(R[2])
        b, r = bytes(uc.mem_read(p, 64)), 0
        if what < 2:
            r = what or bool(self.pairs)
            uc.mem_write(p + 56, b"calcname")
        elif what == 2 and b[:8] in self.pairs: uc.mem_write(p, self.pairs[b[:8]]); r = 1
        elif what == 3: self.pairs[b[:8]] = b[:56]; r = 1
        elif what == 4: r = self.pairs.pop(b[:8], None) is not None
        elif what - 5 < len(self.pairs): uc.mem_write(p, list(self.pairs.values())[what - 5]); r = 1
        uc.reg_write(R[0], int(r))

    def ask(self, uc, *_):
        self.asked.append((bytes(uc.mem_read(uc.reg_read(R[1]), 6)).decode(), bytes(uc.mem_read(uc.reg_read(R[2]), 16)).rstrip(b"\0").decode()))
        uc.reg_write(R[0], self.yes)

    def sha(self, uc, *_):
        p, n, to = (uc.reg_read(r) for r in R[:3])
        if n > 544 or p < 0x20000000: return uc.reg_write(R[0], 0)      # (as the chip: not so much at once)
        uc.mem_write(to, hashlib.sha256(bytes(uc.mem_read(p, n))).digest())
        uc.reg_write(R[0], 1)

    def call(self, name, *args):
        uc, sp = self.uc, STACK + 0x3F00
        for i, r in enumerate(R[4:]): uc.reg_write(r, 0x11111111 * (i + 1))
        for i, a in enumerate(args[:4]): uc.reg_write(R[i], a)
        for i, a in enumerate(args[4:]): uc.mem_write(sp + 4 * i, struct.pack("<I", a))
        uc.reg_write(UC_ARM_REG_SP, sp); uc.reg_write(UC_ARM_REG_LR, RET | 1)
        uc.emu_start(self.names[name] | 1, RET, timeout=20_000_000)
        assert uc.reg_read(UC_ARM_REG_PC) == RET, "it did not come back"
        assert uc.reg_read(UC_ARM_REG_SP) == sp, "the stack is not as it was"
        assert [uc.reg_read(r) for r in R[4:]] == [0x11111111 * (i + 1) for i in range(8)], "r4 to r11 (r9!) are not as they were"
        return uc.reg_read(R[0])


def check(what, ok):
    print("%-60s %s" % (what, "ok" if ok else "FAILED"))
    if not ok: sys.exit(1)


def main():
    with tempfile.TemporaryDirectory() as t:
        mod, door, names = build(Path(t))
    n = len(mod)
    head = struct.unpack_from("<8I", mod)
    size = head[3] + head[4]
    m = Machine(door, names, mod)
    check("it knows its own module, and how much memory it wants", m.call("arch84_mod_size", FILE, n) == size)
    ram, arg, api = RAM + 0x1000, RAM + 0x8000, RAM + 0x9000
    check("loads", m.call("arch84_mod_load", FILE, n, ram) == 1)
    around = bytes(m.uc.mem_read(ram - 64, 64)) + bytes(m.uc.mem_read(ram + size, 64))
    check("writes nothing beside its memory", around == b"\xaa" * 128)
    m.uc.mem_write(api, struct.pack("<6I", 0, names["clock_ms"] | 1, names["random_"] | 1, names["sha_"] | 1, names["keys_"] | 1, names["ask_"] | 1))
    m.uc.mem_write(arg, struct.pack("<5I", 20, 3, 0, 0, 0))
    got = [m.call("arch84_mod_call", FILE, ram, api, 0, arg, 20)] + list(struct.unpack("<5I", m.uc.mem_read(arg, 20)))
    check("runs: data, zeros, both kinds of pointers, a call back", got == [41, 20, 3, 23, ord("8") << 8 | ord("4"), 1234])
    got = [m.call("arch84_mod_call", FILE, ram, api, 0, arg, 20)] + list(struct.unpack("<5I", m.uc.mem_read(arg, 20)))
    check("keeps its data until the next call", got[:4] == [42, 20, 3, 46])
    check("an unknown number is refused", m.call("arch84_mod_call", FILE, ram, api, 77, arg, 20) == 0xFFFFFFFD)       # (NET_DOWN)
    m.call("arch84_mod_load", FILE, n, ram + 0x2000)
    check("loaded a second time: from the beginning, elsewhere", m.call("arch84_mod_call", FILE, ram + 0x2000, api, 0, arg, 20) == 41)

    def refused(bad, length):
        x = Machine(door, names, bad)
        return x.call("arch84_mod_size", FILE, length) == 0 and x.call("arch84_mod_load", FILE, length, ram) == 0 and bytes(x.uc.mem_read(ram, size)) == b"\xaa" * size
    rnd = random.Random(1)
    check("a changed byte is refused, wherever, and nothing is written", all(refused(mod[:i] + bytes([mod[i] ^ 1 << rnd.randrange(8)]) + mod[i + 1:], n) for i in list(range(400)) + rnd.sample(range(n), 200) + [n - 1]))
    check("so is a shorter or a longer one", refused(mod, n - 4) and refused(mod + bytes(4), n + 4) and refused(mod, 0))
    m.uc.mem_write(FILE + 0x1002, mod)
    check("and one at an odd place", m.call("arch84_mod_size", FILE + 0x1002, n) == 0)
    network(Machine(door, names, mod), names, n)


def summed(b):
    """the checksum of the internet"""
    b += bytes(len(b) & 1)
    x = sum(struct.unpack(">%dH" % (len(b) // 2), b))
    while x >> 16: x = (x & 0xFFFF) + (x >> 16)
    return x ^ 0xFFFF


def ip(src, dst, proto, body, ttl=64):
    h = struct.pack(">BBHHHBBH4s4s", 0x45, 0, 20 + len(body), 1, 0, ttl, proto, 0, bytes(src), bytes(dst))
    return h[:10] + struct.pack(">H", summed(h)) + h[12:] + body


def icmp(kind, ident, seq, data):
    h = struct.pack(">BBHHH", kind, 0, 0, ident, seq) + data
    return h[:2] + struct.pack(">H", summed(h)) + h[4:]


def network(m, names, n):
    UP, IN, OUT, STATE, PING, PONG, PAIR, WHO, FORGET = range(1, 10)
    ME, GW, FAR = (10, 84, 0, 2), (10, 84, 0, 1), (93, 184, 215, 14)
    ram, arg, api = RAM + 0x1000, RAM + 0x10000, RAM + 0x11000
    m.uc.mem_write(api, struct.pack("<6I", 0, names["clock_ms"] | 1, names["random_"] | 1, names["sha_"] | 1, names["keys_"] | 1, names["ask_"] | 1))
    assert m.call("arch84_mod_load", FILE, n, ram) == 1

    def net(what, data=b"", room=None):
        m.uc.mem_write(arg, data or b"\0")
        x = m.call("arch84_mod_call", FILE, ram, api, what, arg, len(data) if room is None else room)
        return x - (x >> 31 << 32)

    came = []                                   # its packets, one by one, as the bridge finds them in the frames
    pairs = a84pair.Pairs()
    link = a84link.Link(A84NS.build, came.append, pairs, m.rnd.randbytes)

    def draw():
        k = net(OUT, room=2880)
        f = A84NS.parse(bytes(m.uc.mem_read(arg, k))) if k > 0 else None
        if f: link.frame(f[2])
        return f

    def send(p=None):
        if p: link.put(p)
        for f in link.frames(m.ms / 1000): net(IN, f + bytes(-len(f) % 4))

    def out():
        while draw(): send()
        return came.pop(0) if came else None
    check("nothing works before the network is up", net(PING, bytes(ME)) == -3 and net(OUT, room=1500) == -3)
    check("not with another machine as the computer", net(UP, bytes(ME + (192, 168, 1, 1))) == -4)
    check("up; and not a second time", net(UP, bytes(ME + GW)) == 0 and net(UP, bytes(ME + GW)) == -4)
    check("not paired: nothing goes out", net(STATE) == 0 and net(PING, bytes(GW)) == 0 and draw() is None)
    link.pairing = lambda p=a84pair.Pairing(pairs, "pc"): p
    a = net(PAIR, b"\0")
    for _ in range(4): draw(); send(); m.ms += 1000
    b = net(PAIR, b"\1"), net(PAIR, b"\2")
    check("pairing: both have the same number", (a, b, m.asked) == (0, (3, 1), [(link.pairing().number, "pc")]))
    link.pairing().accept()
    check("and the same key", pairs[b"calcname"][1] == m.pairs[pairs.me][8:40])
    a = net(WHO, bytes(24)), bytes(m.uc.mem_read(arg, 24)), net(WHO, b"\1" + bytes(23))
    check("Python gets the names of the pairs", a == (0, pairs.me + b"pc".ljust(16, b"\0"), -4))
    link.packets.clear(); m.ms += 1000
    out(); out(); came.clear()
    check("it and the bridge get to know each other, then it is quiet", net(STATE) == 3 and not draw())
    check("ping to itself, and nothing goes out", net(PING, bytes(ME) + b"hello") == 0 and net(PONG) == 0 and out() is None)
    check("ping to the router: on its way, no answer yet", net(PING, bytes(GW) + b"hello") == 0 and net(PONG) == -2)
    p = out()
    ident, seq = struct.unpack_from(">HH", p, 24)
    check("the packet is right", summed(p[:20]) == 0 and summed(p[20:]) == 0 and p[12:20] == bytes(ME + GW) and p[9] == 1 and p[20] == 8 and p[28:] == b"hello" and out() is None)
    m.ms += 37
    send(ip(GW, ME, 1, icmp(0, ident, seq ^ 1, b"hello"))); a = net(PONG)
    send(ip(FAR, ME, 1, icmp(0, ident, seq, b"hello"))); b = net(PONG)
    send(ip(GW, ME, 1, icmp(0, ident, seq, b"hello")))
    check("only the right answer counts, with its time", (a, b, net(PONG)) == (-2, -2, 37))
    send(ip(GW, ME, 1, icmp(8, 99, 5, b"are you there")))
    p = out()
    check("it answers pings of the computer", p and p[12:20] == bytes(ME + GW) and summed(p[20:]) == 0 and p[20:] == icmp(0, 99, 5, b"are you there"))
    send(ip(GW, (10, 84, 0, 3), 1, icmp(8, 99, 5, b"x"))); a = out()
    bad = bytearray(ip(GW, ME, 1, icmp(8, 99, 5, b"x"))); bad[10] ^= 1
    send(bytes(bad))
    check("not what is for others, not what is damaged", a is None and out() is None)
    syn = struct.pack(">HHIIBBHHH", 4000, 80, 1000, 0, 0x50, 2, 1000, 0, 0)
    pseudo = bytes(FAR + ME) + struct.pack(">BBH", 0, 6, 20)
    syn = syn[:16] + struct.pack(">H", summed(pseudo + syn)) + syn[18:]
    send(ip(FAR, ME, 6, syn)); a = out()
    send(ip(FAR, ME, 1, icmp(8, 99, 5, b"x")))
    check("firewall: not a word to a ping or a connection from outside", a is None and out() is None)
    check("firewall: nothing to addresses that are not public", all(net(PING, bytes(x) + b"x") == -5 for x in ((192, 168, 1, 1), (10, 84, 0, 3), (100, 100, 1, 1), (255,) * 4)) and out() is None)
    net(PING, bytes(FAR) + b"hello"); p = out(); m.ms += 21
    ident, seq = struct.unpack_from(">HH", p, 24)
    send(ip(FAR, ME, 1, icmp(0, ident, seq, b"hello")))
    check("firewall: but a public one, and its answer", net(PONG) == 21)
    for k in range(300):
        send(ip(GW, ME, 1, icmp(8, 99, k, bytes(k * 3)))); p = out()
        if not p or len(p) != 28 + k * 3: break
    check("300 pings of all sizes: no memory gets lost", k == 299)
    for k in range(12): link.put(ip(GW, ME, 1, icmp(8, 99, k, b"x")))
    send()                                      # (12 packets in one frame, their answers in the next)
    got = 0
    while out(): got += 1
    check("too many at once: some are lost, and it goes on", 0 < got <= 8 and net(PING, bytes(ME)) == 0 and net(PONG) == 0)
    rnd = random.Random(3)
    for k in range(3000):
        q = bytearray(ip(GW if k & 1 else FAR, ME, rnd.choice((1, 6, 17, 2)), rnd.randbytes(rnd.randrange(0, 90)))) if k % 3 else bytearray(rnd.randbytes(rnd.randrange(1, 90)))
        if k % 3 == 2:
            for _ in range(3): q[rnd.randrange(20)] = rnd.randrange(256)
            q[10:12] = b"\0\0"; q[10:12] = struct.pack(">H", summed(bytes(q[:20])))
        send(bytes(q))
        while out(): pass
        m.ms += 50
    m.ms += 5000; send(); out()
    send(ip(GW, ME, 1, icmp(8, 99, 5, b"still there?"))); p = out()
    check("3,000 packets of rubbish: still there", p and p[28:] == b"still there?")
    router = a84link.Router(link.put); link.got = router.packet
    a = net(PING, bytes(GW) + b"hello"); draw(); m.ms += 21; send(); b = net(PONG)
    check("the router of the bridge answers its ping", (a, b, router.answered) == (0, 21, 1))
    net(PING, bytes(FAR) + b"hello"); draw(); send()
    check("and nobody farther away does", net(PONG) == -2 and router.dropped == 1)
    size = m.call("arch84_mod_size", FILE, n)
    check("and nothing was written beside its memory", bytes(m.uc.mem_read(ram - 256, 256)) == b"\xaa" * 256 and bytes(m.uc.mem_read(ram + size, 256)) == b"\xaa" * 256)
    low = next(i for i in range(0x3F00) if m.uc.mem_read(STACK + i, 1) != b"\0")
    print("stack used: %d bytes" % (0x3F00 - low))


if __name__ == "__main__":
    main()
