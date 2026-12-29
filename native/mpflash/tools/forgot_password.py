#!/usr/bin/env python3
"""Forgot the password of Arch84? This leaves a mark on the calculator, and at its next start Arch84 takes the password of its first user away
(A84LO.forgotten) and deletes the mark. Nothing else changes; then `passwd` sets a new one.
    forgot_password.py            show what would be sent
    forgot_password.py --store    send it. The calculator is at its home screen after a fresh reboot, as for every transfer
The mark is a list as Arch84 keeps them in the Archive (native/mpflash/port/arch84_store.c): PWRST = [84]."""
import os
import struct
import sys
from pathlib import Path

REVO = Path(os.environ.get("REVOLUTION_ROOT", os.path.expanduser("~/Downloads/rEVOluTIon")))
WT = Path(__file__).resolve().parents[3]


def record(values, turn=1):
    b = bytes([0x41, 0x38, turn, len(values)]) + b"".join(v.to_bytes(5, "big") for v in values)
    h = 2166136261                      # FNV-1a
    for c in b:
        h = (h ^ c) * 16777619 & 0xFFFFFFFF
    return b + struct.pack("<I", h)


def main(argv):
    data = record([84])
    print("pwrst%s: %s" % ("a", data.hex()))
    if argv != ["--store"]:
        print("not sent: --store sends it")
        return
    sys.path[:0] = [str(REVO), str(REVO / "installer"), str(WT / "tools")]
    os.chdir(REVO)
    import install
    from usblock import usb_lock
    with usb_lock():
        install.init_usb_client()
        name = install._name_tokens("pwrsta")           # (the last letter: which of the two copies of a list)
        install.store_archive_container(name, install._binary_container(data, name), 15)
    print("sent. Start Arch84: it says that the password is gone")


if __name__ == "__main__":
    main(sys.argv[1:])
