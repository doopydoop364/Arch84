#!/usr/bin/env python3
"""Back up and restore Arch84's files (the lists they are saved in).

  python3 tools/a84backup.py                  back up to ~/Arch84Backups/<date>
  python3 tools/a84backup.py verify DIR       open a backup with Arch84's own loader (no calculator)
  python3 tools/a84backup.py restore DIR      put it back; what is there now is backed up first
  python3 tools/a84backup.py after-clear DIR  the same after "RAM Cleared", when nothing is left to back up
  python3 tools/a84backup.py files DIR        writes the files of an encrypted backup into it, readable for everybody

Encrypted files (cryptsetup) stay encrypted in the backup (records/): making one and putting it back needs no passphrase, and there is
no files/. It asks for the passphrase to look whether the backup is complete; ENTER goes on without.

Type `exit` in Arch84 first: any USB transfer closes the Python app, and unsaved work with it.
Everything is asked for by exact name (listing the calculator's files can freeze it) and nothing
is ever deleted there. The bridge makes one by itself before each update (auto-<date>, the last 10 stay). A backup has the raw lists (lists/) and, to look at, the files (files/).
"""
import argparse
import datetime
import getpass
import logging
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
HOME = Path(os.environ.get("ARCH84_BACKUPS") or Path.home() / "Arch84Backups")     # (tools/evoemu.sh: those of emulated calculators elsewhere)
log = logging.getLogger("a84backup")


def numbers(evo, body):
    """The numbers of a real-valued list container. On the calculator each is 12 bytes, last number
    first: 9 bytes of decimal digits (lowest pair first), 1, the exponent, 0x23."""
    obj = evo.cbor_loads(body)
    n = obj.get("len")
    data = obj.get("data")
    if obj.get("metaData", {}).get("type") != 1 or obj.get("type") != 0 or not isinstance(n, int):
        raise ValueError("not a list of real numbers")
    if n == 0:
        return []
    if not isinstance(data, bytes) or data[:1] != b"\xe5" or len(data) < 1 + 12 * n:
        raise ValueError("unknown list layout")
    out = []
    for i in range(n):
        e = data[1 + 12 * i:13 + 12 * i]
        if e[9] != 1 or e[11] != 0x23:
            raise ValueError("unknown number layout")
        digits = e[8::-1].hex()
        if not digits.isdigit():
            raise ValueError("damaged number")
        out.append(float(digits[0] + "." + digits[1:] + "e" + str(e[10] - 256 if e[10] > 127 else e[10])))
    out.reverse()
    return out


def get(evo, name):
    """raw container of a list, or None when the calculator has no such list"""
    item = {"type": 1, "tokName": evo.token_encode_name(name), "name": name}
    try:
        return evo._get_request("hh01/get/hh01/xfr/" + evo.variable_resource_name(item))
    except RuntimeError as e:
        if "NF (" in str(e):            # NOTFOUND; anything else is a real error
            return None
        raise


def blocks(nums):
    """the names of the lists that a meta list says the filesystem is in"""
    from A84ST import block_name
    m = [int(x) for x in nums]
    if len(m) != 6 or m[0] != 8484 or not 0 < m[3] <= 999:
        raise ValueError("list A84 is not an Arch84 save")
    return [block_name(m[2], i) for i in range(m[3])]


def load(lists):
    """-> the filesystem in {name: numbers}, read by Arch84 itself (raises ValueError when damaged)"""
    from A84BT import load_fs
    from A84KN import Kernel
    from A84MS import MemStorage
    st = MemStorage()
    st.d = lists
    k = Kernel(st)
    try:
        got = st.read()
        for data in got[1] if got else ():      # the whole stream: its checksum is tested at the end
            pass
    except Exception as e:              # (A84ST's own error; named here, tools/names.txt could not shorten it: test_bundle)
        raise ValueError("damaged save: " + str(e)) from e
    if got is None:
        raise ValueError("no saved filesystem in there")
    err = load_fs(k)[1]
    if err is not None:
        raise ValueError(err)
    return k.vfs


