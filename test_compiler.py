#!/usr/bin/env python3
"""The C compiler (package cc, repo/cc) and crun (repo/src/crun), as they are used at the prompt. That what they make is right: native/mpflash/tools/test_cc.py
compares it with gcc."""
import ctypes
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from test_arch84 import mk, run
sys.path[:0] = ["repo/cc", "native/mpflash/tools"]
import split
import test_cc as N

CRUN = Path("repo/src/crun/root/usr/bin/crun").read_text()
HELLO = '#include <stdio.h>\nint main(int argc, char **argv) {\n    for (int i = 0; i < argc; i++) printf("%s ", argv[i]);\n    puts("hello");\n    return argc;\n}\n'


def glue(lib):
    """what the end of arch84_cvm.c does"""
    def cvm(a, b, c, d):
        if isinstance(b, int):
            try:
                new = bytes.fromhex(c)
            except ValueError:
                return -1
            if b + len(new) > len(a):
                return -1
            a[b:b + len(new)] = new
            for x in new:
                d = (d * 33 + x) & 0xFFFFFFF
            return d
        view = [(ctypes.c_uint8 * len(x)).from_buffer(x) for x in (a, b, c)]
        return lib.arch84_cvm_run(view[0], view[1], view[2], len(c), d)
    return cvm


