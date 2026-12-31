#!/usr/bin/env python3
"""A release only if it proves itself: clean commit -> all PC tests -> build -> `testing` online -> on emulated calculators (tools/evoemu.sh)
a fresh install and an update from the last stable version, both with the whole self-test -> with --stable, the same build for everyone.

  python3 tools/release_check.py            up to testing (about 5 minutes)
  python3 tools/release_check.py --stable   and then stable

Needs ~/ti84evo-emu-src/stable: evoker.flash/.state (an empty calculator with EVOKER and the loader), new.flash/.state (the last stable
version at its prompt; --stable replaces them). How it reads the screen: Arch84 prints PASS or FAIL, and pixels are compared."""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE = os.path.expanduser("~/ti84evo-emu-src/stable")
INDEX = "https://doopydoop364.github.io/arch84/pkgs%s/index2"
ROW = (0, 31, 60, 48)           # where the first word of the first line is


def sh(*cmd, **kw):
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, **kw)
    if r.returncode:
        raise SystemExit("STOPPED: %s\n%s" % (" ".join(cmd)[:120], (r.stdout + r.stderr)[-1500:]))
    return r.stdout.strip()


class Calc:
    def __init__(self, name, start=True):
        self.dir = os.path.join(BASE, name)
        self.name = name
        shutil.rmtree(self.dir, ignore_errors=True)     # (only this program makes it)
        os.makedirs(self.dir)
        self.env = dict(os.environ, SHOTDIR=self.dir, SPEED="12", EVOKER_ONLY=BASE)
        self.bridge = None
        if start:
            self.tool("start", BASE + "/new.flash", BASE + "/new.state")
            time.sleep(1)

    def tool(self, *a):
        return sh(ROOT + "/tools/evoemu.sh", self.dir, *a, env=self.env, timeout=300)

    def type(self, line, secs=1):
        self.tool("run", "bash", "native/mpflash/tools/type.sh", "out", line + "\n", str(secs))

    def word(self):
        from PIL import Image
        for i in range(8):          # (the link is shared with the bridge, and a picture can fail; looking again changes nothing)
            try:
                self.tool("run", "tools/evo", "--screenshot", self.dir + "/out.png")
                return Image.open(self.dir + "/out.png").convert("RGB").crop(ROW).tobytes()
            except SystemExit:
                if i == 7:
                    raise
                time.sleep(2)

    def learn(self):
        self.type("clear; echo PASS", 2)
        self.good = self.word()
        self.type("clear; echo FAIL", 2)
        self.bad = self.word()
        self.type("clear; echo WAIT", 2)
        self.wait = self.word()
        if len({self.good, self.bad, self.wait}) != 3:
            raise SystemExit("STOPPED: %s: the screen does not show what is typed (%s/out.png)" % (self.name, self.dir))
        # does this program see a failure that comes late, after a PASS? (it once took the PASS before for the answer)
        if self.answer("true", 20) is not True or self.answer("sleep 5; false", 30) is not False:
            raise SystemExit("STOPPED: %s: this check cannot tell PASS from FAIL" % self.name)

    def ask(self, what, test, limit):
        got = self.answer(test, limit)
        print("  %-7s %-42s %s" % (self.name, what, {True: "ok", False: "FAILED", None: "NO ANSWER"}[got]), flush=True)
        if not got:
            raise SystemExit("STOPPED: %s: %s (%s/out.png)" % (self.name, what, self.dir))

    def answer(self, test, limit):
        # True, False, or None: no answer in time. About one key in 800 that comes over USB gets lost (ARCH84_DEVLOG.md), and then the line can
        # be nonsense: the prompt comes back with neither PASS nor FAIL. That line is typed once more, and it says so. A FAIL is never asked again
        got = self.once(test, limit)
        if got == "nonsense":
            shutil.copy(self.dir + "/out.png", self.dir + "/nonsense.png")
            print("  %-7s no PASS and no FAIL, typed once more (%s/nonsense.png): %s" % (self.name, self.dir, test), flush=True)
            self.tool("run", "tools/evo", "--key", "15")        # (CLEAR: a lost key can leave the shell waiting for the rest, at its prompt ">")
            got = self.once(test, limit)
        return got if got in (True, False) else None

    def once(self, test, limit):
        # WAIT must be on the screen first, or an older answer could be read
        for _ in range(5):
            self.type("clear; echo WAIT")
            if self.word() == self.wait:
                break
        else:
            return None
        self.type("clear; if %s; then clear; echo PASS; else clear; echo FAIL; fi" % test)
        end = time.time() + limit
        idle = 0
        while time.time() < end:
            w = self.word()
            if w in (self.good, self.bad):
                return w == self.good
            idle = idle + 1 if self.at_prompt() else 0
            if idle == 3:
                return "nonsense"
            time.sleep(2)
        return None

    def at_prompt(self):
        # is there a cursor in the last picture? None while a command runs
        return subprocess.run(["bash", "-c", '. native/mpflash/tools/device.sh; is out prompt'], cwd=ROOT, env=dict(self.env, SHOTDIR=self.dir),
                              capture_output=True).returncode == 0

    def asks_to_clean(self):
        # the loader's question (native/mploader/clean.h): a blue bar, a light page and red lines on it
        from PIL import Image
        i = Image.open(self.dir + "/out.png").convert("RGB")
        red = sum(1 for x in range(16, 200) for y in range(88, 130) if i.getpixel((x, y))[0] > 180 and i.getpixel((x, y))[1] < 60)
        bar = i.getpixel((300, 10))
        return bar[2] > 200 and bar[0] < 60 and min(i.getpixel((300, 200))) > 220 and red > 100

    def settle(self, limit):
        # until nothing on the screen has moved for 15 s (work that is under way turns a star)
        end = time.time() + limit
        last, since = None, time.time()
        while time.time() < end:
            self.word()
            with open(self.dir + "/out.png", "rb") as f:
                now = f.read()
            if now != last:
                last, since = now, time.time()
            elif time.time() - since > 15:
                return
            time.sleep(2)
        raise SystemExit("STOPPED: %s: still busy (%s/out.png)" % (self.name, self.dir))

    def close(self):
        if self.bridge:
            self.bridge.terminate()
        subprocess.run([ROOT + "/tools/evoemu.sh", self.dir, "ctl", "quit"], capture_output=True)