def walk(vfs, path="/"):
    for n in vfs.listdir(path):
        p = path.rstrip("/") + "/" + n
        if p in ("/proc", "/dev"):
            continue
        yield p
        if vfs.isdir(p):
            yield from walk(vfs, p)


def fetch(evo):
    """-> {name: container} of everything the live save uses; the meta list is the last entry"""
    from A84BL import lname, used_ids
    from A84ST import META_NAME
    import a84native
    flash = a84native.there(evo)
    if flash and a84native.encrypted(evo):
        return a84native.records(evo)
    get = a84native.get if flash else globals()["get"]       # (Arch84 in flash: the same lists, as records)
    meta = get(evo, META_NAME)
    if meta is None:
        return None
    raw = {}
    for n in blocks(numbers(evo, meta)):
        raw[n] = get(evo, n)
        if raw[n] is None:
            raise ValueError("list " + n + " is missing")
    vfs = load({n: numbers(evo, b) for n, b in list(raw.items()) + [(META_NAME, meta)]})
    for i in sorted(used_ids(vfs)):
        raw[lname(i)] = get(evo, lname(i))
        if raw[lname(i)] is None:
            raise ValueError("list " + lname(i) + " is missing")
    for i in range(10):                 # the command history (A84KN.store_lines)
        b = get(evo, "SHIS" + str(i))
        if b is None:
            break
        raw["SHIS" + str(i)] = b
    raw[META_NAME] = meta
    return raw


def sealed(raw):
    """is this backup one of encrypted files: {record: bytes} instead of {list: container}?"""
    return "A84" not in raw


def reveal(evo, raw, word):
    """-> the filesystem in an encrypted backup; None: another passphrase. ValueError when something is damaged or missing"""
    from A84BL import lname, used_ids
    import a84native as N
    key = N.unlock(N.body(raw[[n for n in raw if n[:-1] == "A84K"][0]])[1], word)
    if key is None:
        return None
    lists = {n[:-1]: N.reveal(evo, n[:-1], b, key) if n[-1] in N.HIDDEN else N.body(b)[1] for n, b in raw.items()}
    lists["A84"] = lists.pop("A84E")
    for n in blocks(lists["A84"]):
        if n not in lists:
            raise ValueError("list " + n + " is missing")
    vfs = load(lists)
    for i in used_ids(vfs):
        if lname(i) not in lists:
            raise ValueError("list " + lname(i) + " is missing")
    readable(vfs)
    return vfs


def ask(evo, raw, must=False):
    """-> the filesystem in an encrypted backup, or None: nothing was typed"""
    while True:
        word = getpass.getpass("Passphrase" + ("" if must else " (ENTER: do not look inside)") + ": ")
        if not word:
            return None
        vfs = reveal(evo, raw, word)
        if vfs is not None:
            return vfs
        print("No key available with this passphrase.")


def readable(vfs):
    from A84FS import VFSError
    for p in walk(vfs):
        if vfs.isfile(p):
            try:
                vfs.read(p)
            except VFSError as e:
                raise ValueError(p + ": " + str(e)) from e


def write_files(vfs, dest):
    for p in walk(vfs):
        q = dest / p[1:]
        if vfs.isdir(p):
            q.mkdir(parents=True, exist_ok=True)
        else:
            q.parent.mkdir(parents=True, exist_ok=True)
            q.write_text(vfs.read(p), newline="")


def save(evo, raw, dest):
    """writes the backup and proves it can be read; it only gets its final name after that"""
    dest = Path(dest)
    if dest.exists():
        raise ValueError(str(dest) + " exists")
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=".partial-", dir=dest.parent))
    try:
        sub, end = ("records", ".rec") if sealed(raw) else ("lists", ".list")
        (tmp / sub).mkdir()
        for n, b in raw.items():
            with open(tmp / sub / (n + end), "wb") as f:
                f.write(b + evo.evo_checksum(b).to_bytes(2, "big"))
                f.flush()
                os.fsync(f.fileno())
        vfs = check(evo, tmp)[1]
        if vfs is not None:
            write_files(vfs, tmp / "files")
        os.replace(tmp, dest)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return vfs


