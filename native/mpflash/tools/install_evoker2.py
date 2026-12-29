#!/usr/bin/env python3
"""EVOKER 2 and our loader for it on the calculator, by the functions of its published installer. In place of EVOKER 1.2.1 too.

    install_evoker2.py                      only looks: what is there, what would go, what would come
    install_evoker2.py --install            does it: saves every EVOKER app to BACKUP first, restarts the calculator, sends, reads back
      --apps ID...                          these of its apps (default: those the calculator has in the old format)
      --loader FILE.evapp                   our loader (default: built now, native/build2.sh)
      --backup DIR                          (default: ~/Arch84Backups/evoker-DATE)

EVOKER 2 deletes all apps in the format of EVOKER 1. Afterwards: send_build.sh (runs EVOSETUP). Archived files and Arch84's files stay.
Back to 1.2.1: its own install.py, then `slots.py BACKUP --put SLOT...` with the slots of the backup.

It never lists the calculator's directory (that breaks the USB link of a real one) but asks for each file by name, as slots.py does."""
import argparse, json, os, subprocess, sys, tempfile, time
from pathlib import Path
WT = Path(__file__).resolve().parents[3]
SDK = Path(os.environ.get("EVOKER2_SDK", Path.home() / "ti84evo-emu-src/evoker2"))
sys.dont_write_bytecode = True
sys.path[:0] = [str(SDK), str(SDK / "installer"), str(WT / "tools")]
import install as I
from usblock import usb_lock


class UI:
    def begin(self, m): print("..", m, flush=True)
    def done(self, m): print("ok", m, flush=True)
    def ask(self, m): return ""


def never(*a, **k):
    sys.exit("STOPPED: something wants to list the directory")


def names(pk):
    return ["evosetup", "mploader", *(a["id"] for a in pk["apps"]), *I.OLD_APP_FILES, I.DOOM_APP, *I.DOOM_FILES, *I.DOOM_SAVES]


def contents(pk):
    """{name: bytes} of the files of any EVOKER that are there"""
    there = {}
    for n in names(pk):
        try:
            there[n] = I._file_data(n)
        except I.InstallError as e:
            if not I.evo_usb.is_raw_transfer_error(str(e), ("NF",)):        # (not found; anything else is a failure)
                raise
    return there


def title(b):
    return b[12:28].split(b"\0", 1)[0].decode("ascii", "replace")


def choose(pk, there, wanted=None):
    """-> (apps of the package to install, {old slot: title} that go)"""
    old = {n: title(b) for n, b in there.items() if n in I.OLD_APP_FILES and b.startswith(I.evopack.APP_MAGIC)}
    if wanted is None:
        wanted = [a["id"] for a in pk["apps"] if a["id"] in there or a["title"].upper() in {t.upper() for t in old.values()}]
    unknown = set(wanted) - {a["id"] for a in pk["apps"]}
    if unknown:
        sys.exit("STOPPED: EVOKER 2 has no app " + ", ".join(sorted(unknown)))
    return [a for a in pk["apps"] if a["id"] in wanted], old


def save(there, where):
    where.mkdir(parents=True, exist_ok=True)
    for n, b in there.items():
        f = where / (n + ".bin")
        if f.exists() and f.read_bytes() != b:
            sys.exit("STOPPED: another %s is there already, choose another --backup" % f)
        f.write_bytes(b)
        assert f.read_bytes() == b


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--apps", nargs="*")
    ap.add_argument("--loader", type=Path)
    ap.add_argument("--backup", type=Path, default=Path.home() / "Arch84Backups" / time.strftime("evoker-%Y-%m-%d-%H%M"))
    a = ap.parse_args()
    with tempfile.TemporaryDirectory() as t:
        if a.loader is None:
            a.loader = Path(t, "mploader.evapp")
            subprocess.run(["sh", str(WT / "native/build2.sh"), str(a.loader)], check=True, env=dict(os.environ, EVOKER2_SDK=str(SDK)))
        loader = a.loader.read_bytes()
    I.evopack.validate_app_package(loader)
    if a.install:       # files only right after a restart and before EVOSETUP; and this proves that the calculator screen is there
        subprocess.run(["bash", "-c", '. "$1"; wait_for any && fresh_calc_screen', "-", str(WT / "native/mpflash/tools/device.sh")], check=True)
    with usb_lock():
        I.init_usb_client()
        I.evo_usb.list_files = never
        # Not one transfer right after the other: the calculator loses the first packet when it comes within a millisecond of its last
        # answer (seen in the emulator, where there is no cable to slow it down)
        connect = I.evo_usb.connect
        I.evo_usb.connect = lambda *x, **k: (time.sleep(0.1), connect(*x, **k))[1]
        pk = json.loads((SDK / "jailbreak/package.json").read_text())
        version = str(I.evo_usb.get_device_info().get("pkg-version"))
        if version not in I.SUPPORTED_OS_VERSIONS:
            sys.exit("STOPPED: EVOKER 2 does not know OS " + version)
        I.DEVICE_OS = version
        there = contents(pk)
        apps, old = choose(pk, there, a.apps)
        print("OS %s; there: %s" % (version, ", ".join("%s (%d)" % (n, len(b)) for n, b in there.items()) or "no EVOKER"))
        print("goes: ", ", ".join("%s %s" % x for x in old.items()) or "nothing")
        print("comes:", ", ".join(x["title"] for x in apps) + (", " if apps else "") + "ARCH84, EVOKER 2", flush=True)
        if not a.install:
            print("(nothing sent; --install does it)")
            return
        if there:
            save(there, a.backup)
            print("saved:", a.backup, flush=True)
        I._archive_files = lambda: {n: len(b) for n, b in contents(pk).items()}
        # We have just restarted it and seen its calculator screen. The installer would do it again and send at the first answer, which comes while
        # it still starts: "busy" (BZ) on the real one, 2026-12-29
        I.restart_old_evoker = lambda ui: None
        I.install(pk, apps, UI())
        f = Path(tempfile.gettempdir(), "mploader-%d.evapp" % os.getpid())
        f.write_bytes(loader)
        try:
            # (the file keeps this name: a program ARCH84 can be there from the version for TI's Python)
            I.install_app(str(f), None, None, None, "MPLOADER", UI())
        finally:
            f.unlink()
        now = contents(pk)
        want = {"mploader": loader, **{x["id"]: (I.JAILBREAK / x["file"]).read_bytes() for x in apps}}
        bad = [n for n, b in want.items() if now.get(n) != b] + [n for n in old if n in now]
        if bad or I.evopack.SETUP_MARK.encode() not in now.get("evosetup", b""):
            sys.exit("STOPPED: not as sent when read back: " + ", ".join(bad or ["evosetup"]))
        print("ok read back: %d apps and EVOSETUP. Next: send_build.sh" % len(want))


if __name__ == "__main__":
    try:
        main()
    except I.InstallError as e:
        sys.exit("STOPPED: %s\nLook at the calculator's screen before anything else; do not send again blindly" % e)
