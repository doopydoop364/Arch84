#!/usr/bin/env python3
"""send.py DIR: what build.sh made (doom.evapp, DOOMA.bin...) onto a calculator with EVOKER 2, over an older one, and read back.
Restarts it first: files only right after a restart and before EVOSETUP. Then: native/mpflash/tools/open_loader.sh. Saved games stay, but
one from a level that is not there any more does not load."""
import subprocess, sys, time
from pathlib import Path
TOOLS = Path(__file__).resolve().parents[1] / "mpflash/tools"
sys.path.insert(0, str(TOOLS))
import install_evoker2 as E
I = E.I


def main():
    where = Path(sys.argv[1])
    files = {I.DOOM_APP: (where / "doom.evapp").read_bytes()}
    files.update({n: (where / (n.upper() + ".bin")).read_bytes() for n in I.DOOM_FILES if (where / (n.upper() + ".bin")).exists()})
    I.evopack.validate_app_package(files[I.DOOM_APP])
    if len(files) < 2:
        sys.exit("STOPPED: no DOOMA.bin in " + str(where))
    subprocess.run(["bash", "-c", '. "$1"; wait_for any && fresh_calc_screen', "-", str(TOOLS / "device.sh")], check=True)
    with E.usb_lock():
        I.init_usb_client()
        I.evo_usb.list_files = E.never
        connect = I.evo_usb.connect
        I.evo_usb.connect = lambda *x, **k: (time.sleep(0.1), connect(*x, **k))[1]      # (as in install_evoker2.py)
        pk = I.evopack.load_package(I.JAILBREAK)
        if "mploader" not in E.contents(pk):
            sys.exit("STOPPED: no ARCH84 for EVOKER 2 there (install_evoker2.py)")
        I._archive_files = lambda: {n: len(b) for n, b in E.contents(pk).items()}
        I.store_doom(files, E.UI())
        there = E.contents(pk)
        bad = [n for n, b in files.items() if there.get(n) != b]
        if bad:
            sys.exit("STOPPED: not as sent when read back: " + ", ".join(bad))
        print("ok read back: %d files, %d bytes" % (len(files), sum(map(len, files.values()))))


if __name__ == "__main__":
    try:
        main()
    except I.InstallError as e:
        sys.exit("STOPPED: %s\nLook at the calculator's screen before anything else; do not send again blindly" % e)
