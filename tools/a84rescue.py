"""RESTOR84: the files of Arch84 as a program in the calculator's Archive, which a RAM clear does not touch.

Python on the calculator cannot read archived lists, but it can run archived programs. The bridge sends this one after
each backup (a84update.Calculator.save_files). After "RAM Cleared", without a computer: run RESTOR84, then ARC84BAK."""
NAME = "RESTOR84"
MARK = "# Arch84: your files of "
MAX = 45000         # characters: 48,000 still ran in 136,000 bytes of memory, 52,000 did not (the Python app has 140,000)
PER = 7             # characters for a number: 42 bits, the lists hold 40

HEAD = MARK + '''%s
# After "RAM Cleared": run this, then ARC84BAK.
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
    print("Arch84 files of")
    print("%s")
    m = get("A84")
    if len(m) == 6 and m[0] == 8484:
        print("There are files already.")
        print("Replace ALL of them?")
        if input("yes or no: ").strip() != "yes":
            return
    print("Restoring, %d lists...")
    T.store_list("A84", [0.5])
'''
TAIL = '''    if bad:
        print("Not restored. Free some")
        print("memory and run it again.")
    else:
        print("Done. Now run ARC84BAK")


go()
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


def program(lists, date):
    """{name: numbers}, date -> the text of RESTOR84"""
    from A84ST import META_NAME
    names = sorted(n for n in lists if n != META_NAME) + [META_NAME]        # the one that makes the others live is last
    t = HEAD % (date, date, len(names)) + "".join('    put("%s", "%s")\n' % (n, text(lists[n])) for n in names) + TAIL
    if len(t) > MAX:
        raise ValueError("%d KB of files: too much for %s" % (len(t) // 1000, NAME))
    return t
