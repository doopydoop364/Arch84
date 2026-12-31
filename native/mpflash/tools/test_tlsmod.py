#!/usr/bin/env python3
"""The module for TLS (native/tlsmod), built for the calculator and run in an emulated processor: visits to a real server (openssl s_server) with authorities of our own. Says what it needs of the stack.

As test_mod.py:  ~/arch84-mpflash/.venv-emu/bin/python3 native/mpflash/tools/test_tlsmod.py"""
import os, re, socket, struct, subprocess, sys, tempfile, time
from pathlib import Path
from unicorn import *
from unicorn.arm_const import *

import test_mod as t
sys.path.insert(0, str(t.ROOT))
import test_cert

BEGIN, STATE, IN, OUT, READ, WRITE, CLOSE = range(7)
OPEN, DONE, OVER = 6, 7, 8
RAM, ARG, API = t.RAM + 0x1000, t.RAM + 0x18000, t.RAM + 0x1F000
C = test_cert.Certificates


class Module:
    def __init__(self, mod, door, names):
        m = self.m = t.Machine(door, names, mod)
        head = struct.unpack_from("<8I", mod)
        self.size, n = head[3] + head[4], len(mod)
        t.check("the loader knows it, and not as the other one", m.call("arch84_mod_size", t.FILE, n, 1) == self.size and m.call("arch84_mod_size", t.FILE, n, 0) == 0)
        t.check("loads (%d bytes in the Archive, %d of memory)" % (n, self.size), m.call("arch84_mod_load", t.FILE, n, RAM, 1) == 1)
        m.uc.mem_write(API, struct.pack("<6I", 0, names["clock_ms"] | 1, names["random_"] | 1, names["sha_"] | 1, names["keys_"] | 1, names["ask_"] | 1))
        m.uc.mem_write(t.STACK, b"\xcc" * 0x3F00)
        self.ticks = 0
        m.uc.hook_add(UC_HOOK_BLOCK, self.count)

    def count(self, uc, a, size, _):
        self.ticks += size / 2.8

    def do(self, what, data=b"", room=None):
        """-> (what it says, what is at arg)"""
        n = len(data) if room is None else room
        self.m.uc.mem_write(ARG, bytes(data))
        x = self.m.call("arch84_mod_call", t.FILE, RAM, API, what, ARG, n)
        x -= x >> 31 << 32
        return x, bytes(self.m.uc.mem_read(ARG, max(0, min(x, n))))

    def deep(self):
        b = bytes(self.m.uc.mem_read(t.STACK, 0x3F00))
        return len(b) - next(i for i, c in enumerate(b) if c != 0xCC)

    def state(self):
        x = self.do(STATE)[0]
        return x & 255, x >> 8 & 255


def visit(x, cert, mid, host=b"example.org", when=0, talk=b"hello server\n"):
    C.write("chain", C.text(mid + ".pem"))
    p = subprocess.Popen([test_cert.SSL, "s_server", "-accept", "127.0.0.1:0", "-naccept", "1", "-tls1_3", "-cert", cert + ".pem", "-key", cert + ".key", "-cert_chain", "chain", "-rev"],
                         cwd=C.dir, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        port = None
        while not port:
            ln = p.stdout.readline()
            assert ln
            port = re.match(rb"ACCEPT .*:(\d+)", ln)
        got, said = b"", False
        with socket.create_connection(("127.0.0.1", int(port[1])), 5) as s:
            now = int(time.time() + when * 86400) if when is not None else 0
            assert x.do(BEGIN, struct.pack("<I", now) + host + b"\0")[0] == 0
            before = x.ticks
            while True:
                n, b = x.do(OUT, room=1400)
                if n > 0: s.sendall(b); continue
                state = x.state()
                if state[0] >= DONE: return state, got, before
                if state[0] == OPEN:
                    if not said:
                        said = x.ticks - before
                        assert x.do(WRITE, talk)[0] == len(talk)
                        continue
                    if len(got) >= len(talk): return state, got, said
                b = s.recv(1100)
                assert b
                while b:
                    n = x.do(IN, b)[0]
                    b = b[n:]
                    while x.do(READ, room=1000)[0] > 0: got += x.m.uc.mem_read(ARG, 1000).split(b"\n")[0] + b"\n"
                    if x.state()[0] == OVER: break
    finally:
        p.kill(); p.wait(); p.stdout.close(); p.stdin.close()


def main():
    C.setUpClass()
    try:
        os.environ["TEST_ROOTS"] = C.at("test_roots.h")
        with tempfile.TemporaryDirectory() as d:
            _, door, names = t.build(Path(d))
            x = Module((Path(d) / "tls.bin").read_bytes(), door, names)
        for cert, mid in ("e256", "mide"), ("e384", "mide"), ("r2048", "midr"), ("r2049", "midr"):
            state, got, work = visit(x, cert, mid)
            t.check("a visit, %s: about %.0f million instructions" % (cert, work / 1e6), (state, got) == ((OPEN, 0), b"revres olleh\n"))
        t.check("another name is refused", visit(x, "e256", "mide", b"else.org")[0] == (OVER, 32 + test_cert.HOST))
        t.check("an unknown authority too", visit(x, "by_mido", "mido")[0] == (OVER, 32 + test_cert.UNKNOWN))
        t.check("and one that is too old", visit(x, "e256", "mide", when=20)[0] == (OVER, 32 + test_cert.EXPIRED))
        t.check("without a clock nobody is believed", visit(x, "e256", "mide", when=None)[0] == (OVER, 32 + test_cert.CLOCK))
        t.check("nonsense is refused", x.do(BEGIN, b"\1\2\3\4abc")[0] == -4 and x.do(BEGIN, b"\0\0\0\0")[0] == -4 and x.do(77)[0] == -4)
        around = bytes(x.m.uc.mem_read(RAM - 64, 64)) + bytes(x.m.uc.mem_read(RAM + x.size, 64))
        t.check("nothing was written beside its memory", around == b"\xaa" * 128)
        limit = 1024 * 5 + 512
        t.check("stack used: %d bytes, fewer than arch84_mod.c counts on" % x.deep(), x.deep() + 256 < limit and "5 * 1024 + 512" in (t.ROOT / "native/mpflash/port/arch84_mod.c").read_text())
    finally:
        C.doClassCleanups()


if __name__ == "__main__":
    main()
