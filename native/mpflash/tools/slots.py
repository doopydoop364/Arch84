#!/usr/bin/env python3
"""EVOKER's app slots on the calculator (evpa..evpp): what is in them; copies of all; delete one by its TITLE.
    slots.py SAVE_DIR                       read every slot into SAVE_DIR/<slot>.bin, print slot, title, size
    slots.py SAVE_DIR --delete TITLE...     delete these (only what was read and saved first, and the title must match)
    slots.py SAVE_DIR --put SLOT...         put saved copies back
    slots.py --pad                          add the filler record evpz, or remove it (against the "weird mode", see docs/NATIVE_PLAN.md)
After a fresh reboot and before EVOSETUP, as every transfer; holds the USB lock."""
import os, sys
from pathlib import Path
REVO = Path(os.environ.get("REVOLUTION_ROOT", os.path.expanduser("~/Downloads/rEVOluTIon")))
WT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(REVO), str(REVO / "installer"), str(WT / "tools")]
import install
from usblock import usb_lock


def read(slot):
    """the app's bytes, or None"""
    enc = install.evo_usb.url_encode_name_bytes(install._name_tokens(slot) + b"\0\0")
    try: raw = install.evo_usb._get_request("hh01/get/hh01/xfr/var?name=%s&type=15" % enc)
    except RuntimeError as e:
        if "timed out" in str(e): raise
        return None
    return bytes(install.evo_usb.cbor_loads(raw)["data"])


def title(b): return b[12:28].split(b"\0", 1)[0].decode("ascii", "replace")


def pad():
    t = install._name_tokens("evpz")        # not one of EVOKER's slots, so it is not in its list
    if read("evpz") is None:
        install.store_archive_container(t, install._binary_container(b"ARCH84 filler, may be deleted...", t))
        print("filler added")
    else:
        install.delete_archive_name(t)
        print("filler removed")


def main(a):
    if a == ["--pad"]:
        os.chdir(REVO); install.init_usb_client()
        return pad()
    d = Path(a[0]).resolve(); d.mkdir(parents=True, exist_ok=True)
    os.chdir(REVO); install.init_usb_client()
    names = ["evp" + c for c in "abcdefghijklmnop"]
    if a[1:2] == ["--put"]:
        for s in a[2:]:
            b, t = (d / (s + ".bin")).read_bytes(), install._name_tokens(s)
            install.store_archive_container(t, install._binary_container(b, t))
            print("put back", s, title(b))
        return
    have = {}
    for s in names:
        b = read(s)
        if b:
            have[s] = b; (d / (s + ".bin")).write_bytes(b)
        print(s, "%-16s %6d" % (title(b), len(b)) if b else "-", flush=True)
    if a[1:2] == ["--delete"]:
        for t in a[2:]:
            m = [s for s, b in have.items() if title(b) == t]
            if len(m) != 1: sys.exit("%s: found in %s, nothing deleted" % (t, m or "no slot"))
            install.delete_archive_name(install._name_tokens(m[0]))
            print("deleted", m[0], t, "" if read(m[0]) is None else "BUT IT IS STILL THERE")


if __name__ == "__main__":
    with usb_lock(): main(sys.argv[1:])
