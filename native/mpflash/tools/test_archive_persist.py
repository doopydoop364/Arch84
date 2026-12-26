#!/usr/bin/env python3
"""
Host validation of the Arch84 flash-persistence RECORD LAYOUT and save/load
logic, against a mock of the firmware archive ROM calls.

WHY THIS EXISTS
---------------
Real persistence writes an archive variable on the calculator via the EVOKER
firmware trampolines fw_call_archive_{create,write,lookup,describe,retire}
(see rEVOluTIon/evoker/sdk/persistence.S, persist_copy_ram_to_archive). The one
part of that design that cannot be exercised in the MicroPython emulator is the
byte layout of the on-flash record, because the emulator has no firmware ROM.

This harness mocks those ROM calls against an in-memory "flash" buffer so the
PC-side save/load logic (the logic the C storage backend + ArchiveStorage will
use) can be proven self-consistent and round-tripping, WITHOUT a device. It
pins down exactly the create/write/lookup/describe contract taken from the SDK.

CONTRACT (verified against persistence.S lines 204-246, 2026-12-26)
-------------------------------------------------------------------
archive_create(cls, name, nbytes, totalLen=L, innerOff=P=8, allowGC=1, info=0)
    allocates a record of (innerOff + totalLen) = (8 + L) bytes. L is the INNER
    body length only (NOT including the 8-byte prefix); the prefix is accounted
    for by innerOff=8.
archive_write(cls, name, nbytes, offset, src, length)
    copies `length` bytes of src into the record at `offset`; must not write
    past the allocated (8 + L) size.
Record on flash = [8-byte prefix][L-byte inner body].
    prefix = 01 00 00 00 01 <class> 00 00   (byte[5] = module class, here 0x11)
archive_lookup(cls, name, nbytes) -> handle (truthy) or 0.
archive_describe(handle) -> (base, size). ** THE ONE ROM UNKNOWN **: does `base`
    point at the prefix (record start, offset 0) or at the inner body (offset 8)?
    Modelled below as DESCRIBE_RETURNS_BODY; load() is written to work for either
    convention so the on-device check is just flipping this flag once.
"""

PREFIX_LEN = 8
INNER_OFF = 8            # P passed to archive_create
ARFS_CLASS = 0x11       # legacy module class used for the read path in loader.c
ARFS_NAME = b"arfs"     # opaque key here; on device it is a 4-char token name

# Flip this once on-device describe behaviour is confirmed. Load works either way.
DESCRIBE_RETURNS_BODY = False   # False: base = record start (prefix). True: base = body.


class MockArchiveRom:
    """In-memory stand-in for the EVOKER firmware archive ROM."""

    def __init__(self):
        self.flash = bytearray()                 # the "flash" store
        self.vars = {}                           # (cls, name) -> dict(base, alloc, used)

    # fw_call_archive_create
    def create(self, cls, name, total_len, inner_off=INNER_OFF, allow_gc=1, info=0):
        alloc = inner_off + total_len
        base = len(self.flash)
        self.flash += bytearray(alloc)           # append (GC/defrag not modelled)
        self.vars[(cls, name)] = {"base": base, "alloc": alloc, "used": 0}
        return 1                                 # ok

    # fw_call_archive_write
    def write(self, cls, name, offset, src, length):
        v = self.vars.get((cls, name))
        if v is None:
            raise AssertionError("write to nonexistent var")
        if offset + length > v["alloc"]:
            return -1                            # ROM would reject / overrun guard
        self.flash[v["base"] + offset: v["base"] + offset + length] = src[:length]
        v["used"] = max(v["used"], offset + length)
        return 0

    # fw_call_archive_lookup
    def lookup(self, cls, name):
        return (cls, name) if (cls, name) in self.vars else 0

    # fw_call_archive_describe
    def describe(self, handle):
        v = self.vars[handle]
        if DESCRIBE_RETURNS_BODY:
            return (v["base"] + INNER_OFF, v["alloc"] - INNER_OFF)
        return (v["base"], v["alloc"])

    # fw_call_archive_retire
    def retire(self, cls, name):
        self.vars.pop((cls, name), None)
        return 0

    def read(self, addr, length):
        return bytes(self.flash[addr: addr + length])


