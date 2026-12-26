#!/usr/bin/env python3
"""Verify the split-XIP two-bias relocation scheme on the linked interpreter .so.

Parses the ELF's PT_LOAD segments and R_ARM_RELATIVE relocations, then checks that
every relocation's stored value (a link-time VA) falls cleanly inside either the
executable (flash/XIP) segment or the writable (RAM) segment. If so, a loader can
apply the correct per-entry bias: flash_base for code/rodata pointers, ram_base for
data pointers. Run with: python3 -I tools/verify_split.py image/libmp_hidden.so
"""
import sys, subprocess, struct, re

so = sys.argv[1]
DK = "/opt/devkitpro/devkitARM/bin/arm-none-eabi-"

def run(*a):
    return subprocess.run([DK+"readelf", *a, so], capture_output=True, text=True).stdout

# --- parse PT_LOAD segments (vaddr, off, filesz, memsz, flags) ---
segs = []
for ln in run("-lW").splitlines():
    m = re.match(r"\s*LOAD\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+0x[0-9a-f]+\s+0x([0-9a-f]+)\s+0x([0-9a-f]+)\s+([RWE ]+)", ln)
    if m:
        off, va, fsz, msz, fl = int(m[1],16), int(m[2],16), int(m[3],16), int(m[4],16), m[5]
        segs.append(dict(off=off, va=va, filesz=fsz, memsz=msz, fl=fl.replace(" ","")))
flash = next(s for s in segs if "E" in s["fl"])
ram   = next(s for s in segs if "W" in s["fl"] and "E" not in s["fl"])
print(f"FLASH seg: va 0x{flash['va']:x}..0x{flash['va']+flash['memsz']:x}  (XIP, {flash['memsz']} B)")
print(f"RAM   seg: va 0x{ram['va']:x}..0x{ram['va']+ram['memsz']:x}  (copied+relocated, {ram['memsz']} B)")
boundary = ram["va"]

data = open(so, "rb").read()
def va_to_fileoff(va):
    for s in segs:
        if s["va"] <= va < s["va"]+s["filesz"]:
            return s["off"] + (va - s["va"])
    return None

# --- parse relocations ---
rel = run("-r")
relative, globdat, abs32, other = [], 0, 0, 0
for ln in rel.splitlines():
    m = re.match(r"\s*([0-9a-f]+)\s+[0-9a-f]+\s+(R_ARM_\w+)", ln)
    if not m: continue
    off, typ = int(m[1],16), m[2]
    if typ == "R_ARM_RELATIVE": relative.append(off)
    elif typ == "R_ARM_GLOB_DAT": globdat += 1
    elif typ == "R_ARM_ABS32": abs32 += 1
    else: other += 1

# --- classify each RELATIVE by its stored value ---
flash_ptr = ram_ptr = bad = 0
examples = []
for off in relative:
    fo = va_to_fileoff(off)
    if fo is None: bad += 1; continue
    v = struct.unpack_from("<I", data, fo)[0]
    if flash["va"] <= v < flash["va"]+flash["memsz"]:
        flash_ptr += 1
        if len(examples) < 2: examples.append((off, v, "FLASH"))
    elif ram["va"] <= v < ram["va"]+ram["memsz"]:
        ram_ptr += 1
    else:
        bad += 1
        if len(examples) < 6: examples.append((off, v, "UNCLASSIFIED"))

print(f"\nR_ARM_RELATIVE: {len(relative)}  (GLOB_DAT {globdat}, ABS32 {abs32}, other {other})")
print(f"  -> point into FLASH (code/rodata): {flash_ptr}")
print(f"  -> point into RAM   (data/got):    {ram_ptr}")
print(f"  -> UNCLASSIFIABLE (out of range):  {bad}")
for off,v,where in examples:
    print(f"     reloc@0x{off:x}: stored 0x{v:08x} -> {where}")
print("\nVERDICT:", "CLEAN — two-bias split is sound; loader can relocate by range."
      if bad==0 else f"PROBLEM — {bad} relocs don't fall in either segment.")
