"""The version for a browser (progress/demo, native/web): what is on the page fits what it was made from, and it runs (with Node)."""
import glob
import hashlib
import json
import os
import resource
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.abspath(__file__))
DEMO = os.path.join(ROOT, "progress", "demo")
WEB = os.path.join(ROOT, "native", "web")
sys.path[:0] = [WEB, os.path.join(ROOT, "tools")]
import A84UI
import mk_font
from csc import GK2CSC


def node():
    exe = shutil.which("node")
    if not exe:
        return None
    major = subprocess.run([exe, "--version"], capture_output=True, text=True).stdout.strip()[1:].split(".")[0]
    return exe if int(major) >= 18 else None


class Page(unittest.TestCase):
    def setUp(self):
        with open(os.path.join(DEMO, "info.json")) as f:
            self.info = json.load(f)

    def test_all_parts_are_there(self):
        packs = [f for f in os.listdir(DEMO) if f.startswith("pack")]
        self.assertEqual(len(packs), self.info["packs"])
        with open(os.path.join(DEMO, "arch84.wasm"), "rb") as f:
            self.assertEqual(f.read(4), b"\0asm")

    def test_keys_are_those_of_the_shell(self):
        for k, (code, plain, alpha, second) in self.info["pad"].items():
            k = int(k)
            self.assertEqual(code, GK2CSC[k])
            self.assertEqual([plain, alpha, second], [d.get(k) or "" for d in (A84UI.NORM, A84UI.ALPHA, A84UI.SEC)])
        self.assertEqual(sorted(self.info["keys"]), [chr(c) for c in range(32, 127)])

    def test_no_font_of_ti(self):
        with open(os.path.join(ROOT, "native", "mpflash", "port", "ti_font.h")) as f:
            ti = bytes(int(x) for x in f.read().split("{")[1].split("}")[0].split(","))
        with open(os.path.join(DEMO, "arch84.wasm"), "rb") as f:
            wasm = f.read()
        with open(os.path.join(WEB, "include", "font.h")) as f:
            ours = bytes(int(x) for x in f.read().split("{")[1].split("}")[0].split(","))
        self.assertIn(ours, wasm)
        self.assertEqual(sorted(mk_font.G), [chr(c) for c in range(33, 127)])
        for at in range(0, len(ti) - 150, 50):      # (8 characters in a row: one alone, as E or H, can be the same in any font of this size)
            self.assertNotIn(ti[at:at + 150], wasm)

    def test_no_old_copies(self):
        # an iPhone went on showing the old style.css after an update: the service worker has to ask each time
        with open(os.path.join(DEMO, "sw.js")) as f:
            self.assertIn('cache: "no-cache"', f.read())

    def test_small_frames(self):
        # each local of a function takes room on the browser's own stack, at every call. With 2119 in the loop that runs Python, iPhones stopped
        # with "Maximum call stack size exceeded" before the prompt
        with open(os.path.join(DEMO, "arch84.wasm"), "rb") as f:
            self.assertLess(max(locals_of(f.read())), 150)


def locals_of(b):
    """How many locals each function of a WebAssembly file has."""
    def number(at):
        n = shift = 0
        while True:
            n |= (b[at] & 127) << shift
            shift += 7
            at += 1
            if b[at - 1] < 128:
                return n, at
    at, found = 8, []
    while at < len(b):
        kind = b[at]
        size, at = number(at + 1)
        if kind == 10:                              # (the code)
            many, p = number(at)
            for _ in range(many):
                length, p = number(p)
                groups, q = number(p)
                total = 0
                for _ in range(groups):
                    n, q = number(q)
                    total += n
                    q += 1                          # (their type)
                found.append(total)
                p += length
        at += size
    return found


JSC = next(iter(glob.glob("/usr/lib/webkitgtk-6.0/jsc") + glob.glob("/usr/lib/*/webkitgtk-6.0/jsc")), None)


@unittest.skipUnless(JSC, "needs WebKitGTK 6")
class Safari(unittest.TestCase):
    """In the engine of Safari, with a stack as small as on an iPhone."""

    def run_it(self, *lines, kb=512):
        def small():
            resource.setrlimit(resource.RLIMIT_STACK, (kb * 1024, resource.getrlimit(resource.RLIMIT_STACK)[1]))
        r = subprocess.run([JSC, "-m", os.path.join(WEB, "test_jsc.mjs"), "--", DEMO] + list(lines), capture_output=True, text=True, timeout=120,
                           preexec_fn=small, env=dict(os.environ, JSC_maxPerThreadStackUsage=str(kb * 1024)))
        return r.stdout + r.stderr

    def test_starts(self):
        self.assertIn("status: waits for a key", self.run_it("ls", kb=300))

    def test_endless_recursion(self):
        # Python has to notice it first
        out = self.run_it("echo 'def f(n): return f(n+1)' > r.py; echo 'f(0)' >> r.py; clear; python r.py")
        self.assertIn("status: waits for a key", out)


@unittest.skipUnless(node(), "needs Node 18")
class Runs(unittest.TestCase):
    def run_it(self, *lines, **env):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(os.path.join(DEMO, "first.json"), os.path.join(d, "lists.json"))
            out = ""
            for again in lines:                     # (each is a new start, with the files of the one before)
                r = subprocess.run([node(), os.path.join(WEB, "test.mjs"), DEMO] + again, capture_output=True, text=True, timeout=300,
                                   env=dict(os.environ, TO=d, **env))
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                out = r.stdout
            files = {}
            for name in os.listdir(d):
                with open(os.path.join(d, name), "rb") as f:
                    files[name] = f.read()
            return out, files

    def test_sha(self):
        out, files = self.run_it(["true"], SHA="1")
        self.assertEqual(json.loads(files["sha.json"]), [hashlib.sha256(b"a" * i).hexdigest() for i in range(201)])

    def test_files_stay(self):
        out = self.run_it(["echo $((40+2)) > a; sync"], ["clear", "cat a"], TEXT="1")[0]
        self.assertIn("\n42\n", out)

    def test_selftest(self):
        # (it says 0 only when all passed; reboot is what can be seen from here)
        self.assertIn("status: 1 ", self.run_it(["selftest && reboot"], QUIET="120000")[0])

    def test_memory_is_collected(self):
        out = self.run_it(["clear", 'python -c "for i in range(300): x=bytearray(1000000)"', "python -c 'print(6*7)'"], TEXT="1")[0]
        self.assertIn("\n42\n", out)
        self.assertNotIn("memory", out)

    def test_packages(self):
        site = os.path.join(ROOT, "repo")           # (as online: pkgs/index2 and the files)
        out = self.run_it(["sudo pacman -Sy --noconfirm snake cc; sync"],
                          ["clear", "pacman -Q snake; echo 'int main(){puts(\"C-ok\");return 0;}' > a.c; cc a.c -o a && ./a"], TEXT="1", SITE=site, QUIET="8000")[0]
        self.assertIn("\nC-ok\n", out)
        self.assertIn("snake 1", out)

    def test_only_our_site(self):
        self.assertIn("denied", self.run_it(["clear", "curl https://example.com"], TEXT="1")[0])

    def test_reboot_and_exit(self):
        self.assertIn("status: 1 ", self.run_it(["reboot"])[0])
        self.assertIn("status: 0 ", self.run_it(["exit"])[0])


if __name__ == "__main__":
    unittest.main()