def tests():
    def one(f):
        r = subprocess.run([sys.executable, f], cwd=ROOT, capture_output=True, text=True, timeout=280)
        return f, r.returncode, r.stderr[-800:]
    names = [os.path.basename(p) for p in sorted(glob.glob(ROOT + "/test_*.py")) if "vm_pressure" not in p]
    with ThreadPoolExecutor(6) as p:
        bad = [(f, e) for f, code, e in p.map(one, names) if code]
    if bad:
        raise SystemExit("STOPPED: PC tests\n" + "\n".join(f + "\n" + e for f, e in bad))
    print("  PC      %d test files %32s" % (len(names), "ok"), flush=True)


def fresh(build):
    c = Calc("fresh", start=False)
    try:
        c.tool("install")
        c.learn()
        c.ask("fresh install runs " + build, '[ "$(uname -v)" = %s ]' % build, 20)
        c.ask("number formats of its Python", '[ "$(echo {08..10} {-01..1})" = "08 09 10 -01 000 001" ]', 20)
        c.ask("password hash by the chip", '[ "$(python -c "import time; print(\'%02x\' * 6 % tuple(time.kdf(b\'password\', b\'salt\', 1000)[:6]))")" = 632c2812e46d ]', 30)
        c.ask("random numbers from the chip", '[ "$(cat /dev/urandom | wc -m)" = 512 ] && [ "$(head -c 9 /dev/urandom)" != "$(head -c 9 /dev/urandom)" ]', 20)
        c.ask("jobs beside an endless program", 'python -c "while 1: pass" & (sleep 1; echo 7 > /tmp/j) & wait $! && kill %1 && wait && jobs > /dev/null && [ "$(cat /tmp/j)" = 7 ]', 40)
        c.ask("self-test", "selftest > /dev/null", 240)
    finally:
        c.close()


