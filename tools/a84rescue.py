"""RESTOR84: the files of Arch84 as a program in the calculator's Archive, which a RAM clear does not touch.

Python on the calculator cannot read archived lists, but it can import archived programs (the File Manager does not show
them). The bridge sends these two after each backup (a84update.Calculator.save_files). After "RAM Cleared", without a
computer: Python App, SHELL, type  import RESTOR84 . It puts the files back and starts ARC84BAK.

RESTOR84 has the code and never changes, RESTOR8D the files: a running program keeps all its texts in memory (26 KB of
them), one that was imported can be dropped before Arch84 starts."""
NAME = "RESTOR84"
DATA = "RESTOR8D"
MARK = "# Arch84: "
MAX = 45000         # characters: 48,000 still ran in 136,000 bytes of memory, 52,000 did not (the Python app has 140,000)
PER = 7             # characters for a number: 42 bits, the lists hold 40

CODE = MARK + '''after "RAM Cleared": Python App, SHELL, import RESTOR84
import gc
import sys
try:
    import ti_sys as T
except ImportError:
    import ti_system as T
bad = []


def get(n):
    try:
        return [int(x) for x in T.recall_list(n)]
    except Exception:
        return []


def put(n, s):
    v = []
    for i in range(0, len(s), 7):
        h = l = 0
        for c in s[i:i + 4]:
            c = ord(c) - 35
            h = h * 64 + c - (c > 57)
        for c in s[i + 4:i + 7]:
            c = ord(c) - 35
            l = l * 64 + c - (c > 57)
        v.append(h * 262144.0 + l + 0.5)
    if bad:
        return
    try:
        T.store_list(n, v)
    except Exception as e:
        print(n, e)
    if get(n) != [int(x) for x in v]:
        bad.append(n)
        print(n + " was not stored")


def go():
    import RESTOR8D as D
    print("Arch84 files of")
    print(D.DATE)
    m = get("A84")
    m = len(m) == 6 and m[0] == 8484
    if m:
        print("There are files already.")
        print("Replace ALL of them?")
        if input("yes or no: ").strip() != "yes":
            return
    print("Restoring, %d lists..." % D.COUNT)
    T.store_list("A84", [0.5])
    while D.LISTS:
        put(*D.LISTS.pop())             # (each gone when it is written)
    if bad:
        print("Not restored. Free some")
        print("memory and run it again.")
    elif m:
        print("Done. Now run ARCH84")
    else:
        print("Done. Starting Arch84")
        print("takes some minutes.")
        return True


def scrub(n=8):
    # stale pointers in the unused part of the stack would keep what they point to
    a = b = c = d = e = f = g = h = 0
    if n:
        scrub(n - 1)
    return a + b + c + d + e + f + g + h


m = go()
sys.modules.pop("RESTOR8D", None)
sys.modules.pop("RESTOR84", None)       # (so that it can be imported again)
if m:
    scrub()
    gc.collect()
    import ARC84BAK
'''


def text(nums):
    out = ""
    for x in nums:
        x = int(x)              # (some come back from the calculator a hair below their .5: Arch84 rounds down too)
        if not 0 <= x < 1 << 40:
            raise ValueError("a number that Arch84 does not store")
        t = ""
        for i in range(PER):
            c = 35 + (x & 63)
            t = chr(c + (c > 91)) + t           # (no backslash)
            x >>= 6
        out += t
    return out


def programs(lists, date):
    """{name: numbers}, date -> [(program, its text)], the one to run last"""
    from A84ST import META_NAME
    names = sorted(n for n in lists if n != META_NAME) + [META_NAME]        # the one that makes the others live is last
    t = MARK + 'your files, for RESTOR84\nDATE = "%s"\nCOUNT = %d\nLISTS = []\n' % (date, len(names))
    t += "".join('LISTS.append(("%s", "%s"))\n' % (n, text(lists[n])) for n in reversed(names))    # (read from the end)
    if len(t) > MAX:
        raise ValueError("%d KB of files: too much for %s" % (len(t) // 1000, NAME))
    return [(DATA, t), (NAME, CODE)]