def arfs_prefix(cls):
    p = bytearray([0x01, 0x00, 0x00, 0x00, 0x01, 0x00, 0x00, 0x00])
    p[5] = cls
    return bytes(p)


def save(rom, blob):
    """persist_copy_ram_to_archive pattern: retire, create(L), write prefix, write body."""
    L = len(blob)
    rom.retire(ARFS_CLASS, ARFS_NAME)
    assert rom.create(ARFS_CLASS, ARFS_NAME, L, INNER_OFF, 1, 0) == 1
    assert rom.write(ARFS_CLASS, ARFS_NAME, 0, arfs_prefix(ARFS_CLASS), PREFIX_LEN) == 0
    assert rom.write(ARFS_CLASS, ARFS_NAME, INNER_OFF, blob, L) == 0
    return L


def load(rom):
    """lookup -> describe -> read back the inner body. None if absent."""
    h = rom.lookup(ARFS_CLASS, ARFS_NAME)
    if not h:
        return None
    base, size = rom.describe(h)
    if DESCRIBE_RETURNS_BODY:
        body_addr, body_len = base, size
    else:
        # base points at prefix; verify it, then the body follows at +8
        pfx = rom.read(base, PREFIX_LEN)
        assert pfx == arfs_prefix(ARFS_CLASS), f"bad prefix {pfx.hex()}"
        body_addr, body_len = base + INNER_OFF, size - INNER_OFF
    return rom.read(body_addr, body_len)


def main():
    fails = []

    def check(name, cond):
        print(f"  [{'OK ' if cond else 'FAIL'}] {name}")
        if not cond:
            fails.append(name)

    print(">> archive-persistence record-layout harness")
    print(f"   DESCRIBE_RETURNS_BODY={DESCRIBE_RETURNS_BODY}")

    # 1. empty load
    rom = MockArchiveRom()
    check("empty load returns None", load(rom) is None)

    # 2. round-trip a representative fs blob
    blob = b"ARCH84FS\x01" + bytes(range(256)) * 3 + b"/home/evo/.ashrc\x00end"
    L = save(rom, blob)
    got = load(rom)
    check("round-trip body equals saved blob", got == blob)
    check("record = 8 + L bytes allocated",
          rom.vars[(ARFS_CLASS, ARFS_NAME)]["alloc"] == PREFIX_LEN + L)

    # 3. oversize write is rejected (would overrun 8+L)
    rom2 = MockArchiveRom()
    rom2.create(ARFS_CLASS, ARFS_NAME, 16, INNER_OFF, 1, 0)   # room for 8+16
    rom2.write(ARFS_CLASS, ARFS_NAME, 0, arfs_prefix(ARFS_CLASS), PREFIX_LEN)
    rc_ok = rom2.write(ARFS_CLASS, ARFS_NAME, INNER_OFF, bytes(16), 16)    # exact fit
    rc_over = rom2.write(ARFS_CLASS, ARFS_NAME, INNER_OFF, bytes(17), 17)  # 1 over
    check("exact-fit body write accepted", rc_ok == 0)
    check("oversize body write rejected", rc_over == -1)

    # 4. two "boots" on the same flash: overwrite then reload survives
    b1 = b"first-boot-fs-state"
    b2 = b"second-boot-fs-state-which-is-longer-than-the-first"
    rom3 = MockArchiveRom()
    save(rom3, b1)
    check("boot1 persisted", load(rom3) == b1)
    save(rom3, b2)                                  # retire+recreate (new size)
    check("boot2 overwrote and persisted", load(rom3) == b2)
    check("old value not leaking through", load(rom3) != b1)

    print(f">> VERDICT: {'PASS' if not fails else 'FAIL: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
