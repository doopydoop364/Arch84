#!/usr/bin/env python3
"""Update Arch84 on the calculator from a signed release (docs/UPDATES.md).

`pacman -Syu` on the calculator asks the network bridge for this; by hand (calculator plugged in):
  python3 tools/a84update.py --status          what is installed and which releases are kept
  python3 tools/a84update.py --file FILE.zip   install a release (FILE.zip.sig beside it)
  python3 tools/a84update.py --finish          continue an update that was interrupted
  python3 tools/a84update.py --back            put the release before the installed one back

The order makes a pulled cable harmless: first the backup copies are brought to the version that works now, then
a small ARCH84 that starts those copies, then the programs that differ, the real launcher last."""
import argparse
import contextlib
import copy
import io
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

SYS_URL = "https://doopydoop364.github.io/arch84/sys/"
STORE = os.path.expanduser("~/.local/share/arch84/releases")
PUBKEY = os.path.join(os.path.dirname(HERE), "repo", "arch84.pub")
KEEP = 5
MAXZIP = 4000000
MAXPROG = 60000
BUSY_LIMIT = 1800       # seconds
NAMESPACE = "arch84"
TESTKEY = os.path.join(os.path.dirname(HERE), "repo", "arch84-testing.pub")       # GitHub signs with this one, and it is good for testing only
CHANNELS = ("testing", "stable")
LAUNCHER = "ARCH84"
BAK_LAUNCHER = "ARC84BAK"
# in the place of both launchers while programs are sent: old and new ones together must never start with somebody's files
STUB = """# Arch84
print("Update not finished.")
print("Plug in the PC and run there")
print("tools/a84update.py --finish")
"""
STUB_MARK = "Update not finished"
NOTHING_LEFT = '_LEFT = ""'
ISO = "archiso"         # in the place of a part's name: the starter
# ARCH84 as the Python app's list of programs draws it: 12 lines, each second dot, from (11, 34) in the first row
ROW = (0x1DE749C2, 0x3DEF4BC6, 0x25294A46, 0x25284A4E, 0x25284A4A, 0x25E879DA,
       0x3DE87BD2, 0x3DC84A5E, 0x25484A5E, 0x25694A42, 0x252F4BC2, 0x252749C2)
log = logging.getLogger("arch84-update")


class UpdateError(Exception):
    pass


# ---------------------------------------------------------------- releases
def ok_build(b):
    return re.match(r"^[0-9]{9,11}\.[0-9a-f]{7,12}$", b) is not None


def zip_name(build):
    return "arch84-" + build + ".zip"


def verify(data, sig, pubkey=PUBKEY, testing=False):
    """raises unless `sig` is the release key's signature of `data`; testing: or the one of the testing key, if there is one"""
    keys = []
    for p in (pubkey, TESTKEY) if testing else (pubkey,):
        try:
            with open(p) as f:
                keys.append(" ".join(f.read().split()[:2]))
        except OSError:
            if p == pubkey:
                raise UpdateError("no release key on the computer")
    with tempfile.TemporaryDirectory() as d:
        with open(d + "/signers", "w") as f:
            f.write("".join('arch84 namespaces="%s" %s\n' % (NAMESPACE, k) for k in keys if k))
        with open(d + "/sig", "wb") as f:
            f.write(sig)
        r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", d + "/signers", "-I", "arch84", "-n", NAMESPACE,
                            "-s", d + "/sig"], input=data, capture_output=True)
    if r.returncode != 0:
        raise UpdateError("the signature is wrong")


