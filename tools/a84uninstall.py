#!/usr/bin/env python3
"""Take Arch84 off the calculator: its programs, their backups, and the lists its files are saved in.

  python3 tools/a84uninstall.py            only look: what is there, and what would be deleted
  python3 tools/a84uninstall.py --delete   back up the files to ~/Arch84Backups, then delete

Type `exit` in Arch84 first and leave the Python app: it only starts from the home screen, and stops at
the first thing that goes wrong. Everything is asked for by exact name (listing the calculator's files can
freeze it) and read before it is deleted: a program or list with one of these names that Arch84 did not
make stays, and is reported. `uninstall` in Arch84 has the network bridge do this. Deleting cannot be undone on the calculator; the backup can be put back
with `a84backup.py after-clear DIR` once Arch84 is there again.
"""
import argparse
import datetime
from pathlib import Path
import string
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import a84backup            # noqa: E402
import deploy               # noqa: E402

PROGRAM, LIST = 15, 1
MAGICS = (8484, 8485, 8486)         # first number of every list: A84ST, A84KN (history), A84BL (file text)
GAP = 40                            # so many missing numbers in a row end a series of lists


def item(evo, kind, name):
    return {"type": kind, "tokName": evo.token_encode_name(name), "name": name}


def fetch(evo, kind, name):
    return deploy.read_program(evo, name) if kind == PROGRAM else a84backup.get(evo, name)


def ours(evo, kind, name, raw):
    """did Arch84 make this?"""
    if kind == PROGRAM:
        return b"A84" in raw or b"Arch84" in raw
    try:
        n = a84backup.numbers(evo, raw)
    except ValueError:
        return False
    return bool(n) and int(n[0]) in MAGICS


def program_names():
    """every A84xx there can be (bundles and modules of old versions too), copies first, the launcher last"""
    chars = string.digits + string.ascii_uppercase
    two = [a + b for a in chars for b in chars]
    return ["A84" + x for x in two] + ["A84" + x + "BAK" for x in two] + ["RESTOR84", "RESTOR8D", "ARC84BAK", "ARCH84"]


def series(evo, names):
    miss = 0
    for n in names:
        raw = fetch(evo, LIST, n)
        if raw is None:
            miss += 1
            if miss >= GAP:
                return
        else:
            miss = 0
            yield LIST, n, raw


def find(evo, say=lambda s: None):
    """-> [(kind, name, raw)]; the two lists that make a save live come first, so that a delete that is
    cut short leaves no half save behind that looks whole"""
    out = []
    for n in ("A84", "A84Q", "ZTM"):
        raw = fetch(evo, LIST, n)
        if raw is not None:
            out.append((LIST, n, raw))
    for i in range(10):
        raw = fetch(evo, LIST, "SHIS%d" % i)
        if raw is not None:
            out.append((LIST, "SHIS%d" % i, raw))
    for p in "SQT":
        for slot in range(10):
            say("lists %s%d" % (p, slot))
            if p != "S" and fetch(evo, LIST, "%s%d000" % (p, slot)) is None:
                continue
            out += series(evo, ("%s%d%03d" % (p, slot, i) for i in range(1000)))
    say("lists X")
    out += series(evo, ("X%04d" % i for i in range(10000)))
    for i, n in enumerate(program_names()):
        if i % 100 == 0:
            say("programs %d of %d" % (i, len(program_names())))
        raw = fetch(evo, PROGRAM, n)
        if raw is not None:
            out.append((PROGRAM, n, raw))
    return out


def delete(evo, kind, name):
    """one variable by its exact name; proves that it is gone"""
    evo._put_request("hh01/del/" + evo.variable_resource_name(item(evo, kind, name)), b"\x00")
    if fetch(evo, kind, name) is not None:
        raise RuntimeError(name + " is still there")


def main(argv=None, evo=None, say=print):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--delete", action="store_true", help="delete what was found (after a backup of the files)")
    ap.add_argument("--no-backup", action="store_true", help="delete without a backup (a damaged save cannot be backed up)")
    a = ap.parse_args(argv)
    if a84backup.running():
        sys.exit("Arch84 is open: type `exit` there first")
    if evo is None:
        import evo_usb as evo
        from a84update import Calculator
        if Calculator().state() != "home":      # with the Python app open the calculator refused deletes, then all of USB
            sys.exit("the calculator has to show its home screen: leave the Python app first")
    return remove(evo, a.delete, not a.no_backup, say)


def remove(evo, really, backup=True, say=print):
    """the calculator is at its home screen: list what Arch84 made and, if `really`, save its files and delete it"""
    from usblock import usb_lock
    with usb_lock(timeout=600):
        found = find(evo, say)
        mine = [f for f in found if ours(evo, *f)]
        for f in found:
            if f not in mine:
                say("not made by Arch84, stays: " + f[1])
        size = sum(len(raw) for k, n, raw in mine)
        say("Arch84: %d programs and %d lists, %d KB" % (sum(k == PROGRAM for k, n, r in mine),
                                                       sum(k == LIST for k, n, r in mine), size // 1000))
        for k, what in ((PROGRAM, "programs: "), (LIST, "lists: ")):
            say(what + " ".join(n for kind, n, raw in mine if kind == k))
        if not really or not mine:
            return mine
        if backup and any(n == "A84" and k == LIST for k, n, r in mine):
            dest = a84backup.HOME / datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
            save = a84backup.fetch(evo)
            a84backup.save(evo, save, dest)         # raises unless it can be read back
            say("files saved in " + str(dest))
            there = {n for k, n, r in mine if k == LIST}
            mine += [(LIST, n, r) for n, r in save.items() if n not in there]       # (behind a long gap)
        for i, (kind, name, raw) in enumerate(mine):
            delete(evo, kind, name)
            if i % 20 == 0:
                say("deleted %d of %d" % (i + 1, len(mine)))
        say("Arch84 is gone from the calculator")
    return mine


if __name__ == "__main__":
    main()
