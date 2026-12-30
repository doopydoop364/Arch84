#!/usr/bin/env python3
"""cc (repo/cc/cc.py) and its machine (port/arch84_cvm.c) on the PC: programs of tests/cc/*.c and random ones run in them and as gcc makes
them; what they print and their exit status must be equal. python3 test_cc.py [HOW MANY RANDOM ONES]"""
import ctypes
import os
import random
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CC = ROOT / "repo/cc/cc.py"
WHY = {16: "SEGV", 17: "DIV0", 18: "STACK", 19: "ILL", 20: "ABORT"}
FLAGS = ["-std=gnu11", "-w", "-O1", "-fwrapv", "-fsigned-char", "-fsingle-precision-constant", "-ffp-contract=off", "-fno-builtin"]


def library(d):
    so = Path(d) / "cvm.so"
    subprocess.run(["cc", "-O1", "-g", "-DHOST_BUILD", "-fsanitize=undefined", "-fno-sanitize=float-divide-by-zero,float-cast-overflow", "-fno-sanitize-recover", "-shared", "-fPIC",
                    "-Wall", "-Wextra", "-o", so, HERE.parent / "port/arch84_cvm.c", "-lm"], check=True)
    return ctypes.CDLL(str(so))


TEXT = compile(CC.read_text(), str(CC), "exec")


def make(source):
    """-> the lines of the file that cc writes"""
    ns = {"__name__": "cc"}
    exec(TEXT, ns)
    try:
        ns["compiled"](iter(source.split("\n")))
    except ns["CError"] as e:
        raise SyntaxError("%s%d: %s" % ("" if ns["infile"] else "LIB ", ns["lineno"], e)) from None
    return "".join(ns["pieces"]()).split("\n")


def load(lines, size):
    """the loader of crun, once more -> (code, memory)"""
    parts, at = {}, None
    for ln in lines[2:]:
        if ln[:1] == ">":
            at = int(ln[2:], 16)
        elif ln[:1] != "=" and ln:
            parts.setdefault(at, bytearray()).extend(bytes.fromhex(ln))
    code = bytes(parts.pop(None))
    mem = bytearray(size)
    for a, b in parts.items():
        mem[a:a + len(b)] = b
    return code, mem