class Release:
    """a release zip: manifest.json and programs/NAME.py. (bak/ is for older updaters: releases before 2026-12-24 have a whole second
    system there, which is not sent any more)"""
    def __init__(self, data):
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
            m = json.loads(z.read("manifest.json"))
            self.version, self.build, self.channel = str(m["version"]), str(m["build"]), str(m["channel"])
            self.programs = [(n, self.text(z, "programs/", n)) for n in m["programs"]]
            self.parts = {str(p): {k: [str(x) for x in d[k]] for k in ("needs", "modules", "programs")}
                          for p, d in m.get("parts", {}).items()}
            st = m.get("starter")
            self.starter = {k: [str(x) for x in st[k]] for k in ("programs", "modules")} if st else None
            self.left = ()
        except (zipfile.BadZipFile, KeyError, ValueError, TypeError) as e:
            raise UpdateError("not a release: " + str(e)[:60])
        names = [n for n, t in self.programs]
        if not ok_build(self.build) or self.channel not in CHANNELS:
            raise UpdateError("not a release: bad manifest")
        if len(set(names)) != len(names) or names[-1:] != [LAUNCHER] or any(not re.match(r"^A84[A-Z0-9]{2}$", n) for n in names[:-1]):
            raise UpdateError("not a release: bad program names")
        if '_BUILD = "%s"' % self.build not in dict(self.programs)[LAUNCHER]:
            raise UpdateError("not a release: the launcher is another build")
        for p, d in self.parts.items():
            if not re.match(r"^[a-z][a-z0-9-]*$", p) or p == "arch84" or any(not re.match(r"^[A-Z][A-Z0-9]$", x) for x in d["modules"]) \
                    or not set(d["programs"]) <= set(names[:-1]) or not set(d["needs"]) <= set(self.parts):
                raise UpdateError("not a release: bad parts")
        if self.starter and (not set(self.starter["programs"]) <= set(names[:-1])
                             or any(not re.match(r"^[A-Z][A-Z0-9]$", x) for x in self.starter["modules"])):
            raise UpdateError("not a release: bad starter")

    def still(self, left):
        """`left`, chosen in another version, for this one: without parts that it does not have, or that something it keeps needs now"""
        left = {p for p in left if p in self.parts}
        more = True
        while more:
            more = {d for p, x in self.parts.items() if p not in left for d in x["needs"]} & left
            left -= more
        return sorted(left)

    def without(self, left):
        """this release, without the parts named: their programs are not sent, and the launcher says so"""
        left = sorted(set(left))
        if not left:
            return self
        if ISO in left:
            return self.small()
        for p in left:
            if p not in self.parts:
                raise UpdateError("no part " + p + " in this release")
        for p, d in self.parts.items():
            if p not in left and set(d["needs"]) & set(left):
                raise UpdateError(" ".join(sorted(set(d["needs"]) & set(left))) + " is required by " + p)
        line = " " + " ".join(p + " " + " ".join(self.parts[p]["modules"]) for p in left) + " "
        gone = {n for p in left for n in self.parts[p]["programs"]}
        out = copy.copy(self)
        out.left = left
        out.programs = [(n, t) for n, t in self.programs if n not in gone]
        name, text = out.programs[-1]
        if text.count(NOTHING_LEFT) != 1:
            raise UpdateError("this release has to be installed as a whole")
        out.programs[-1] = (name, text.replace(NOTHING_LEFT, '_LEFT = "%s"' % line))
        return out

    def small(self):
        """the starter: what `archinstall` needs, for a calculator without Arch84. It has no copy of the launcher: archinstall brings that too"""
        if not self.starter:
            raise UpdateError("this release has no starter")
        out = self.without(self.parts)
        text = out.programs[-1][1].replace('_LEFT = "', '_LEFT = " %s%s %s' % ("testing " if self.channel == "testing" else "", ISO,
                                                                                      " ".join(self.starter["modules"])), 1)
        out.left = [ISO] + out.left
        out.programs = [(n, t) for n, t in out.programs if n in self.starter["programs"]] + [(LAUNCHER, text)]
        return out

    @staticmethod
    def text(z, folder, name):
        info = z.getinfo(folder + str(name) + ".py")
        if info.file_size > MAXPROG:
            raise UpdateError("not a release: a program is too large")
        return z.read(info).decode("utf-8")


