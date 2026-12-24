#!/usr/bin/env python3
"""Send Arch84 to the calculator.

  python3 deploy.py             RAM copies (these run) + Archive backups (<name>BAK)
  python3 deploy.py --no-bak    RAM copies only
  python3 deploy.py --bak-only  Archive backups only
  python3 deploy.py --dry-run   show what would be sent
  python3 deploy.py --archive-modules --bundle   also merge the boot modules into a few programs
                                (tools/bundle.py) and send the launcher that loads those: faster boot
  python3 deploy.py --archive-modules   modules go to the Archive, only the launcher to RAM
  python3 deploy.py --archive-modules --no-bak --only A84CG   one module only (one that is merged with
                                others, see tools/bundle.py, also needs --bundle, or --separate if bundles are not used)

--archive-modules: the Python heap is sized from the calculator's FREE RAM
(measured: heap ~ 0.31 x free RAM), so 45 programs in RAM leave an 82 KB heap
and the launcher cannot even compile its modules. Modules can be IMPORTED from
the Archive (only running one directly needs RAM), so only ARCH84 stays in RAM.
It also means a RAM clear only costs the 1.5 KB launcher.

Backups live in the calculator's Archive, so they survive a RAM clear. Each
backup is a complete second system: its imports are renamed (A84FS ->
A84FSBAK, ...) so ARC84BAK runs on its own once the *BAK programs are
unarchived to RAM. (ARCH84BAK would be 9 characters; names allow 8.)

Everything in the Archive is read first and only rewritten when it differs, to
spare flash; what was sent is read back.
evo_usb.py is used as a library and is not modified.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]

MODULES = ["A84FS", "A84V1", "A84CZ", "A84CY", "A84CM", "A84CV", "A84ST", "A84SW", "A84BL", "A84BM", "A84PE", "A84PW", "A84P1", "A84LE", "A84KN", "A84NM", "A84UI", "A84GX", "A84PT", "A84MS", "A84CD", "A84CE", "A84CG", "A84NF", "A84NS", "A84NT", "A84NC", "A84UN", "A84CP", "A84C2", "A84FD", "A84AK", "A84AT", "A84AV", "A84AW", "A84AO", "A84AU", "A84AG", "A84BC", "A84BX", "A84SY", "A84JR", "A84US", "A84XS", "A84XD", "A84UA", "A84C3", "A84SO", "A84C4", "A84C5", "A84C6", "A84C7", "A84C8", "A84C9", "A84CA", "A84CB", "A84MN", "A84M1", "A84M2", "A84M3", "A84PF", "A84ED", "A84EV", "A84PM", "A84PS", "A84PQ", "A84PD", "A84PI", "A84PR", "A84TR", "A84VM", "A84PB", "A84PV", "A84PG", "A84PL", "A84PX", "A84PK", "A84PU", "A84PC", "A84PN", "A84YS", "A84IN", "A84AI", "A84AR", "A84AE", "A84AX", "A84FK", "A84BT", "A84BO", "A84EN", "A84EX", "A84SX", "A84SM", "A84SV", "A84SG", "A84SL", "A84SR", "A84SB", "A84SP", "A84PY", "A84RM", "A84RE", "A84CS", "A84GP", "A84LS", "A84GO", "A84MD", "A84MO", "A84LN", "A84TK",
           "A84SH", "A84T1", "A84T2", "A84T3", "A84T4", "A84TX", "A84TS"]
LAUNCHER = "ARCH84"
BAK_LAUNCHER = "ARC84BAK"
HEADER = "# BACKUP COPY made by deploy.py; imports point at the *BAK modules\n"


def bak_name(name):
    if name == LAUNCHER:
        return BAK_LAUNCHER
    return name + "BAK"


def bak_source(text):
    pat = re.compile(r"\b(" + "|".join(MODULES) + r")\b")
    return HEADER + pat.sub(lambda m: m.group(1) + "BAK", text)


def read_program(e, bn):
    # a program's raw bytes, asked for by its exact name (listing the calculator's files can
    # freeze it), or None when it is not there
    item = {"type": 15, "tokName": e.token_encode_name(bn), "name": bn}
    try:
        return e._get_request("hh01/get/hh01/xfr/" + e.variable_resource_name(item))
    except RuntimeError as x:
        if "NF (" in str(x):            # NOTFOUND; anything else is a real error
            return None
        raise


def put_archived(e, n, text):
    # the calculator may stop to defragment its Archive (about a minute, after an uninstall for example): wait, then go on
    from a84update import Calculator
    return Calculator.patient(put_archived_once, e, n, text)


def put_archived_once(e, n, text):
    # -> True when it had to be sent. Rewriting everything each time wears the flash and in the end
    # makes the calculator stop to defragment its Archive. What was sent is read back.
    want = text.encode()
    if want in (read_program(e, n) or b""):
        return False
    p = e.build_payload(n, text)
    e._put_var_file_to_target(n, p + e.evo_checksum(p).to_bytes(2, "big"), archive=True)
    if want not in (read_program(e, n) or b""):
        sys.exit(n + " did not read back correctly: send it again")
    return True


OPTIONS = ("--no-bak", "--bak-only", "--dry-run", "--archive-modules", "--bundle", "--separate", "--only")


def check_options(argv):
    # before the calculator is touched: `deploy.py --help` once sent 70 programs to its RAM
    if "-h" in argv or "--help" in argv:
        print(__doc__)
        sys.exit(0)
    for i, a in enumerate(argv):
        if a not in OPTIONS and not (i and argv[i - 1] == "--only"):
            sys.exit("unknown option " + a + ", nothing was sent (see deploy.py --help)")


def main(argv):
    check_options(argv)
    # one USB conversation at a time: the network bridge (tools/a84bridge.py) polls the same link
    sys.path.insert(0, os.path.join(HERE, "tools"))
    from usblock import usb_lock
    with usb_lock(timeout=600):
        return _main(argv)


def _main(argv):
    check_options(argv)
    no_bak = "--no-bak" in argv
    bak_only = "--bak-only" in argv
    dry = "--dry-run" in argv
    arch_mods = "--archive-modules" in argv
    bundle = []
    if "--bundle" in argv and not bak_only:
        if not arch_mods:
            sys.exit("--bundle needs --archive-modules (bundles in RAM would shrink the Python heap)")
        import bundle as b
        bundle = b.build()      # merges and checks everything before anything is sent
    names = MODULES + [LAUNCHER]
    if "--only" in argv:
        i = argv.index("--only")
        if i + 1 >= len(argv):
            sys.exit("--only requires a program name")
        selected = argv[i + 1].split(",")
        if not selected or len(set(selected)) != len(selected) or any(n not in names for n in selected):
            sys.exit("--only requires distinct known program names")
        names = selected
        import bundle as b
        if bundle:              # the merged programs these are part of, and what loads them
            part = {p for mods, progs in b.GROUPS for p in progs if set(mods) & set(names)}
            boot = {prog for prog, label, mods in b.BUNDLES if set(mods) & set(names)}
            bundle = [x for x in bundle if x[0] in set(names) | part | boot]
        held = [n + " (in " + prog + ")" for prog, label, mods in b.BUNDLES + tuple(
            (progs[0], "", mods) for mods, progs in b.GROUPS) for n in mods if n in names]
        if held and not bundle and "--separate" not in argv:
            sys.exit("a bundled calculator would keep running its old copy of " + ", ".join(held)
                     + ": add --bundle, or --separate if it boots without bundles")
    for n in names:
        if not os.path.isfile(os.path.join(HERE, n + ".py")):
            sys.exit("missing source: " + n + ".py")
    if dry:
        for n in names if not (bundle and no_bak) else ():
            where = "RAM  "
            if arch_mods and n != LAUNCHER:
                where = "ARC* "
            print((where if not bak_only else "-    ") + n + "  ->  "
                  + ("-" if no_bak else "ARC  " + bak_name(n)))
        for n, text in bundle:
            print(("RAM   " if n == LAUNCHER else "ARC*  ") + n + "  (%d B)" % len(text))
        return
    import evo_usb as e
    for n in names:
        if not e.is_valid_evo_python_name(bak_name(n)):
            sys.exit("invalid backup name: " + bak_name(n))
    for n in names:
        path = os.path.join(HERE, n + ".py")
        if not bak_only:
            if bundle:
                pass
            elif arch_mods and n != LAUNCHER:
                with open(path) as f:
                    put_archived(e, n, f.read())
            else:
                e.send_file(path, n)
        if no_bak:
            continue
        with open(path) as f:
            text = bak_source(f.read())
        sent = put_archived(e, bak_name(n), text)
        print("backup " + bak_name(n) + (" sent, read back ok" if sent else " up to date"))
    count = 0
    for n, text in bundle:      # the launcher is last: it never points at bundles not sent yet
        if n != LAUNCHER:
            count += put_archived(e, n, text)
        else:
            p = e.build_payload(n, text)
            e._put_var_file_to_target(n, p + e.evo_checksum(p).to_bytes(2, "big"), archive=False)
    if bundle:
        print("%d of %d programs had changed" % (count, len(bundle)))


if __name__ == "__main__":
    main(sys.argv[1:])
