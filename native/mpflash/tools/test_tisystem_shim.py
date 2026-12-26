#!/usr/bin/env python3
"""
Host proof of the ti_system shim's core logic for Arch84 flash persistence.

Design (see NATIVE_PLAN 2026-12-26 UPDATE 2): persistence = a `ti_system` module in
the MicroPython port exposing store_list(name, elems) / recall_list(name), backed by
the flash archive, so Arch84's existing ListStore (A84ST) persists UNCHANGED.

The ONE piece of genuinely new logic in that shim is serializing a TI list to archive
bytes and back, BIT-EXACTLY. Arch84 lists are lists of up to 100 floats, each of the
form v + 0.5 where v is an integer < 2^40 (A84ST.pack5 packs 5 bytes into a double
mantissa; the meta list holds small ints + 0.5). So the shim stores each element as a
5-byte big-endian v; recall rebuilds v + 0.5. Exact because v is an exact integer and
+0.5 is exact in IEEE-754 double (the same invariant pack5/unpack5 already rely on).

This test drives the REAL A84ST.Writer to produce REAL block + meta lists, then proves
    list -> shim bytes -> list  is identical, and an end-to-end
    save -> serialize -> archive(reboot) -> recall -> deserialize -> ListStore.read()
    reconstructs the original byte stream.
No device, no firmware: the archive ROM is the proven mock from test_archive_persist.
"""
import sys
sys.path.insert(0, "/home/iuselinuxbtw/evo_usb_py")

from A84ST import ListStore, MemStorage, STORE_MAGIC   # real Arch84 storage

ELEM_BYTES = 5
V_MAX = 1 << 40


# ---- the shim's serialize / deserialize (what store_list/recall_list will do) ----

def list_to_bytes(elems):
    """A TI list of (v+0.5) floats -> archive-var body. 1-byte count + 5-byte v each."""
    if len(elems) > 100:
        raise ValueError("List length > 100.")
    out = bytearray([len(elems)])
    for x in elems:
        v = int(x)                       # x = v + 0.5  ->  int() truncates to v
        if v < 0 or v >= V_MAX:
            raise ValueError("element out of 40-bit range")
        out += bytes(((v >> 32) & 255, (v >> 24) & 255, (v >> 16) & 255,
                      (v >> 8) & 255, v & 255))
    return bytes(out)


def bytes_to_list(body):
    """Inverse of list_to_bytes -> the exact original list of (v+0.5) floats."""
    n = body[0]
    out = []
    p = 1
    for _ in range(n):
        v = ((body[p] << 32) | (body[p + 1] << 24) | (body[p + 2] << 16)
             | (body[p + 3] << 8) | body[p + 4])
        out.append(v + 0.5)
        p += ELEM_BYTES
    return out


# ---- archive-backed store_list/recall_list, surviving "reboot" ----

class FlashArchiveShim:
    """Models the port's ti_system shim: store_list/recall_list over flash archive
    vars. The `arch` dict is the flash and survives a reboot (new shim, same arch)."""

    def __init__(self, arch):
        self.arch = arch                 # name -> body bytes (persists)

    def store_list(self, name, elems):
        self.arch[name] = list_to_bytes(elems)      # archive create+write (proven layout)

    def recall_list(self, name):
        if name not in self.arch:
            raise KeyError(name)         # missing -> ListStore._recall treats as absent
        return bytes_to_list(self.arch[name])


def make_store(arch):
    """Exactly what A84ST.make_storage() does when ti_system is present."""
    shim = FlashArchiveShim(arch)
    return ListStore(shim.store_list, shim.recall_list, "ti-lists")


def main():
    fails = []

    def check(name, cond):
        print(f"  [{'OK ' if cond else 'FAIL'}] {name}")
        if not cond:
            fails.append(name)

    print(">> ti_system shim serialization proof (real A84ST data)")

    # --- produce REAL storage lists via the real Writer, into MemStorage ---
    payloads = [
        b"",
        b"hello flash persistence\n",
        bytes(range(256)) * 20 + b"/etc/profile\x00trailing",
        ("line %d\n" % 0).encode() * 400,
    ]
    for pi, payload in enumerate(payloads):
        ms = MemStorage()
        w = ms.writer()
        w.feed(payload)
        w.finish()
        list(w.readback())          # real verify pass (raises on mismatch)
        w.commit()
        real_lists = ms.d           # {name: [v+0.5, ...]} -- real block + meta lists

        # 1. per-list serialize round-trip is BIT-EXACT
        exact = True
        for name, lst in real_lists.items():
            rt = bytes_to_list(list_to_bytes(lst))
            if rt != lst:            # float list equality: exact match required
                exact = False
        check(f"payload{pi}: every real list serializes bit-exact ({len(real_lists)} lists)", exact)

        # 2. end-to-end: save via shim store -> reboot -> recall -> read() reconstructs
        arch = {}                                   # the "flash"
        st = make_store(arch)
        w2 = st.writer()
        w2.feed(payload)
        w2.finish()
        list(w2.readback())
        w2.commit()
        # reboot: archive persists, brand-new store over the same flash
        st2 = make_store(arch)
        res = st2.read()
        if payload == b"" :
            # empty fs still writes one block + meta; read() returns (2, chunks)
            pass
        ver, chunks = res
        got = b"".join(chunks)
        check(f"payload{pi}: end-to-end reboot round-trip ({len(payload)} B, ver {ver})", got == payload)

    # 3. nothing saved -> read() is None (fresh flash)
    st = make_store({})
    check("fresh flash: read() returns None", st.read() is None)

    # 4. 40-bit boundary: max packable element survives
    vmax = V_MAX - 1
    check("max 40-bit element bit-exact", bytes_to_list(list_to_bytes([vmax + 0.5])) == [vmax + 0.5])

    print(f">> VERDICT: {'PASS' if not fails else 'FAIL: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