class Store:
    """the releases kept on this computer, and what is known about the calculator"""
    def __init__(self, path=STORE, pubkey=PUBKEY):
        self.path = path
        self.pubkey = pubkey
        os.makedirs(path, exist_ok=True)
        try:
            with open(path + "/state.json") as f:
                self.state = json.load(f)
        except (OSError, ValueError):
            self.state = {}

    def note(self, **kw):
        self.state.update(kw)
        with open(self.path + "/state.new", "w") as f:
            json.dump(self.state, f)
        os.replace(self.path + "/state.new", self.path + "/state.json")

    def builds(self):
        # oldest first
        out = [f[7:-4] for f in os.listdir(self.path) if f.startswith("arch84-") and f.endswith(".zip")]
        return sorted([b for b in out if ok_build(b)], key=lambda b: int(b.split(".")[0]))

    def add(self, data, sig):
        verify(data, sig, self.pubkey)
        r = Release(data)
        for name, part in ((zip_name(r.build) + ".sig", sig), (zip_name(r.build), data)):
            with open(os.path.join(self.path, name + ".new"), "wb") as f:
                f.write(part)
            os.replace(os.path.join(self.path, name + ".new"), os.path.join(self.path, name))
        return r

    def load(self, build):
        p = os.path.join(self.path, zip_name(build))
        with open(p, "rb") as f, open(p + ".sig", "rb") as g:
            data, sig = f.read(), g.read()
        verify(data, sig, self.pubkey)
        return Release(data)

    def tidy(self):
        keep = set(self.builds()[-KEEP:]) | {self.state.get(k) for k in ("booted", "pending", "backup")}
        for b in self.builds():
            if b not in keep:
                for ext in ("", ".sig"):
                    p = os.path.join(self.path, zip_name(b) + ext)
                    if os.path.isfile(p):
                        os.remove(p)