def update(build, keep):
    c = Calc("update")
    try:
        c.learn()
        c.bridge = subprocess.Popen([ROOT + "/tools/evoemu.sh", c.dir, "run", "python3", "tools/a84bridge.py"], cwd=ROOT, env=c.env,
                                    stdout=open(c.dir + "/bridge.log", "w"), stderr=subprocess.STDOUT)
        time.sleep(2)
        c.type("clear; echo before > kept; echo 'channel = testing' | sudo tee -a /etc/pacman.conf", 2)
        # (this one still runs the stable version, and those before 2026-12-29 look for testing in the folder of stable)
        c.type("clear; sudo mkdir -p /etc/pacman.d; echo %s | sudo tee /etc/pacman.d/mirror" % (INDEX % "-testing")[:-7], 2)
        c.type("clear; pacman -Syu --noconfirm", 5)
        c.settle(300)                   # (Arch84 itself comes after pacman has ended, so pacman's status says nothing about it)
        c.type("reboot", 10)
        c.settle(90)
        if c.asks_to_clean():           # (the Archive of this one fills up with every check, as a real one does)
            print("  %-7s the loader cleans the Archive" % c.name, flush=True)
            c.tool("run", "tools/evo", "--key", "9")
            c.settle(240)
        c.ask("the new version runs", '[ "$(uname -v)" = %s ]' % build, 40)
        c.ask("files are still there", '[ "$(cat kept)" = before ]', 20)
        c.type("clear; sudo pacman -Syu --noconfirm", 5)        # (the updater of an older version does not know the optional parts)
        c.settle(200)
        c.ask("optional parts", '[ "$(cas 2x+3x)" = "= 5x" ] && man ls > /dev/null && pacman -Q | grep -q "^selftest "', 30)
        c.ask("the network module", "net pairs > /dev/null && pacman -Q | grep -q '^network '", 60)
        c.ask("self-test", "selftest > /dev/null", 240)
        if keep:
            # the base of the next check: as it was, but updated
            c.type("sudo sed -i '/channel = testing/d' /etc/pacman.conf; sudo rm /etc/pacman.d/mirror; sudo rmdir /etc/pacman.d; rm kept; sync; clear", 5)
            c.tool("ctl", "save %s/next.flash %s/next.state" % (BASE, BASE))
    finally:
        c.close()


def online(build, channel):
    """waits until the web site offers BUILD in CHANNEL: a minute or so after a push, 10 at most (it lets others keep a copy that long).
    The address is the one the bridge asks for: with ?something at its end the answer can be newer than what calculators get"""
    for _ in range(130):
        try:
            with urllib.request.urlopen(INDEX % ("-testing" if channel.endswith("testing") else ""), timeout=20) as f:
                rows = [r.split("\t") for r in f.read().decode().split("\n")]
        except urllib.error.HTTPError as e:
            if e.code != 404:           # (a folder is not there before its first release)
                raise
            rows = []
        if any(build in r and channel in r for r in rows):
            return
        time.sleep(5)
    raise SystemExit("STOPPED: the web site does not show %s as %s" % (build, channel))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stable", action="store_true", help="for everyone, when all is well")
    a = ap.parse_args()
    if sh("git", "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("STOPPED: commit first")
    t = time.time()
    tests()
    sh("bash", "native/mpflash/tools/build_flash.sh", "--no-emu", env=dict(os.environ, KEY_INPUT="1"))
    build = open(os.path.expanduser("~/arch84-mpflash/image/build")).read().strip()
    sh(sys.executable, "tools/a84nrelease.py", "--publish", "--channel", "testing")
    online(build, "native-testing")
    print("  online  testing: " + build, flush=True)
    with ThreadPoolExecutor(2) as p:
        jobs = [p.submit(fresh, build), p.submit(update, build, a.stable)]
    for j in jobs:
        j.result()
    if a.stable:
        sh(sys.executable, "tools/a84nrelease.py", "--publish")
        online(build, "native")         # (an update some seconds earlier brought the version before: 2026-12-28)
        for x in ("flash", "state"):
            os.replace(BASE + "/next." + x, BASE + "/new." + x)
    print("ALL OK in %d s: %s is %s" % (time.time() - t, build, "stable" if a.stable else "in testing"))


if __name__ == "__main__":
    main()
