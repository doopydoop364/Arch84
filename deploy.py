#!/usr/bin/env python3
"""Send Arch84 to the calculator.

  python3 deploy.py             everything to RAM
  python3 deploy.py --dry-run   show what would be sent
  python3 deploy.py --archive-modules --bundle   also merge the boot modules into a few programs
                                (tools/bundle.py) and send the launcher that loads those: faster boot
  python3 deploy.py --archive-modules   modules go to the Archive, only the launcher to RAM
  python3 deploy.py --archive-modules --only A84CG   one module only (one that is merged with
                                others, see tools/bundle.py, also needs --bundle, or --separate if bundles are not used)

--archive-modules: the Python heap is sized from the calculator's FREE RAM
(measured: heap ~ 0.31 x free RAM), so 45 programs in RAM leave an 82 KB heap
and the launcher cannot even compile its modules. Modules can be IMPORTED from
the Archive (only running one directly needs RAM), so only ARCH84 stays in RAM.
It also means a RAM clear only costs the 1.5 KB launcher.

A copy of the launcher goes to the Archive as ARC84BAK, so that Arch84 starts
without a computer after a RAM clear (docs/RAM_CLEAR.md). It uses the same
programs as ARCH84. (Until 2026-12-24 every program had a copy, <name>BAK: 118
more programs made every load slower, a start took 67 s instead of 46.)
--no-bak is from that time and does nothing.

Everything in the Archive is read first and only rewritten when it differs, to
spare flash; what was sent is read back.
evo_usb.py is used as a library and is not modified.
"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "tools")]

MODULES = ["A84FS", "A84V1", "A84CZ", "A84CY", "A84CM", "A84CV", "A84ST", "A84SW", "A84BL", "A84BM", "A84PE", "A84PW", "A84P1", "A84LE", "A84FZ", "A84KN", "A84NM", "A84UI", "A84GX", "A84PT", "A84MS", "A84CD", "A84CE", "A84CG", "A84NF", "A84NS", "A84NT", "A84NU", "A84IP", "A84NC", "A84SS", "A84UN", "A84CP", "A84C2", "A84FD", "A84AK", "A84AT", "A84AV", "A84AW", "A84AO", "A84AU", "A84AG", "A84BC", "A84ZA", "A84QA", "A84QB", "A84QC", "A84BX", "A84SY", "A84JR", "A84PJ", "A84D1", "A84TM", "A84D2", "A84E1", "A84E2", "A84EP", "A84US", "A84LO", "A84A0", "A84A2", "A84UA", "A84C3", "A84SO", "A84C4", "A84C5", "A84C6", "A84C7", "A84C8", "A84C9", "A84CA", "A84CB", "A84MN", "A84M1", "A84M2", "A84M3", "A84PF", "A84ED", "A84EV", "A84PM", "A84PS", "A84PQ", "A84PD", "A84PI", "A84PR", "A84TR", "A84VM", "A84PB", "A84PV", "A84PG", "A84PH", "A84PL", "A84PX", "A84PK", "A84PU", "A84SF", "A84TH", "A84SD", "A84SE", "A84PO", "A84IA", "A84SI", "A84PC", "A84PN", "A84YS", "A84IN", "A84AI", "A84AR", "A84AE", "A84AX", "A84FK", "A84BT", "A84BO", "A84EN", "A84EX", "A84SX", "A84SM", "A84SV", "A84SG", "A84SL", "A84SR", "A84SB", "A84SP", "A84A1", "A84RM", "A84RE", "A84CS", "A84GP", "A84LS", "A84GO", "A84MD", "A84MO", "A84LN", "A84TK",
           "A84SH", "A84T1", "A84T2", "A84T3", "A84T4", "A84TX", "A84TS", "A84QD"]
LAUNCHER = "ARCH84"
BAK_LAUNCHER = "ARC84BAK"
PAUSE = 0.05            # after each USB conversation, or the next one can empty the line of its last answer and time out


def read_program(e, bn):
    # a program's raw bytes, asked for by its exact name (listing the calculator's files can
    # freeze it), or None when it is not there
    item = {"type": 15, "tokName": e.token_encode_name(bn), "name": bn}
    try:
        raw = e._get_request("hh01/get/hh01/xfr/" + e.variable_resource_name(item))
        time.sleep(PAUSE)
        return raw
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
    time.sleep(PAUSE)
    if want not in (read_program(e, n) or b""):
        sys.exit(n + " did not read back correctly: send it again")
    return True


FROZEN = """The build for TI's Python App is frozen: this version is too large for its memory. The one that fits:
  git switch ti-python-app && python3 deploy.py --archive-modules --bundle
The native build (docs/UPDATES.md) goes on. --anyway sends this version all the same.
Nothing was sent."""
OPTIONS = ("--anyway", "--no-bak", "--dry-run", "--archive-modules", "--bundle", "--separate", "--only")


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
    dry = "--dry-run" in argv
    arch_mods = "--archive-modules" in argv
    bundle = []
    if "--bundle" in argv:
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
        for n in () if bundle else names:
            print(("ARC*  " if arch_mods and n != LAUNCHER else "RAM   ") + n)
        for n, text in bundle:
            print(("RAM   " if n == LAUNCHER else "ARC*  ") + n + "  (%d B)" % len(text))
        if LAUNCHER in names or bundle:
            print("ARC*  " + BAK_LAUNCHER + "  (a copy of " + LAUNCHER + ")")
        return
    import evo_usb as e
    todo = bundle
    if not todo:
        todo = []
        for n in names:
            with open(os.path.join(HERE, n + ".py")) as f:
                todo.append((n, f.read()))
    count = 0
    for n, text in todo:        # the launcher is last: it never points at programs not sent yet
        if n == LAUNCHER:
            put_archived(e, BAK_LAUNCHER, text)
        if n != LAUNCHER and arch_mods:
            count += put_archived(e, n, text)
        else:
            p = e.build_payload(n, text)
            e._put_var_file_to_target(n, p + e.evo_checksum(p).to_bytes(2, "big"), archive=False)
            time.sleep(PAUSE)
    if bundle:
        print("%d of %d programs had changed" % (count, len(bundle)))


if __name__ == "__main__":
    check_options(sys.argv[1:])
    if "--anyway" not in sys.argv and "--dry-run" not in sys.argv:
        sys.exit(FROZEN)
    main(sys.argv[1:])
