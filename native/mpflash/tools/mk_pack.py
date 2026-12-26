#!/usr/bin/env python3
"""Build a read-only .mpy pack (one flash var, memory-mapped / XIP).

Layout (little-endian), matching ports/minimal/pack.c:
    u32 magic  'APK1' (0x314B5041)
    u32 count
    count x { u32 name_off, u32 name_len, u32 data_off, u32 data_len }
             (offsets from pack base)
    name bytes ...  (4-aligned tail)
    .mpy blobs ...  (each 4-aligned)

Usage:  mk_pack.py out.bin  boot.mpy=path/to/boot.mpy  A84FS.mpy=path/...
The key (left of '=') is the exact filename the importer looks up: "<module>.mpy".
"""
import sys, struct

def main(argv):
    out = argv[1]
    entries = []  # (name_bytes, data_bytes)
    for a in argv[2:]:
        name, path = a.split("=", 1)
        with open(path, "rb") as f:
            entries.append((name.encode(), f.read()))
    count = len(entries)

    index_end = 8 + count * 16
    # names region
    names = bytearray()
    name_meta = []
    for name, _ in entries:
        name_meta.append((index_end + len(names), len(name)))
        names += name
    while (index_end + len(names)) % 4:
        names += b"\x00"
    # data region
    data = bytearray()
    data_meta = []
    data_start = index_end + len(names)
    for _, blob in entries:
        data_meta.append((data_start + len(data), len(blob)))
        data += blob
        while len(data) % 4:
            data += b"\x00"

    header = b"APK1" + struct.pack("<I", count)
    index = b"".join(
        struct.pack("<IIII", name_meta[i][0], name_meta[i][1],
                    data_meta[i][0], data_meta[i][1])
        for i in range(count))
    out_bytes = header + index + bytes(names) + bytes(data)
    with open(out, "wb") as f:
        f.write(out_bytes)
    print("pack:", out, len(out_bytes), "bytes,", count, "modules")
    for (name, _), dm in zip(entries, data_meta):
        print("   %-16s off=%-6d len=%d" % (name.decode(), dm[0], dm[1]))

if __name__ == "__main__":
    main(sys.argv)