def auto(evo, home=None, keep=10):
    """what the bridge does before each update, while Arch84 is closed: a backup named auto-<date>, unless the newest one is the
    same; of these the last `keep` stay. Raises (and removes nothing) when the save cannot be read. A newest one that is damaged
    stays as it is, the log says what is wrong with it, and the new one is made all the same. -> its folder or None"""
    home = HOME if home is None else home       # (not as a default above: that one is fixed at the import, and a test with another HOME wrote into the real folder)
    raw = fetch(evo)
    if raw is None:
        return None
    old = sorted(Path(home).glob("auto-*"))
    damaged = None
    if old:
        try:
            if check(evo, old[-1])[0] == raw:
                return old[-1]
        except (ValueError, OSError) as e:
            damaged = old[-1]
            log.warning("the backup %s is damaged (%s): it stays there, a new one is made", damaged, e)
    dest = Path(home) / ("auto-" + datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S"))
    save(evo, raw, dest)
    for d in old[:max(0, len(old) + 1 - keep)]:
        if d == damaged:
            continue
        shutil.rmtree(d, ignore_errors=True)
    return dest


def check(evo, src):
    """-> ({name: container}, filesystem) of a backup; raises ValueError unless every file in it is readable. Of an encrypted one
    ({record: bytes}, None): that nothing changed on the way is all one can see without the passphrase (reveal)"""
    from A84BL import lname, used_ids
    from A84ST import META_NAME
    import a84native
    raw = {}
    lists = {}
    for f in sorted((Path(src) / "records").glob("*.rec")):
        b = f.read_bytes()
        if evo.evo_checksum(b[:-2]) != int.from_bytes(b[-2:], "big") or not a84native.whole(b[:-2]):
            raise ValueError(f.name + " is damaged")
        raw[f.stem] = b[:-2]
    if raw:
        for n in ("A84", "A84K", "A84E"):
            if n not in {r[:-1] for r in raw}:
                raise ValueError("record " + n + " is missing")
        return raw, None
    for f in sorted((Path(src) / "lists").glob("*.list")):
        b = f.read_bytes()
        if len(b) < 3 or evo.evo_checksum(b[:-2]) != int.from_bytes(b[-2:], "big"):
            raise ValueError(f.name + " is damaged")
        raw[f.stem] = b[:-2]
        try:
            lists[f.stem] = numbers(evo, b[:-2])
        except ValueError as e:
            raise ValueError(f.name + " is damaged: " + str(e)) from e

    def need(names):
        for n in names:
            if n not in raw:
                raise ValueError(n + ".list is missing")
    need([META_NAME])
    need(blocks(lists[META_NAME]))
    vfs = load(lists)
    need(lname(i) for i in sorted(used_ids(vfs)))
    readable(vfs)
    return raw, vfs


def restore(evo, raw):
    """sends the lists, the one that makes them the live save last, and reads each back"""
    from A84ST import META_NAME
    import a84native
    if sealed(raw) or a84native.native(evo):        # (Arch84 in flash reads no lists)
        a84native.replace(evo, raw if sealed(raw) else {n + "A": a84native.record(numbers(evo, b)) for n, b in raw.items()})
        return
    for n in [n for n in raw if n != META_NAME] + [META_NAME]:
        b = raw[n]
        evo._put_var_file_to_target(n, b + evo.evo_checksum(b).to_bytes(2, "big"), archive=False)
        back = get(evo, n)
        if back is None or numbers(evo, back) != numbers(evo, b):
            raise ValueError("list " + n + " did not read back correctly; the live save is "
                             + ("damaged: run restore again" if n == META_NAME else "still the old one"))


def running():
    """is Arch84 (a black Python screen) open? False when that cannot be told"""
    try:
        from PIL import Image
    except ImportError:
        return False
    with tempfile.TemporaryDirectory() as d:
        r = subprocess.run([str(ROOT / "tools" / "evo"), "--screenshot", d + "/s.png"], capture_output=True)
        if r.returncode:
            return False
        im = Image.open(d + "/s.png").convert("RGB")
        return all(max(im.getpixel((x, y))) < 30 for x, y in ((316, 100), (316, 200), (318, 236)))


def home():
    """does the calculator show its home screen? (with EVOKER in memory no record may be sent)"""
    from a84update import Calculator
    return Calculator().state() == "home"


def count(vfs):
    if vfs is None:
        return "encrypted files (not looked inside)"
    return "%d files" % sum(1 for p in walk(vfs) if vfs.isfile(p))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", default="backup", choices=("backup", "verify", "files", "restore", "after-clear"))
    ap.add_argument("dir", nargs="?", type=Path)
    ap.add_argument("--drop-snapshots", action="store_true", help="restore although snapshots on the calculator go, which are not in a backup")
    a = ap.parse_args(argv)
    import evo_usb as evo
    import a84native
    if a.action != "backup" and a.dir is None:
        ap.error(a.action + " needs the backup's folder")
    if a.action != "backup":
        raw, vfs = check(evo, a.dir)            # never send a backup that cannot be read
        if a.action == "files" and not sealed(raw):
            sys.exit("not encrypted: they are in " + str(a.dir / "files"))
        if sealed(raw):
            vfs = ask(evo, raw, a.action == "files")
        if a.action == "files":
            if vfs is None:
                return 1
            (a.dir / "files").mkdir(mode=0o700)
            write_files(vfs, a.dir / "files")
            print(count(vfs) + " in " + str(a.dir / "files") + ", no longer encrypted there: delete that folder when you are done")
            return 0
        print("backup is readable: " + count(vfs) + " in " + str(len(raw)) + " lists")
        if a.action == "verify":
            return 0
    if running():
        sys.exit("Arch84 is open: type `exit` there first, or what is not saved yet would be lost")
    from usblock import usb_lock
    now = HOME / datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S")
    dest = a.dir if a.action == "backup" and a.dir else now
    with usb_lock(timeout=60):
        print("reading the calculator (some minutes)..." if a.action == "restore" else "reading the calculator (a minute or two)...", flush=True)
        cur = fetch(evo) if a.action != "after-clear" else None
        flash = a.action != "backup" and a84native.native(evo)
        if a.action == "after-clear" and (get(evo, "A84") is not None or a84native.there(evo)):
            sys.exit("there is a save on the calculator: use `restore`, which backs it up first")
        if cur is None and a.action != "after-clear":
            sys.exit("no Arch84 save on the calculator (after a RAM clear: use after-clear DIR)")
        if flash and not home():
            sys.exit("restart the calculator first (reset button, or 2nd ON and ON): Arch84 in flash takes files only at the home screen")
        if flash and not a.drop_snapshots and a84native.newest(evo, "VIX", "ABCD") and not (cur and sealed(cur)):
            sys.exit("the snapshots on the calculator would go, and no backup has them: --drop-snapshots if that is all right")
        if cur is not None:
            got = save(evo, cur, dest)
            if sealed(cur):
                got = ask(evo, cur)
            print("backed up " + count(got) + " in " + str(len(cur)) + " lists to " + str(dest))
        if a.action != "backup":
            restore(evo, raw)
            if flash:
                print("restored and read back" + (". The files are not encrypted any more" if cur and sealed(cur) and not sealed(raw) else ""))
                return 0
            print("restored and read back. After a RAM clear also send the launcher:\n"
                  "  python3 deploy.py --archive-modules --bundle")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
