#!/usr/bin/env python3
"""send.py FILE...: gameboy.evapp and games (*.gb) onto a calculator with EVOKER 2, over older ones of the same name, and read back.
    send.py out/gameboy.evapp out/demo.gb MYGAME=some-long-name.gb
A game's name on the calculator: NAME=, else the first eight letters and digits of the file's. Restarts the calculator first: files only
right after a restart and before EVOSETUP. Then: native/mpflash/tools/open_loader.sh. Saved games stay."""
import re, subprocess, sys, time
from pathlib import Path
TOOLS = Path(__file__).resolve().parents[1] / "mpflash/tools"
sys.path.insert(0, str(TOOLS))
import install_evoker2 as E
I = E.I
APP = "gameboy"


def is_game(b):
    """as in main.c"""
    return len(b) >= 0x8000 and not len(b) & (len(b) - 1) and sum(-x - 1 for x in b[0x134:0x14D]) & 255 == b[0x14D]


def why_not(b):
    """None: main.c can run it"""
    if not is_game(b):
        return "no Game Boy game (its header is wrong)"
    if b[0x143] == 0xC0:
        return "only for the Game Boy Color"
    if b[0x147] not in (0, 1, 2, 3, 5, 6, 8, 9, 15, 16, 17, 18, 19, 25, 26, 27, 28, 29, 30):
        return "a cartridge that is not supported"


def named(spec):
    """-> (name on the calculator, path)"""
    name, eq, path = spec.partition("=")
    if not eq:
        path, name = spec, re.sub("[^A-Za-z0-9]", "", Path(spec).stem).lstrip("0123456789")[:8]
    if path.endswith(".evapp"):
        name = APP
    elif not re.fullmatch("[A-Za-z][A-Za-z0-9]{0,7}", name) or name.lower() in (APP, "evosetup", "mploader") or re.fullmatch("(?i)MP.[A-Z]|GB[0-9A-F]{6}", name):
        sys.exit("STOPPED: choose another name with NAME=" + path)
    return name.lower(), Path(path)


def main(specs):
    files = {}
    for s in specs:
        n, path = named(s)
        if n in files:
            sys.exit("STOPPED: two files would be called " + n.upper())
        files[n] = b = path.read_bytes()
        if n == APP:
            I.evopack.validate_app_package(b)
        elif why_not(b):
            sys.exit("STOPPED: %s: %s" % (path, why_not(b)))
    if not files:
        sys.exit(__doc__)
    subprocess.run(["bash", "-c", '. "$1"; wait_for any && fresh_calc_screen', "-", str(TOOLS / "device.sh")], check=True)
    with E.usb_lock():
        I.init_usb_client()
        I.evo_usb.list_files = E.never
        connect = I.evo_usb.connect
        I.evo_usb.connect = lambda *x, **k: (time.sleep(0.1), connect(*x, **k))[1]      # (as in install_evoker2.py)
        pk = I.evopack.load_package(I.JAILBREAK)
        pk["apps"] = [{"id": n} for n in files]         # (contents() asks for each file by its name)
        there = E.contents(pk)
        if "mploader" not in there:
            sys.exit("STOPPED: no ARCH84 for EVOKER 2 there (install_evoker2.py)")
        for n in files:
            old = there.get(n)
            if old and not (E.title(old) == "GAMEBOY" if n == APP else is_game(old)):
                sys.exit("STOPPED: the calculator has another file %s: choose another name" % n.upper())
        I._archive_files = lambda: {n: len(b) for n, b in there.items()}
        I.store_files(files, E.UI())
        there = E.contents(pk)
        bad = [n for n, b in files.items() if there.get(n) != b]
        if bad:
            sys.exit("STOPPED: not as sent when read back: " + ", ".join(bad))
        print("ok read back: %d files, %d bytes" % (len(files), sum(map(len, files.values()))))


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except I.InstallError as e:
        sys.exit("STOPPED: %s\nLook at the calculator's screen before anything else; do not send again blindly" % e)
