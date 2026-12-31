# The record with the keys of the network (native/mpflash/port/arch84_keys.c), compiled for the PC, over a pretend Archive that is as strict as the real one
import ctypes
import sys
import base64
import hashlib
import os
import random
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PORT, NET = os.path.join(HERE, "native", "mpflash", "port"), os.path.join(HERE, "native", "netmod")
CC = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
ID, NEW, GET, KEEP, DROP, NTH = range(6)
AR = r"""
#include <stdint.h>
uint32_t t_word(uint32_t), t_lookup(uint32_t, const void *, uint32_t), t_free(void);
void t_describe(uint32_t, uint32_t *);
int t_retire(uint32_t, const void *, uint32_t, int), t_create(uint32_t, const void *, uint32_t, uint32_t, uint32_t, int, void *), t_write(uint32_t, const void *, uint32_t, uint32_t, const void *, uint32_t);
#define U32(a) t_word(a)
#define ar_lookup t_lookup
#define ar_describe t_describe
#define ar_retire t_retire
#define ar_create t_create
#define ar_write t_write
#define ar_free t_free
#define ar_base 1
"""
STUB = r"""
#define _GNU_SOURCE
#include <sys/mman.h>
#include <string.h>
#include AR_TEST
typedef struct { uint8_t name[20]; uint32_t nlen, len, at; int live; } rec;
rec r[400]; int n, bad, cut = -1, hides; uint32_t top, room = 100000; static uint8_t *mem;
uint32_t t_word(uint32_t a) { return a == 0x380000 ? 0x96F3B83Du : a == 0x380014 ? 0x107 : a == 0x380018 ? 0x1145 : 0; }
uint32_t t_free(void) { return room; }
uint32_t t_lookup(uint32_t c, const void *nm, uint32_t l) { if (c != 0x11) bad = 1; for (int i = 0; i < n; i++) if (r[i].live && r[i].nlen == l && !memcmp(r[i].name, nm, l)) return i + 1; return 0; }
void t_describe(uint32_t h, uint32_t *info) { rec *x = &r[h - 1]; info[5] = x->len; info[7] = 8; info[9] = (uint32_t)(uintptr_t)mem + x->at; }
int t_retire(uint32_t c, const void *nm, uint32_t l, int col) { uint32_t h = t_lookup(c, nm, l); if (!h || col) bad = 2; else r[h - 1].live = 0; return 0; }
int t_create(uint32_t c, const void *nm, uint32_t l, uint32_t len, uint32_t in, int col, void *x) {
    if (t_lookup(c, nm, l) || col || in != 8 || x || n > 390) { bad = 3; return 0; }
    if (!mem) { mem = mmap(0, 1 << 20, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS | MAP_32BIT, -1, 0); memset(mem, 255, 1 << 20); }
    if (!cut) return 0;
    rec *q = &r[n++]; memcpy(q->name, nm, l); q->nlen = l; q->len = len + 8; q->at = top; q->live = 1; top += len + 8; return 0; }
int t_write(uint32_t c, const void *nm, uint32_t l, uint32_t off, const void *p, uint32_t k) {
    uint32_t h = t_lookup(c, nm, l); if (!h) { if (cut) bad = 4; return 0; }
    if (off + k > r[h - 1].len) bad = 5;
    for (uint32_t i = 0; i < k && (cut < 0 || i < (uint32_t)cut); i++) { uint8_t *b = mem + r[h - 1].at + off + i; if (*b != 255) bad = 6; *b = ((const uint8_t *)p)[i]; }
    return 0; }
int look(int i, uint8_t *to) { if (i >= n) return -1; memcpy(to, mem + r[i].at, r[i].len); return r[i].live ? (int)r[i].len : 0; }
void wipe_all(void) { n = bad = hides = 0; cut = -1; top = 0; room = 100000; if (mem) memset(mem, 255, 1 << 20); }
int arch84_hides(void) { return hides; }
int (*sha_)(const void *, uint32_t, void *), (*rnd_)(void *, uint32_t);
int arch84_sha(const void *p, uint32_t k, uint8_t *to) { return sha_(p, k, to); }
int arch84_random(void *to, uint32_t k) { return rnd_(to, k); }
char said[4000]; void arch84_say(const char *s, int x, int y, uint16_t c) { (void)x; (void)y; (void)c; if (strlen(said) < 3000) { strcat(said, s); strcat(said, "\n"); } }
void arch84_blank(int a, int b) { (void)a; (void)b; }
void arch84_asks(const char *s) { (void)s; }
static uint32_t now; static unsigned keys_[1024]; static int kn, ki; static unsigned key(void) { return ki < kn ? keys_[ki++] : 0; }
static void *api_[8]; void *arch84_api(void) { api_[7] = (void *)key; return api_; }
uint32_t arch84_ms(void) { return now += 5; }
void press(const unsigned *k, int c) { memcpy(keys_, k, c * sizeof *k); kn = c; ki = 0; }
"""


