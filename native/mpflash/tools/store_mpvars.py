#!/usr/bin/env python3
"""Store the Arch84 flash-build vars (mpim, mpix, mpip) on the Evo as archive
variables, using the PROVEN raw-binary container path from the rEVOluTIon
installer (the same install._binary_container + store_archive_container that
stored xipf/xipg and mpim/mpix in earlier sessions).

  mpim = image/mpim.bin   XIP interpreter .text (one var, < 64 KB)
  mpix = image/mpix.bin   header + ram_init + reloc table + CRC
  mpip = image/pack.bin   APK1 .mpy module pack            (NEW)

_binary_container wraps the bytes in a well-formed type-15 CBOR container with a
metaData block, so the Archive stays well-formed (NOT a raw class-0x11 blob that
could corrupt a menu rebuild). _name_tokens yields exactly the tokens the loader
resolves: mpim 0C E8 0F E8 08 E8 0C E8, mpix ...17 E8, mpip ...0F E8.

SAFETY:
  * Dry run by DEFAULT: prints tokens/sizes, stores nothing. Pass --store to write.
  * --store touches the device over USB -> run ONLY with the user present
    (RAM-clear risk), after backing up the Arch84 fs, and when nothing else holds
    the USB (share the lock; do NOT run while deploy.py/a84backup.py are active).
  * evo_usb's CBOR length fields are 16-bit, so each var must be < 64 KB. The
    script refuses a larger payload rather than emit a truncated length.
  * This does NOT read back / verify: confirm by launching the loader on-device
    (it shows "pack <addr>" when mpip resolved). Do not add a read-back that calls
    --list-files; that desyncs the USB.

Usage:
  python3 tools/store_mpvars.py                 # dry run (default)
  python3 tools/store_mpvars.py --store         # actually store all three
  python3 tools/store_mpvars.py --store mpip    # store just one (name(s) after flags)
  REVOLUTION_ROOT=/path/to/rEVOluTIon python3 tools/store_mpvars.py ...
"""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent            # arch84-mpflash/tools
IMAGE = Path(os.environ.get("IMAGE_DIR", Path.home() / "arch84-mpflash" / "image"))      # where build_flash.sh puts it
REVO = Path(os.environ.get("REVOLUTION_ROOT",
                           os.path.expanduser("~/Downloads/rEVOluTIon")))

VARS = [                                            # (name, payload path)
    ("mpim", IMAGE / "mpim.bin"),
    ("mpix", IMAGE / "mpix.bin"),
]
VARS += [("mpi" + c, p) for c, p in zip("pqrstuvwyz", sorted(IMAGE.glob("pack?.bin")))]     # mpip, mpiq, ... (x is the header)
VARS += [("mpi" + p.stem[-1].lower(), p) for p in sorted(IMAGE.glob("opt_?.bin"))]        # mpic, mpih, mpik: algebra, manual, self-test
VARS += [("mpin", p) for p in [IMAGE / "net.bin"] if p.is_file()]       # the native modules (native/netmod, native/tlsmod)
VARS += [("mpil", p) for p in [IMAGE / "tls.bin"] if p.is_file()]
MAX_VAR = 64 * 1024                                 # evo_usb 16-bit CBOR limit


def main(argv):
    store = "--store" in argv
    wanted = [a for a in argv[1:] if not a.startswith("--")]

    if not REVO.joinpath("installer", "install.py").exists():
        sys.exit(f"rEVOluTIon installer not found under {REVO} "
                 f"(set REVOLUTION_ROOT).")
    # install.py does sys.path.insert('.') / 'installer' relative to cwd, so run
    # from the rEVOluTIon root, exactly as store_var.py did.
    os.chdir(REVO)
    sys.path.insert(0, str(REVO))
    sys.path.insert(0, str(REVO / "installer"))
    import install  # noqa: E402

    # Loads the pinned evo_usb module (cbor_text/cbor_bytes live there); this only
    # imports it (cached in /tmp), it does NOT open the serial port -- device I/O
    # happens lazily in store_archive_container -> _put_request, below.
    install.init_usb_client()

    todo = [(n, p) for (n, p) in VARS if not wanted or n in wanted]
    if not todo:
        sys.exit(f"no known var matched {wanted!r} (known: mpim mpix mpip)")

    # Validate every payload BEFORE touching the device, so a bad file can't
    # leave the Archive half-written.
    prepared = []
    for name, path in todo:
        if not path.exists():
            sys.exit(f"missing {path} -- run tools/build_flash.sh first")
        data = path.read_bytes()
        if len(data) >= MAX_VAR:
            sys.exit(f"{name}: {len(data)} B >= 64 KB; evo_usb cannot encode it "
                     f"in one var")
        tok = install._name_tokens(name)
        cont = install._binary_container(data, tok)
        prepared.append((name, path, data, tok, cont))
        print(f"{name:4s} <- {path.name:10s} tokens {tok.hex()}  "
              f"payload {len(data)} B  container {len(cont)} B")

    if not store:
        print("\n(dry run -- nothing stored; pass --store to write to the device)")
        return

    for name, _path, _data, tok, cont in prepared:
        install.store_archive_container(tok, cont, 15)
        print(f"STORED {name} over USB")
    print("\nDone. Launch the loader on-device; it should show 'pack <addr>' "
          "when mpip resolved.")


if __name__ == "__main__":
    main(sys.argv)