def run(lib, lines, stdin=b"", args=("a.out",), size=65536, steps=1000, most=2000000):
    """-> (what it printed, exit status or the name of what went wrong)"""
    code, mem = load(lines, size)
    head = struct.unpack("<4I", code[:16])
    brk = head[1]
    sp = size - 16
    argv = []
    for a in args:
        b = a.encode() + b"\0"
        sp -= len(b)
        mem[sp:sp + len(b)] = b
        argv.append(sp)
    sp = (sp & -8) - 4 * len(argv) - 4 & -8
    mem[sp:sp + 4 * len(argv) + 4] = struct.pack("<%dI" % (len(argv) + 1), *argv, 0)
    v = sp
    sp -= 8
    mem[sp:sp + 8] = struct.pack("<2I", len(argv), v)
    frames = 500
    st = (ctypes.c_uint32 * (64 + 2 * frames))()
    st[0:12] = [4, sp, 0, 0, brk, head[3], 1, 0, frames, 0, 0, brk]
    m = (ctypes.c_uint8 * size).from_buffer(mem)
    c = (ctypes.c_uint32 * (len(code) // 4)).from_buffer_copy(code)
    out, pos = b"", 0
    for _ in range(most // steps):
        why = lib.arch84_cvm_run(st, c, m, size, steps)
        out += bytes(memoryview(st).cast("B")[52:52 + st[10]])
        st[10] = 0
        if why == 0:
            return out, st[3] & 255
        if why == 3:
            assert st[9] == 30, "host call %d" % st[9]
            st[3] = stdin[pos] if pos < len(stdin) else 0xFFFFFFFF
            pos += 1
        elif why > 3:
            return out, WHY[why]
    return out, "ENDLESS"


def gcc(source, d, stdin=b""):
    c, x = Path(d) / "t.c", Path(d) / "t"
    c.write_text("#include <stdio.h>\n#include <stdlib.h>\n#include <string.h>\n#include <math.h>\n#include <ctype.h>\n#include <stdarg.h>\n#include <stdbool.h>\n#include <stdint.h>\n#include <limits.h>\n#line 1\n" + source)
    r = subprocess.run(["cc", *FLAGS, "-o", x, c, "-lm"], stderr=subprocess.PIPE, universal_newlines=True)
    if r.returncode:
        raise SyntaxError("gcc: " + r.stderr)
    r = subprocess.run([x], input=stdin, stdout=subprocess.PIPE, timeout=10)
    return r.stdout, r.returncode


MICROPYTHON = Path(os.environ.get("A84_MICROPYTHON") or Path.home() / ".local/share/arch84/micropython-1.13")
ONCE = """import sys, gc
ns = {"__name__": "x"}
for i in sys.argv[2:]:
    exec(open(i).read(), ns)
    gc.collect()
try:
    ns["compiled"](iter(open(sys.argv[1]).read().split("\\n")))
    gc.collect()
    ns["funcs"].clear()
    ns["scopes"][:] = [{}]
    for p in ns["pieces"]():
        print(p, end="")
except ns["CError"] as e:
    print("%s%d: %s" % ("" if ns["infile"] else "LIB ", ns["lineno"], e))
"""


def in_micropython(d, source, heap="300k"):
    """what the parts of the package make of it in MicroPython 1.13, as on the calculator"""
    parts = sorted((ROOT / "repo/src/cc/root/usr/lib/cc").iterdir())
    (Path(d) / "once.py").write_text(ONCE)
    (Path(d) / "m.c").write_text(source)
    r = subprocess.run([MICROPYTHON, "-X", "heapsize=" + heap, Path(d) / "once.py", Path(d) / "m.c", *parts], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    return r.stdout


def same_in_micropython(d):
    if not MICROPYTHON.exists():
        print("no MicroPython (A84_MICROPYTHON): not compared")
        return
    bad = ["int main() { return 1 }", "int main() { foo(); }", "#if 1\nint x;", "int main() { return 08; }", "int a[2] = {1, 2, 3}; int main() {}", "int main() { char *s = \"a; }"]
    s = [f.read_text() for f in sorted((HERE / "cc").glob("*.c"))] + bad
    must = len(s)
    s += [Dice(i).program() for i in range(40)]
    deep = 0
    for i, x in enumerate(s):
        try:
            a = "\n".join(make(x))
        except SyntaxError as e:
            a = str(e) + "\n"
        b = in_micropython(d, x)
        if a != b and "recursion" in b and i >= must:         # (random ones may be nested more than anybody writes)
            deep += 1
        elif a != b:
            sys.exit("MicroPython makes something else of:\n%s\n%s\n%s" % (x[:300], a[:300], b[-600:]))
    for f in (lambda n: "(" * n + "1" + ")" * n, lambda n: "abs(" * n + "1" + ")" * n):
        assert in_micropython(d, "int main() { return " + f(8) + "; }").rstrip().split("\n")[-1][:2] == "= ", "8 brackets inside each other are too many"
    assert len(s) - deep > must + 5, "%d are nested too deeply" % deep          # (a call takes twice the stack here that it takes on the calculator)
    print("%d programs: the same in MicroPython, %d nested too deeply" % (len(s) - deep, deep))


def fixed(lib, d):
    n = 0
    for f in sorted((HERE / "cc").glob("*.c")):
        s = f.read_text()
        i = f.with_suffix(".in")
        i = i.read_bytes() if i.exists() else b""
        a, b = run(lib, make(s), i), gcc(s, d, i)
        if a != b:
            for x, y in zip(a[0].split(b"\n"), b[0].split(b"\n")):
                if x != y:
                    print("ours", x, "\ngcc ", y)
            sys.exit("%s: different, status %s and %s, %d and %d bytes" % (f.name, a[1], b[1], len(a[0]), len(b[0])))
        n += 1
    print("%d programs: as gcc" % n)


class Dice:
    """a random program that C defines completely: no overflow of shifts, no division by zero, nothing changed twice in one expression"""
    INTS = ["int", "unsigned", "char", "unsigned char", "short", "unsigned short"]

    def __init__(self, seed):
        self.r = random.Random(seed)
        self.n = 0
        self.vars = []                                  # (name, type) that may be read
        self.fns = []

    def new(self, t, vs):
        self.n += 1
        vs.append(("v%d" % self.n, t))
        return "v%d" % self.n

    def const(self):
        r = self.r
        return r.choice([str(r.randrange(10)), str(r.randrange(-200, 70000)), "(-2147483647-1)", "0x%xu" % r.getrandbits(32), "'%c'" % r.choice("azAZ09"), str(r.randrange(1 << 23, 1 << 31))])

    def expr(self, d, vs):
        r = self.r
        if d <= 0 or r.random() < .15:
            k = r.random()
            if k < .3 or not vs:
                return self.const()
            n, t = r.choice(vs)
            return {"arr": n + "[%s & 7]" % self.expr(d - 2, vs) if t == "arr" else n, "st": n + r.choice([".a", ".b", ".c[1]"])}.get(t, n)
        e = lambda: self.expr(d - 1, vs)
        k = r.randrange(20)
        if k < 9:
            return "(%s %s %s)" % (e(), r.choice("+ - * & | ^ + - *".split()), e())
        if k < 11:
            return "(%s %s ((%s & 1023) + 1))" % (e(), r.choice("/%"), e())
        if k < 13:
            return "(%s %s (%s & 31))" % (e(), r.choice(["<<", ">>"]), e())
        if k < 15:
            return "(%s %s %s)" % (e(), r.choice("== != < > <= >= && ||".split()), e())
        if k == 15:
            return "(%s%s)" % (r.choice(["-", "~", "!", "+"]), e())
        if k == 16:
            return "(%s ? %s : %s)" % (e(), e(), e())
        if k == 17:
            return "(%s)%s" % (r.choice(self.INTS), e())
        if k == 18 and self.fns:
            f, n = r.choice(self.fns)
            return "%s(%s)" % (f, ", ".join(e() for _ in range(n)))
        return "(int)(((float)(%s & 4095) %s %d.%d) / 8)" % (e(), r.choice("+-*"), r.randrange(9), r.randrange(1000))

    def stmts(self, d, vs, ind):
        r, out = self.r, []
        for _ in range(r.randrange(1, 5)):
            k = r.randrange(12)
            free = [v for v in vs if v[0][0] != "i"]    # (i..: counts a loop)
            if k < 2 or not free:
                t = r.choice(self.INTS)
                x = self.expr(3, vs)
                out.append("%s %s = %s;" % (t, self.new(t, vs), x))
            elif k < 6:
                n, t = r.choice(free)
                if t == "arr":
                    n += "[%s & 7]" % self.expr(1, vs)
                elif t == "st":
                    n += r.choice([".a", ".b", ".c[2]"])
                op = r.choice(["=", "=", "+=", "-=", "*=", "^=", "|=", "&="])
                out.append("%s %s %s;" % (n, op, self.expr(4, vs)))
            elif k == 6:
                n, t = r.choice(free)
                n += {"arr": "[3]", "st": ".b"}.get(t, "")
                out.append(r.choice(["%s++;", "--%s;"] + ["g += %s++;", "g ^= --%s;", "g -= %s--;"] * (n != "g")) % n)
            elif k == 7 and d:
                out.append("if (%s) {" % self.expr(3, vs))
                out += self.stmts(d - 1, list(vs), ind)
                if r.random() < .5:
                    out.append("} else {")
                    out += self.stmts(d - 1, list(vs), ind)
                out.append("}")
            elif k == 8 and d:
                self.n += 1
                i = "i%d" % self.n
                out.append(r.choice(["for (int {0} = 0; {0} < {1}; {0}++) {{", "for (unsigned {0} = {1}; {0}; {0}--) {{"]).format(i, r.randrange(1, 6)))
                body = self.stmts(d - 1, vs + [(i, "int")], ind)
                if r.random() < .3:
                    body.append("if (%s) %s;" % (self.expr(2, vs), r.choice(["break", "continue"])))
                out += body + ["}"]
            elif k == 9 and d:
                out.append("switch (%s & 3) {" % self.expr(2, vs))
                for c in r.sample(["case 0:", "case 1:", "case 2:", "default:"], 3):
                    out.append(c + " {")
                    out += self.stmts(d - 1, list(vs), ind)
                    out.append("}" + r.choice([" break;", ""]))
                out.append("}")
            else:
                out.append('printf("%%d %%u %%x\\n", %s, %s, %s);' % (self.expr(3, vs), self.expr(2, vs), self.expr(2, vs)))
        return out

    def program(self):
        r = self.r
        out = ["struct st { char a; int b; short c[3]; } gs = { 1, -5, { 7, 8, 9 } };", "int g = 1;", "int ga[8] = { 1, 2, 3 };", "unsigned char gc = 200;"]
        glob = [("g", "int"), ("ga", "arr"), ("gs", "st"), ("gc", "unsigned char")]
        for f in range(r.randrange(3)):
            ps = []
            ts = [r.choice(self.INTS) for _ in range(r.randrange(1, 4))]
            head = ", ".join("%s %s" % (t, self.new(t, ps)) for t in ts)
            vs = [v for v in ps]
            # (C leaves open in which order the parts of an expression run: a function changes nothing outside and prints nothing)
            body = ["int g = 3;"] + [s for s in self.stmts(1, vs, 1) if not s.startswith("printf")]
            ret = self.expr(3, vs)
            out += ["%s f%d(%s) {" % (r.choice(self.INTS), f, head)] + body + ["return %s; }" % ret]
            self.fns.append(("f%d" % f, len(ts)))
        out.append("int main() {")
        vs = list(glob)
        out += ["short arr[8] = { %s };" % self.const().replace("(-2147483647-1)", "5").replace("u", ""), "struct st s = gs, *p = &s;"]
        vs += [("arr", "arr"), ("s", "st"), ("(*p)", "st")]
        for _ in range(3):
            out += self.stmts(3, vs, 1)
        out.append('for (int i = 0; i < 8; i++) printf("%d %d\\n", arr[i], ga[i]);')
        out.append('printf("%d %d %d %d %d %d\\n", s.a, s.b, s.c[0], s.c[1], s.c[2], g); return g; }')
        return "\n".join(out)


def rand(lib, d, count, first=0):
    done = 0
    for seed in range(first, first + count):
        s = Dice(seed).program()
        try:
            b = gcc(s, d)
        except subprocess.TimeoutExpired:
            continue
        a = run(lib, make(s), most=50000000, steps=random.Random(seed).choice([1, 7, 1000]) if len(b[0]) < 2000 else 1000)
        if a != b:
            Path("/tmp/cc-%d.c" % seed if len(sys.argv) > 2 else Path(d) / "bad.c").write_text(s)
            for x, y in zip(a[0].split(b"\n"), b[0].split(b"\n")):
                if x != y:
                    print("ours", x, "\ngcc ", y)
                    break
            sys.exit("seed %d: different, status %s and %s" % (seed, a[1], b[1]))
        done += 1
    print("%d random programs: as gcc" % done)


def floats(lib, d):
    """printf's numbers, of any size and in any form"""
    r = random.Random(7)
    out = ["union { unsigned u; float f; } b; int main() {"]
    for _ in range(1500):
        u = r.getrandbits(32) if r.random() < .5 else struct.unpack("<I", struct.pack("<f", round(r.uniform(-2000, 2000), r.randrange(6))))[0]
        if u & 0x7FFFFFFF > 0x7F800000:                 # (nan: its sign is not defined)
            continue
        form = "%" + r.choice(["", "", "-", "0", "+", " ", "#"]) + r.choice(["", str(r.randrange(20))]) + r.choice(["", ".0", ".1", ".2", ".%d" % r.randrange(12)]) + r.choice("feEgG")
        out.append('b.u = 0x%xu; printf("%s\\n", b.f);' % (u, form))
        if out[-1].count("printf") and len(out) % 40 == 0:
            out.append("}int x%d() {" % len(out))
    calls = [ln[5:-2] for ln in out if ln[:5] == "}int "]
    s = "\n".join(out + ["}"]).replace("int main()", "int x0()") + "\nint main() { x0(); " + " ".join(c + ";" for c in calls) + " return 0; }"
    a, b = run(lib, make(s), size=1 << 18), gcc(s, d)
    x, y = a[0].split(b"\n"), b[0].split(b"\n")
    bad = [(p, q) for p, q in zip(x, y) if p != q]
    assert a == b, (len(bad), bad[:5], a[1], b[1])
    print("%d floats in all forms: as gcc" % (len(y) - 1))


WRONG = [("int main() { int *p = 0; return *p; }", "SEGV"), ("int main() { int *p = 0; *p = 1; }", "SEGV"), ("int main() { char *p = (char *)99999999; *p = 1; }", "SEGV"),
         ("int main() { int a[3]; for (int i = 0; ; i++) a[i] = 7; }", "SEGV"), ("int main() { int a[3], *p = a; for (;;) *p-- = 7; }", "SEGV"),
         ("int f(int n) { return f(n + 1) + 1; } int main() { return f(0); }", "STACK"), ("int f(int n) { int a[900]; a[0] = n; return f(a[0] + 1) + 1; } int main() { return f(0); }", "STACK"),
         ("int main() { int z = 0; return 5 / z; }", "DIV0"), ("int main() { int z = 0; return 5 % z; }", "DIV0"), ("int main() { while (1); }", "ENDLESS"),
         ("int main() { for (;;) ; }", "ENDLESS"), ("int main() { printf(\"%s\", (char *)5); }", "SEGV"), ("int main() { char *p = malloc(8); free(p + 4); }", "ABORT"),
         ("int main() { char *p = malloc(8); free(p); free(p); }", "ABORT"), ("int main() { int (*f)(void) = (int (*)(void))1234; return f(); }", "SEGV"),
         ("int main() { int (*f)(void) = 0; return f(); }", "SEGV"), ("int main() { return malloc(100000000) == 0; }", 1), ("int main() { int n = 0; while (malloc(1000)) n++; return n > 50; }", 1),
         ("int main() { char a[4]; memset(a, 0, 1000000); }", "SEGV"), ("int main() { char *p = malloc(8); memset(p - 8, 255, 900); for (int i = 0; i < 9; i++) malloc(50); return 3; }", 3),
         ("int main() { abort(); }", "ABORT"), ("int main() { int m = -2147483647 - 1, k = -1; return m / k == m && m % k == 0; }", 1),
         ("struct s { int a[300]; }; int main() { struct s *p = 0, q; q = *p; }", "SEGV"), ("int main() { strcpy((char *)65530, \"a long text\"); }", "SEGV")]
ERRORS = [("int main() { return 1 }", "1: expected ';' before '}'"), ("int main() {\n  x = 1;\n}", "2: 'x' undeclared"), ("int main() {\n\n  foo(1);\n}", "3: 'foo' undeclared"),
          ("int f(int a) { return a; } int main() { f(); }", "1: too few arguments to function"), ("int main() { int a; a.x = 1; }", "1: request for member 'x' in something not a structure or union"),
          ("int main() { 5 = 1; }", "1: lvalue required"), ("int main() { int *p; p = 5; }", "1: a pointer and a number mixed without a cast"), ("int main() {", "1: expected '}' at end of file"),
          ("int main() { break; }", "1: break statement not within a loop"), ("int f(); int main() { f(); }", "1: undefined reference to 'f'"), ("int x;", "1: undefined reference to 'main'"),
          ("int main() { char *s = \"abc; }", "1: missing terminating \" character"), ("long long x;", "1: 'long long' does not work here: int has 32 bits"),
          ("#if 1\nint main() { }", "2: unterminated #if"), ("int main() { int a[]; }", "1: array size missing in 'a'"),
          ("struct s; int main() { struct s x; }", "1: struct s is not defined"), ("int main() { int @; }", "1: stray '@' in program"), ("int main() { const char *p = \"a\"; int *q = p; }", None)]


def wrong(lib):
    for s, want in WRONG:
        for steps in (1, 1000):
            got = run(lib, make(s), steps=steps)[1]
            assert got == want, (s, got, want)
    for s, want in ERRORS:
        try:
            make(s)
            got = "nothing"
        except SyntaxError as e:
            got = str(e)
        assert got == want or want is None and got != "nothing", (s, got, want)
    print("%d programs that go wrong, %d that are not C: ok" % (len(WRONG), len(ERRORS)))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        lib = library(d)
        fixed(lib, d)
        same_in_micropython(d)
        floats(lib, d)
        wrong(lib)
        rand(lib, d, int(sys.argv[1]) if len(sys.argv) > 1 else 200, int(sys.argv[2]) if len(sys.argv) > 2 else 0)
    print("PASS")