@unittest.skipUnless(CC and os.uname().sysname == "Linux" and os.uname().machine == "x86_64", "needs a C compiler, and addresses of 32 bits")
class KeyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        d = cls.dir.name
        for n, t in (("ar.h", AR), ("stub.c", STUB)):
            with open(os.path.join(d, n), "w") as f:
                f.write(t)
        subprocess.run([CC, "-shared", "-fPIC", "-O1", "-w", '-DAR_TEST="%s/ar.h"' % d, "-I", PORT, "-I", NET, "-o", d + "/keys.so", d + "/stub.c",
                        os.path.join(PORT, "arch84_keys.c"), os.path.join(PORT, "arch84_crypt.c")], check=True)
        cls.c = ctypes.CDLL(d + "/keys.so")
        rnd = random.Random(3)
        cls.keep = (ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p)(lambda p, n, to: bool(ctypes.memmove(to, hashlib.sha256(ctypes.string_at(p, n)).digest(), 32))),
                    ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32)(lambda to, n: bool(ctypes.memmove(to, rnd.randbytes(n), n))))
        for name, f in zip(("sha_", "rnd_"), cls.keep):
            ctypes.c_void_p.in_dll(cls.c, name).value = ctypes.cast(f, ctypes.c_void_p).value

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        self.c.wipe_all()
        self.c.arch84_key(None)

    def tearDown(self):
        self.assertEqual(self.word("bad"), 0, "the real Archive would have stopped the calculator")

    def word(self, name, v=None):
        w = ctypes.c_int.in_dll(self.c, name)
        if v is not None:
            w.value = v
        return w.value

    def do(self, what, who=bytes(8), key=bytes(32), name=b"", me=bytes(8)):
        b = ctypes.create_string_buffer(who + key + name.ljust(16, b"\0") + me, 64)
        r = self.c.arch84_keys(what, b)
        return r, b.raw[:8], b.raw[8:40], b.raw[40:56].rstrip(b"\0"), b.raw[56:]

    def add(self, i, me=b"calcname"):
        return self.do(KEEP, b"pc%06d" % i, bytes([i + 1]) * 32, b"name%d" % i, me)[0]

    def raw(self):
        b, out = ctypes.create_string_buffer(2000), []
        i = 0
        while (n := self.c.look(i, b)) >= 0:
            out.append(b.raw[:n])
            i += 1
        return out

    def test_keep_and_get(self):
        self.assertEqual((self.do(ID)[0], self.do(GET, b"pc000000")[0], self.do(NTH)[0]), (0, 0, 0))
        r, *_, me = self.do(NEW)
        self.assertEqual((r, self.do(ID)[0]), (1, 0))
        self.assertEqual(self.add(0, me), 1)
        self.assertEqual((self.do(ID)[::4], self.do(NEW)[::4]), ((1, me), (1, me)))
        self.add(1, me)
        self.assertEqual(self.do(GET, b"pc000001")[:4], (1, b"pc000001", b"\2" * 32, b"name1"))
        self.assertEqual(self.do(NTH)[:4], (1, b"pc000000", bytes(32), b"name0"))        # (a list for Python: without the keys)
        self.do(KEEP, b"pc000000", b"n" * 32, b"again", me)
        self.assertEqual((self.do(GET, b"pc000000")[2:4], self.do(NTH + 2)[0]), ((b"n" * 32, b"again"), 0))
        self.assertEqual((self.do(DROP, b"pc000000")[0], self.do(DROP, b"pc000000")[0], self.do(GET, b"pc000000")[0], self.do(GET, b"pc000001")[0]), (1, 0, 0, 1))
        self.assertEqual(len([r for r in self.raw() if r]), 1)          # one record at a time

    def test_the_ninth_replaces_the_oldest(self):
        for i in range(9):
            self.assertEqual(self.add(i), 1)
        self.assertEqual([self.do(GET, b"pc%06d" % i)[0] for i in range(9)], [0] + [1] * 8)

    def test_goes_along_with_the_encryption(self):
        self.add(0)
        self.assertIn(b"\1" * 32, self.raw()[-1])
        self.c.arch84_key(b"k" * 32)
        self.word("hides", 1)
        self.assertEqual(self.do(ID)[0], 1)                 # (the first use after `cryptsetup encrypt`)
        self.assertEqual([b"\1" * 32 in r for r in self.raw()][-1], False)
        self.assertEqual(self.do(GET, b"pc000000")[2], b"\1" * 32)
        n = len(self.raw())
        self.do(ID)
        self.assertEqual(len(self.raw()), n)                # nothing is written again
        self.c.arch84_key(None)
        self.assertEqual((self.do(ID)[0], self.do(GET, b"pc000000")[0]), (0, 0))         # locked
        self.c.arch84_key(b"k" * 32)
        self.assertEqual(self.do(GET, b"pc000000")[2], b"\1" * 32)
        self.word("hides", 0)
        self.do(ID)
        self.c.arch84_key(None)
        self.assertEqual(self.do(GET, b"pc000000")[2], b"\1" * 32)

    def test_changes_over_with_the_files(self):
        self.assertEqual(self.c.arch84_keys_same(), 1)      # nothing there
        self.add(0)
        self.c.arch84_key(b"k" * 32)
        self.word("hides", 1)
        self.assertEqual(self.c.arch84_keys_same(), 1)
        live = [r for r in self.raw() if r]
        self.assertEqual((len(live), b"\1" * 32 in live[0]), (1, False))        # before cryptsetup says Done, so before the restart cleans
        n = len(self.raw())
        self.assertEqual((self.c.arch84_keys_same(), len(self.raw())), (1, n))
        self.word("hides", 0)
        self.word("room", 100)
        self.assertEqual(self.c.arch84_keys_same(), 0)                          # not written: cryptsetup must hear of it
        self.assertEqual(self.do(GET, b"pc000000")[2], b"\1" * 32)

    def test_ten_tries(self):
        self.add(0)                                         # (a yes: counts from the beginning)
        self.assertEqual([self.do(NEW)[0] for i in range(12)], [1] * 10 + [0] * 2)
        self.add(1)
        self.assertEqual(self.do(NEW)[0], 1)

    def test_power_goes_while_it_writes(self):
        for cut in range(0, 100, 3):
            self.c.wipe_all()
            self.add(0)
            self.word("cut", cut)
            self.assertEqual(self.add(1), 0)
            self.word("cut", -1)
            self.assertEqual((self.do(GET, b"pc000000")[0], self.do(GET, b"pc000001")[0]), (1, 0), cut)
            self.assertEqual((self.add(1), self.do(GET, b"pc000000")[0], self.do(GET, b"pc000001")[0]), (1, 1, 1))

    def test_no_room(self):
        self.word("room", 4200)
        self.assertEqual((self.add(0), self.do(ID)[0], self.raw()), (0, 0, []))

    def test_out_of_the_reach_of_python(self):
        # arch84_store.c ends each name with A to D, part() takes MP??, lists() looks for A8 and A9
        self.add(0)
        rec = (ctypes.c_uint8 * 40).in_dll(self.c, "r")
        name = "".join(chr(int.from_bytes(bytes(rec[i:i + 2]), "little") - 0xE800 + 65) for i in range(0, 14, 2))
        self.assertEqual(name, "NETKEYE")
        self.assertNotIn(self.raw()[0][8:10], (b"A8", b"A9"))
        with open(os.path.join(PORT, "arch84_store.c")) as f:
            s = f.read()
        self.assertIn("for (int i = 0; i < 4; i++) drop(&n, i);", s)
        self.assertNotIn("find(&n, 4", s)

    def test_question(self):
        def ask(*k):
            self.c.press((ctypes.c_uint * len(k))(*k), len(k))
            return self.c.arch84_ask(0, b"123456", b"pc")
        quiet = [0] * 150
        self.assertEqual((ask(*quiet, 9), ask(*quiet, 15), ask(*quiet, 40, 3, 9)), (1, 0, 1))
        self.assertEqual(ask(9), 0)                 # typed before the question: does not count, and then nobody answers
        self.assertEqual(ask(*[15] * 1000), 0)      # 2nd + ON: every question for a key gets CLEAR

    def ask(self, kind, code, who, *k):
        self.c.press((ctypes.c_uint * 1024)(*[0] * 150 + list(k)), 150 + len(k))
        said = (ctypes.c_char * 4000).in_dll(self.c, "said")
        said.value = b""
        return self.c.arch84_ask(kind, code, who), said.value.decode()

    def test_a_password(self):
        # each letter as the shell has it on its keys: typekeys.py gets them from A84UI
        tool = os.path.join(HERE, "native", "mpflash", "tools", "typekeys.py")
        every = "".join(chr(c) for c in range(32, 127))
        b = ctypes.create_string_buffer(b"\xff" * 140, 140)
        for w in every[:48], every[48:], "Blue Sky 7!", "x" * 128:
            k = [int(x) for x in subprocess.run([sys.executable, tool, w], capture_output=True, text=True, check=True).stdout.split()]
            r, said = self.ask(2, b, b"eli@example.org", *k, 9)
            self.assertEqual((r, b.value.decode(), b.raw[129:]), (1, w, b"\xff" * 11))
            self.assertNotIn(w, said)
            self.assertIn("eli@example.org", said)
        r, said = self.ask(2, b, b"eli@example.org\nVerification code: ", 48, 47, 9)
        self.assertEqual((r, b.value, "This server asks you:\neli@example.org\n" in said, "\nVerification code: \n" in said), (1, b"a", True, True))
        self.assertEqual((self.ask(2, b, b"a@b", 48, 47, 48, 47, 56, 9)[0], b.value), (1, b"a"))         # DEL
        self.assertEqual((self.ask(2, b, b"a@b", 54, 48, 47, 47, 48, 34, 9)[0], b.value), (1, b"aa1"))   # 2nd, alpha: stays; alpha: off
        self.assertEqual((self.ask(2, b, b"a@b", 40, 48, 40, 47, 40, 48, 54, 40, 47, 9)[0], b.value), (1, b"aA"))      # the bridge's key: nobody pressed it
        self.c.press((ctypes.c_uint * 400)(*[0, 0, 0, 40] * 40, *[0] * 100, 48, 47, 9), 263)                           # nor does it make the start longer
        self.assertEqual((self.c.arch84_ask(2, b, b"a@b"), b.value), (1, b"a"))
        self.assertEqual((self.ask(2, b, b"a@b", *[48, 47] * 140, 9)[0], b.value), (1, b"a" * 128))
        self.assertEqual((self.ask(2, b, b"a@b", 48, 47, 15)[0], b.raw[:129]), (0, bytes(129)))
        self.assertEqual(self.ask(2, b, b"x" * 63, 48, 47, 9)[0], 0)        # a name that is not all on the screen

    def test_forget_a_server(self):
        r, said = self.ask(3, b"", b"git.example.org", 9)
        self.assertEqual((r, self.ask(3, b"", b"h", 15)[0], self.ask(3, b"", b"h" * 63, 9)[0]), (1, 0, 0))
        self.assertIn("\ngit.example.org\n", said)

    def test_the_own_key(self):
        r, said = self.ask(4, b"", b"eli@git.example.org", 9)
        self.assertEqual((r, self.ask(4, b"", b"h", 15)[0], self.ask(4, b"", b"h" * 63, 9)[0], self.ask(5, b"", b"", 9)[0], self.ask(5, b"", b"", 15)[0]), (1, 0, 0, 1, 0))
        self.assertIn("\neli@git.example.org\n", said)

    def test_an_unknown_server(self):
        code = bytes(range(200, 232))
        r, said = self.ask(1, code, b"git.example.org", 9)
        shown = base64.b64encode(code).decode().rstrip("=")
        self.assertEqual(r, 1)
        self.assertIn("\n" + shown[:22] + "\n" + shown[22:] + "\n", said)
        self.assertIn("\ngit.example.org\n", said)
        self.assertEqual((self.ask(1, code, b"h", 15)[0], self.ask(1, code, b"h", 40, 9)[0], self.ask(1, code, b"h" * 63, 9)[0]), (0, 1, 0))

    def test_servers_are_a_record_of_their_own(self):
        H = 256
        self.add(1)
        self.assertEqual(self.do(H + KEEP, b"server-1", b"\x11" * 32, b"example.org")[0], 1)
        self.assertEqual(self.do(H + GET, b"server-1")[2], b"\x11" * 32)
        self.assertEqual((self.do(H + GET, b"server-2")[0], self.do(GET, b"server-1")[0]), (0, 0))
        self.assertEqual((self.do(H + ID)[0], self.do(H + NEW)[0]), (0, 0))
        before = self.do(NTH)[1:4]
        self.assertEqual(self.do(H + DROP, b"server-1")[0], 1)
        self.assertEqual((self.do(H + GET, b"server-1")[0], self.do(NTH)[1:4]), (0, before))
        self.do(H + KEEP, b"server-1", b"\x11" * 32, b"example.org")
        self.word("hides", 1)                       # `cryptsetup encrypt`: both go along
        self.assertEqual(self.c.arch84_keys_same(), 1)
        self.assertEqual((self.do(H + GET, b"server-1")[2], self.do(NTH)[1:4]), (b"\x11" * 32, before))
        self.assertNotIn(b"\x11" * 32, b"".join(self.raw()))
        O = 512                                     # the user's own key: a third one, that no ninth server pushes out
        self.do(O + KEEP, b"ed25519\0", b"\x22" * 32)
        for i in range(9):
            self.do(H + KEEP, b"host-%03d" % i, b"\x33" * 32)
        self.assertEqual((self.do(O + GET, b"ed25519\0")[2], self.do(H + GET, b"ed25519\0")[0], self.do(O + 256 + GET, b"ed25519\0")[0]), (b"\x22" * 32, 0, 0))
        self.assertNotIn(b"\x22" * 32, b"".join(self.raw()))
        self.word("hides", 0)
        self.assertEqual((self.c.arch84_keys_same(), self.do(O + GET, b"ed25519\0")[2]), (1, b"\x22" * 32))


if __name__ == "__main__":
    unittest.main()
