#!/usr/bin/env python3
"""Install the MicroPython flash loader (mploader.ev2i) onto the Evo as an EVOKER
app, using the proven rEVOluTIon installer path (install.install_app), mirroring
the scratchpad install_app.py that installed it before.

CRITICAL: an EXPLICIT slot is passed so install_app never calls
evo_usb.list_files() -- that call desyncs the USB link and must never run (see
the standing autonomous rules / ARCH84_HANDOFF). Default slot: evpp.

SAFETY:
  * Dry run by DEFAULT: resolves + sanity-checks the .ev2i, installs nothing.
    Pass --install to write to the device.
  * --install touches the device over USB -> run ONLY with the user present
    (installing an app kicks the calc OFF the grid to the home screen), after
    backing up, and when nothing else holds the USB.
  * Store the mpim/mpix/mpip vars FIRST (tools/store_mpvars.py --store), THEN
    install the loader, THEN reboot and navigate -- doing USB writes after you
    reach the grid knocks you back off it.

Usage:
  python3 tools/install_loader.py                 # dry run (default)
  python3 tools/install_loader.py --install        # install to slot evpp
  python3 tools/install_loader.py --install evpq    # install to a different slot
  python3 tools/install_loader.py /path/to/x.ev2i --install
  REVOLUTION_ROOT=/path/to/rEVOluTIon python3 tools/install_loader.py ...
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Built loader lives in the arch84-fast-boot worktree's mploader dir.
DEFAULT_EV2I = Path(os.environ.get(
    "MPLOADER_EV2I",
    os.path.expanduser(
        "~/evo_usb_py/.claude/worktrees/arch84-fast-boot/native/mploader/mploader.ev2i")))
REVO = Path(os.environ.get("REVOLUTION_ROOT",
                           os.path.expanduser("~/Downloads/rEVOluTIon")))
DEFAULT_SLOT = "evpp"


def main(argv):
    do_install = "--install" in argv
    rest = [a for a in argv[1:] if not a.startswith("--")]
    # positional: [ev2i_path] [slot]  (either optional)
    ev2i = DEFAULT_EV2I
    slot = DEFAULT_SLOT
    for a in rest:
        if a.endswith(".ev2i") or "/" in a:
            ev2i = Path(a).resolve()
        else:
            slot = a

    if not ev2i.exists():
        sys.exit(f"loader not found: {ev2i} -- build it with "
                 f"evoker/tools/build_app.py, or set MPLOADER_EV2I")
    data = ev2i.read_bytes()
    # .ev2i sanity: non-empty, plausible size (the loader is ~2 KB).
    if len(data) < 64 or len(data) > 64 * 1024:
        sys.exit(f"{ev2i} is {len(data)} B -- not a plausible .ev2i app")
    if not REVO.joinpath("installer", "install.py").exists():
        sys.exit(f"rEVOluTIon installer not found under {REVO} "
                 f"(set REVOLUTION_ROOT).")

    print(f"loader {ev2i.name}  {len(data)} B  -> slot {slot!r} "
          f"(explicit slot: no list_files)")

    if not do_install:
        print("\n(dry run -- nothing installed; pass --install to write to the "
              "device)")
        return

    os.chdir(REVO)
    sys.path.insert(0, str(REVO))
    sys.path.insert(0, str(REVO / "installer"))
    import install  # noqa: E402
    install.init_usb_client()

    class UI:
        def begin(self, m): print(m)
        def done(self, m): print(m)

    install.install_app(str(ev2i), "MPLOADER", "MicroPython flash loader",
                        None, slot, UI())
    print(f"\nInstalled MPLOADER to slot {slot!r}. Reboot, then find it on the "
          f"grid and launch (screenshot before every key).")


if __name__ == "__main__":
    main(sys.argv)