@unittest.skipUnless(shutil.which("cc"), "no C compiler")
class AtThePrompt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.lib = N.library(cls.dir.name)

    @classmethod
    def tearDownClass(cls):
        cls.dir.cleanup()

    def setUp(self):
        self.sh, self.t = mk()
        for n, s in list(split.files().items()) + [("usr/bin/crun", CRUN)]:
            p = "/" + n
            d = p[:p.rfind("/")]
            if not self.sh.vfs.isdir(d):
                run(self.sh, self.t, "sudo mkdir -p " + d + "; mkdir -p " + d)
            self.sh.vfs.write(p, s)
        g = types.ModuleType("ti_graphics")
        g.cvm = glue(self.lib)
        m = mock.patch.dict(sys.modules, ti_graphics=g)
        m.start()
        self.addCleanup(m.stop)

    def run_(self, line):
        return run(self.sh, self.t, line)

    def c(self, text, more=""):
        self.sh.vfs.write("/home/evo/t.c", text)
        return self.run_("cc t.c" + more)

    def test_compile_and_run(self):
        self.assertEqual(self.c(HELLO), "")
        self.assertEqual(self.run_("./a.out x 'y z'; echo $?"), "/home/evo/a.out x y z hello\n3\n")
        self.assertEqual(self.c(HELLO, " -O2 -o hi"), "")
        self.assertEqual(self.run_("crun hi; ls; file hi"), "hi hello\na.out\nhi\nt.c\nhi: C program for crun, executable\n".replace("a.out\nhi\nt.c", self.run_("ls").strip()))

    def test_input_and_pipes(self):
        self.c('int main() { int a, b; printf("sum? "); scanf("%d %d", &a, &b); printf("%d\\n", a + b); }')
        self.assertEqual(self.run_("echo 3 4 | ./a.out"), "sum? 7\n")
        self.assertEqual(self.run_("echo 3 4 | ./a.out | tr 7 8 > f; cat f"), "sum? 8\n")

    def test_mistakes(self):
        self.assertEqual(self.c("int main() {\n    int x = 5\n    return x;\n}"), "t.c:3: error: expected ';' before 'return'\n")
        self.assertFalse(self.sh.vfs.isfile("/home/evo/a.out"))
        self.assertEqual(self.c("int main() { return " + "(" * 900 + "1" + ")" * 900 + "; }"), "t.c:1: error: nested too deeply\n")
        self.assertIn("usage: cc", self.run_("cc"))
        self.assertIn("must end in .c", self.run_("cc a.out"))
        self.assertIn("No such file", self.run_("cc none.c; echo $?"))
        self.assertTrue(self.run_("cc none.c; echo $?").endswith("1\n") or self.run_("cc none.c; echo $?").endswith("2\n"))

    def test_a_wrong_pointer(self):
        self.c('int main() { int *p = NULL; puts("before"); *p = 1; }')
        self.assertEqual(self.run_("./a.out; echo $?"), "before\nSegmentation fault\n139\n")
        self.c("int f(int n) { return f(n + 1) + 1; } int main() { return f(0); }")
        self.assertIn("Stack overflow", self.run_("./a.out"))

    def test_clear_stops_it(self):
        self.c("int main() { while (1); }")
        looks = []

        def poll(now=False):
            looks.append(now)
            if len(looks) > 5:
                raise KeyboardInterrupt()
        with mock.patch.object(self.sh, "poll", poll), self.assertRaises(KeyboardInterrupt):
            self.sh.find_command("python")(self.sh, ["/usr/bin/crun", "a.out"])

    def test_without_crun(self):
        self.c(HELLO)
        self.assertEqual(self.run_("sudo rm /usr/bin/crun; ./a.out; echo $?"), "ash: ./a.out: needs the package crun (pacman -S crun)\n126\n")

    def test_damaged_files(self):
        self.c(HELLO)
        s = self.sh.vfs.read("/home/evo/a.out")
        i = s.index("\n", 60) + 9
        for bad in (s[:i] + ("0" if s[i] != "0" else "1") + s[i + 1:], s[:-9], s[:200], "#!/usr/bin/crun\n", "hello\n", s.replace("cvm1 ", "cvm1 9"), s[:i] + "zz" + s[i + 2:]):
            self.sh.vfs.write("/home/evo/b", bad)
            self.assertRegex(self.run_("crun b; echo $?"), "not a program of cc, or damaged\n126\n")

    def test_drawing(self):
        did = []
        td = types.SimpleNamespace(**{n: (lambda *a, n=n: did.append((n,) + a)) for n in ("set_color", "fill_rect", "draw_line", "draw_text")})
        keys = [0, 26, 45]
        self.c('int main() { color(1, 2, 300); rect(3, 4, 5, 6); line(1, 1, -2, 9); text(10, 20, "hi"); pixel(7, 8); while (!key()); return 0; }')
        self.t.td, self.t.ti = td, types.SimpleNamespace(get_key=lambda w: keys.pop(0))
        self.t.reset = lambda: did.append("reset")
        self.run_("./a.out")
        self.assertEqual(did[:6], [("set_color", 1, 2, 44), ("fill_rect", 3, 4, 5, 6), ("draw_line", 1, 1, -2, 9), ("draw_text", 10, 37, "hi"), ("fill_rect", 7, 8, 1, 1), "reset"])
        self.assertEqual(keys, [])

    def test_little_memory(self):
        self.c("int big[4000]; int main() { big[3999] = 1; puts(\"ok\"); }")
        self.assertEqual(self.run_("crun -m 32 a.out"), "ok\n")
        self.assertIn("too little memory", self.run_("crun -m 16 a.out"))


@unittest.skipUnless(shutil.which("cc"), "no C compiler")
class AsGcc(unittest.TestCase):
    def test_some_programs(self):
        with tempfile.TemporaryDirectory() as d:
            lib = N.library(d)
            N.fixed(lib, d)
            for i in range(15):
                s = N.Dice(i).program()
                self.assertEqual(N.run(lib, N.make(s), most=50000000), N.gcc(s, d), "seed %d" % i)

    def test_micropython_makes_the_same(self):
        with tempfile.TemporaryDirectory() as d:
            N.same_in_micropython(d)


class Package(unittest.TestCase):
    def test_it_is_made_of_cc_py(self):
        for n, s in split.files().items():
            self.assertEqual((split.ROOT / n).read_text(), s, "run repo/cc/split.py and tools/mkrepo.py")
            self.assertLess(len(s), 20000)


if __name__ == "__main__":
    unittest.main()