# ---------------------------------------------------------------- the calculator
class Calculator:
    """The real one, over USB. Every key is pressed only after the screen it belongs to was recognised."""
    def __init__(self):
        import evo_usb
        self.e = evo_usb

    def lock(self):
        # taken around the whole transfer (install()) as well: a screenshot by another program in between makes the
        # calculator answer "busy"
        from usblock import usb_lock
        return usb_lock(timeout=600)

    def save_files(self):
        # a RAM clear takes all files of Arch84 with it: a copy of them, now that it is closed anyway (8 s). The update
        # does not touch them, so it goes on without one
        try:
            import a84backup
            d = self.patient(a84backup.auto, self.e)
            log.info("files backed up: %s", d or "nothing saved yet")
        except (Exception, SystemExit) as e:
            log.warning("files NOT backed up: %r", e)
            return
        try:
            if d:
                self.rescue(d)
        except (Exception, SystemExit) as e:
            log.warning("no RESTOR84: %r", e)

    def rescue(self, d):
        # the same files as a program in the Archive (a84rescue): after a RAM clear without a computer
        import a84backup
        import a84rescue
        raw = a84backup.check(self.e, d)[0]
        if a84backup.sealed(raw):
            return              # (encrypted, thus in flash: a RAM clear does not touch it, and nothing readable may lie beside it)
        new = a84rescue.programs({n: a84backup.numbers(self.e, b) for n, b in raw.items()}, d.name.replace("auto-", ""))
        there = [self.read(n) for n, t in new]
        if any(b is not None and a84rescue.MARK.encode() not in b for b in there):
            raise UpdateError("another program has that name")
        for (n, t), b in zip(new, there):
            if t.encode() not in (b or b""):
                self.put(n, t)
                log.info("%s: %d bytes", n, len(t))

    @staticmethod
    def patient(f, *a, **kw):
        # It is busy for a moment after a key press or a large program, and for about ten minutes when it
        # defragments its Archive after much writing ("Please wait for this process to complete")
        t0 = time.time()
        told = tidying = False
        while True:
            try:
                return f(*a, **kw)
            except (RuntimeError, TimeoutError) as e:
                # it says DEFRAG_INITIATED in place of taking a program, then does not answer for a minute
                tidying = tidying or "DEFRAG" in str(e)
                if not (tidying or "BUSY" in str(e)) or time.time() - t0 > BUSY_LIMIT:
                    raise
            if not told and time.time() - t0 > 15:
                told = True
                log.info("the calculator is busy (defragmenting its Archive?): waiting, leave the cable in")
            time.sleep(1.5 if not told else 10)

    def read(self, name):
        import deploy
        with self.lock():
            data = self.patient(deploy.read_program, self.e, name)
        return data

    def put(self, name, text, archive=True):
        import deploy
        e = self.e
        with self.lock():
            if archive:
                self.patient(deploy.put_archived, e, name, text)
            else:
                p = e.build_payload(name, text)
                self.patient(e._put_var_file_to_target, name, p + e.evo_checksum(p).to_bytes(2, "big"), archive=False)
                if text.encode() not in (self.read(name) or b""):
                    raise UpdateError(name + " did not read back correctly")

    def image(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as d, self.lock(), contextlib.redirect_stdout(io.StringIO()):
            self.e.take_screenshot(d + "/s.png")
            return Image.open(d + "/s.png").convert("RGB")

    def state(self):
        """home / menu / quit? / pyshell / arch / unknown"""
        near = lambda p, q, t: all(abs(a - b) <= t for a, b in zip(p, q))
        try:
            g = self.image().getpixel
        except Exception as e:
            log.debug("no screenshot: %s", e)
            return "none"
        # white paper with some letters on it: most of these points, not one (a letter can sit on any)
        paper = sum(near(g((x, y)), (248, 252, 248), 20) for x in range(5, 320, 21) for y in range(48, 220, 17)) > 100
        if near(g((40, 36)), (0, 100, 240), 60) and near(g((160, 4)), (230, 230, 230), 40):
            return "menu"
        if near(g((214, 130)), (0, 100, 240), 60) and near(g((160, 85)), (250, 250, 250), 25):
            return "quit?"
        if near(g((8, 232)), (200, 230, 250), 40) and paper:
            return "pyshell"
        # black below the title bar of the Python app; one of the points can be in a letter or the colours of neofetch
        if near(g((160, 4)), (75, 80, 75), 40) and near(g((300, 200)), (0, 0, 0), 20) \
                and sum(near(g(p), (0, 0, 0), 60) for p in ((160, 120), (317, 120), (317, 160), (317, 220))) > 2:
            return "arch"
        if paper and near(g((8, 232)), (248, 252, 248), 20) \
                and near(g((160, 20)), (75, 80, 75), 40):
            return "home"
        return "unknown"

    def wait(self, want, limit):
        t0 = time.time()
        s = None
        while time.time() - t0 < limit:
            s = self.state()
            if s in want:
                return s
            time.sleep(1)
        raise UpdateError("the calculator shows something unexpected (%s, wanted %s)" % (s, " or ".join(want)))

    def keys(self, *codes):
        with self.lock():
            for c in codes:             # one at a time: a busy calculator has refused that key, not half of them
                self.patient(self.e.send_scancodes, [c], delay=0.12)

    def leave(self, limit=90):
        """from the Python shell Arch84 just closed into, to the home screen"""
        s = self.wait(("pyshell", "quit?", "menu", "home"), limit)
        if s == "pyshell":
            time.sleep(1.5)
            self.keys(0x36, 0x37)           # 2nd, quit
            s = self.wait(("quit?",), 10)
        if s == "quit?":
            self.keys(0x09)
            self.wait(("menu", "home"), 15)
            time.sleep(1)
            s = self.state()
        if s == "menu":
            self.keys(0x09)
            self.wait(("home",), 10)
        time.sleep(1)
        self.wait(("home",), 5)

    def picked(self):
        """in the list of programs of the Python app: is ARCH84 the chosen one? None on another screen"""
        near = lambda p, q, t: all(abs(a - b) <= t for a, b in zip(p, q))
        g = self.image().getpixel
        if not near(g((8, 232)), (200, 230, 250), 40):
            return None
        for top in range(30, 200, 21):
            back = g((3, top + 3))
            if near(back, (0, 100, 240), 60):
                ink = lambda x, y: not near(g((x, y)), back, 60)
                return all(sum(ink(11 + 2 * i, top + 4 + n) << (29 - i) for i in range(30)) == v for n, v in enumerate(ROW)) \
                    and not any(ink(x, top + 4 + n) for x in range(72, 100) for n in range(12))     # (no longer name)
        return None

    def pick(self):
        # the list opens at the program that ran last, not at ARCH84 (2026-12-24: CAS84 was started instead)
        t0 = time.time()
        while True:
            p = self.picked()
            if p:
                return
            if time.time() - t0 > 60:
                raise UpdateError("ARCH84 not found in the list of the Python app")
            if p is None:
                time.sleep(0.5)             # (still opening)
            else:
                self.keys(0x04)             # up
                time.sleep(0.3)

    def start(self, limit=300):
        """from the home screen into Arch84; True when its greeting is there"""
        self.wait(("home",), 10)
        self.keys(0x1F, 0x01, 0x09)
        self.pick()
        self.keys(0x09)
        seen = False
        gone = 0
        t0 = time.time()
        while time.time() - t0 < limit:
            time.sleep(1.5)
            try:
                g = self.image().getpixel
            except Exception:
                continue
            pal = [g((160 + 20 * i, y)) for y in range(100, 200, 6) for i in range(7)]        # (the starter: 124)
            if any(p[0] > 210 and p[1] < 80 and p[2] < 90 for p in pal) \
                    and any(p[0] > 210 and 150 < p[1] < 210 and p[2] < 60 for p in pal):
                return True
            # the Python app shows an empty shell for its first 30 s: closed again only counts after Arch84's black screen
            s = self.state()
            if s == "arch":
                seen, gone = True, 0
            elif seen and s in ("pyshell", "home"):
                gone += 1
                if gone >= 3:
                    return False
        return False


# ---------------------------------------------------------------- the update
def has(calc, name, text):
    return text.encode() in (calc.read(name) or b"")


def installed_build(calc):
    """the build on the calculator: its id, "stub" after an interrupted update, "" when it has none, None without ARCH84"""
    data = calc.read(LAUNCHER)
    if data is None:
        return None
    if STUB_MARK.encode() in data:
        return "stub"
    m = re.search(rb'_BUILD = "([^"]*)"', data)
    return m.group(1).decode() if m else ""


def installed_left(calc):
    """the parts that the installed launcher leaves out"""
    m = re.search(rb'_LEFT = "([^"]*)"', calc.read(LAUNCHER) or b"")
    return [w for w in m.group(1).decode().split() if w[0].islower()] if m else []


def stop_both(calc):
    """neither launcher starts anything; the one in RAM first, it is the one people use"""
    for n in (LAUNCHER, BAK_LAUNCHER):
        if not has(calc, n, STUB):
            calc.put(n, STUB, archive=n != LAUNCHER)


def install(rel, calc, store):
    """sends `rel`; the calculator is at its home screen. Can be repeated after any interruption: a launcher that is there
    always has all of its programs."""
    now = installed_build(calc)
    launcher = rel.programs[-1][1]
    differ = [(n, t) for n, t in rel.programs[:-1] if not has(calc, n, t)]
    log.info("installed: %s, new: %s, %d programs differ", now or "unknown", rel.build, len(differ))
    copied = has(calc, BAK_LAUNCHER, launcher)
    if now == rel.build and not differ and copied and has(calc, LAUNCHER, launcher):
        return 0
    store.note(pending=rel.build, pending_left=list(rel.left))
    if now != rel.build:        # (other parts of the same build: both launchers go on working)
        stop_both(calc)
        copied = False
    for n, t in differ:
        calc.put(n, t)
    if not copied:
        calc.put(BAK_LAUNCHER, launcher)
    calc.put(LAUNCHER, launcher, archive=False)
    return len(differ) + 1


def begin(rel, calc, store):
    """the starter on a calculator without Arch84, which is at its home screen"""
    small = rel.small()
    with calc.lock():
        there = installed_build(calc)
        if there is not None and there != rel.build:
            raise UpdateError("Arch84 is on this calculator already: type archinstall there")
        if there == rel.build and ISO not in installed_left(calc):
            raise UpdateError("this Arch84 is installed already")
        for n, t in small.programs:
            if not has(calc, n, t):
                calc.put(n, t, archive=n != LAUNCHER)
    store.note(booted=rel.build)
    return len(small.programs)


def run(rel, calc, store):
    """the whole update, from the Python shell or the home screen to the new prompt"""
    calc.leave()
    with calc.lock():
        calc.save_files()
        there = installed_build(calc)
        booted = store.state.get("booted")
        if there and there == booted:
            store.note(booted_left=installed_left(calc))
        before = None               # what is known to start, if the new one does not
        if there in (booted, "stub", None) and booted in store.builds():     # (not a build that deploy.py sent)
            before = store.load(booted).without(store.state.get("booted_left") or ())
        sent = install(rel, calc, store)
    log.info("%d programs sent, starting", sent)
    if calc.start():
        store.note(pending=None, booted=rel.build, booted_left=list(rel.left))
        store.tidy()
        log.info("Arch84 %s (%s) is running", rel.version, rel.build)
        return True
    store.note(failed=rel.build, pending=None)          # (--finish must not send it again)
    calc.leave()
    if before and (before.build, list(before.left)) != (rel.build, list(rel.left)):
        log.error("it did not get to its prompt: back to %s", before.build)
        with calc.lock():
            install(before, calc, store)
        store.note(pending=None)
        if not calc.start():        # (it stays: it did work, and the screen may have been misread)
            log.error("that was not seen to start either")
        return False
    with calc.lock():
        stop_both(calc)
    log.error("Arch84 does not start. Send another version: tools/a84update.py --back, or deploy.py")
    return False


class Updater:
    """what the bridge uses: prepare() while the calculator waits, go() when it has closed Arch84"""
    def __init__(self, fetch, calc=None, store=None, url=SYS_URL):
        self.fetch = fetch          # url -> bytes
        self.calc = calc
        self.store = store
        self.url = url
        self.rel = None

    def prepare(self, args):
        try:
            ch, build, *left = args.decode("ascii").split(" ")
        except ValueError:
            raise UpdateError("bad request")
        if ch not in CHANNELS or not ok_build(build) or len(left) > 1:
            raise UpdateError("bad request")
        if self.store is None:
            self.store = Store()
        if build in self.store.builds():
            rel = self.store.load(build)
        else:
            data = self.fetch(self.url + zip_name(build))
            rel = self.store.add(data, self.fetch(self.url + zip_name(build) + ".sig"))
        if rel.build != build or rel.channel != ch:
            raise UpdateError("the release is not what was asked for")
        left = left[0].split(",") if left else ()
        # `pacman -S`, `-R` ask for the version that runs, and exactly; an update may have other parts than the version before it
        self.rel = rel = rel.without(left if build == self.store.state.get("booted") else rel.still(left))
        return "Arch84 %s, %d programs, checked." % (rel.version, len(rel.programs))

    def go(self):
        rel, self.rel = self.rel, None
        try:
            return run(rel, self.calc or Calculator(), self.store)
        except (UpdateError, RuntimeError, OSError, TimeoutError, SystemExit) as e:
            log.error("update stopped: %s", e)
            return False


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--status", action="store_true")
    g.add_argument("--file")
    g.add_argument("--finish", action="store_true")
    g.add_argument("--back", action="store_true")
    g.add_argument("--starter", nargs="?", const="", metavar="FOLDER",
                   help="send the small Arch84 with archinstall to an empty calculator (or write its programs to FOLDER)")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    store = Store()
    if a.status:
        print("kept: " + (" ".join(store.builds()) or "none"))
        for k in sorted(store.state):
            print("%s: %s" % (k, store.state[k]))
        return 0
    try:
        if a.file:
            with open(a.file, "rb") as f, open(a.file + ".sig", "rb") as g:
                rel = store.add(f.read(), g.read())
        elif a.starter is not None:
            if not store.builds():
                raise UpdateError("no release is kept here")
            rel = store.load(store.builds()[-1])
            if a.starter:
                os.makedirs(a.starter, exist_ok=True)
                for n, t in rel.small().programs:
                    with open(os.path.join(a.starter, n + ".py"), "w", encoding="utf-8") as f:
                        f.write(t)
                store.note(booted=rel.build)
                print("%d programs in %s: send them all, then run ARCH84" % (len(rel.small().programs), a.starter))
                return 0
            calc = Calculator()
            calc.leave()
            print("%d programs sent" % begin(rel, calc, store))
            return 0 if calc.start() else 1
        elif a.finish:
            k = "pending" if store.state.get("pending") else "booted"      # (none waits: the last one that worked)
            if store.state.get(k) not in store.builds():
                raise UpdateError("no update is waiting")
            rel = store.load(store.state[k]).without(store.state.get(k + "_left") or ())
        else:
            older = [b for b in store.builds() if int(b.split(".")[0]) < int((store.state.get("booted") or "0").split(".")[0])]
            if not older:
                raise UpdateError("no older release is kept here")
            rel = store.load(older[-1])
        return 0 if run(rel, Calculator(), store) else 1
    except (UpdateError, RuntimeError, OSError) as e:
        sys.exit("a84update: stopped: " + str(e) + ("\ncontinue with --finish" if store.state.get("pending") else ""))


if __name__ == "__main__":
    sys.exit(main())
