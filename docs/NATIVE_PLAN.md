# Native Arch84 — plan (OS 7.1, EVOKER jailbreak)

The owner flashed the calculator to OS 7.1.0.4421 and installed the public
EVOKER jailbreak (github.com/Adamkadaban/rEVOluTIon) on their own device, which
lets us run native ARM (Thumb-2) code. This is the first real lever past Arch84's
two oldest walls: the tiny Python heap and the ~25-45 B/s typed-key USB bridge.

## The memory picture (measured / read, 2026-12-24)

- OS 7.1 gives tipython a **smaller heap than 7.0**: 124,544 total / ~21,000 free
  with twelve apps, against 142,272 / ~37,000 on 7.0 — 7.1 ships a bigger Python
  library. Every earlier heap figure is a 7.0 number.
- **The 124 KB is a per-app budget, not the device's RAM.** The Evo's SRAM is far
  larger — OS data cells alone span hundreds of KB (board/ locale/ app-dir cells
  from ~0x2009_0000 past 0x200D_0000). Most of it is reserved by the firmware.
- A native app's 124 KB (0x1F000 scratch = 64 KB image + 60 KB BSS/heap) is **not
  the same as tipython's 124 KB**: it is raw contiguous bytes, no GC, no
  fragmentation, no per-object header tax, and runs far faster. For buffers,
  indexes and math state that is worth several times the effective capacity.
- The native scratch and the Python heap are the **same physical RAM, time-shared**
  (EVOKER's resident and Arch84 cannot both be in memory): you cannot merge them
  into one larger pool for a single program.

## Open question that decides the architecture

How large a block will the 7.1 firmware allocator actually grant? EVOKER today
asks for only ~41 KB resident + the fixed 0x1F000 scratch. The allocator size is a
parameter of the published tooling (`evopack.make_alloc_payload(total_size)`). If
7.1 grants well beyond 124 KB, native engines can be big; if it caps near 124 KB,
the win is efficiency + speed, and we split Arch84's work across native helpers.
**Next step: probe the grant on-device (after a backup).**

## Roadmap

1. **Toolchain** — build `.ev2i` apps with Clang + ld.lld. DONE (`native/build.sh`).
2. **First app on-device** — `native/mem` (a memory + speed probe) installed and
   run from EVOKER, to prove the full native loop on 7.1 and show real numbers.
3. **Allocator grant probe** — find the largest block 7.1 hands out.
4. **First useful engine** — move one heavy, self-contained job native. Best
   candidates: compression, program search, the CAS math engine, networking.
5. **Python<->native hand-off** — let the Arch84 shell drive a native helper and
   exchange data (the research step; needs the device's own jailbreak primitive).

## Boundary

Use the published EVOKER SDK freely for homebrew on the owner's own device. Keep
exploit-primitive tooling (allocator probes and the like) local to this machine —
do not commit it to the public Arch84 repo.

## Progress — first native app on-device (2026-12-24)

Done: `native/mem` built with Clang, installed with `installer/install.py --app`
(archive slot evpp), and **run on the real Evo on OS 7.1**. On screen: a 50,000-byte
contiguous buffer touched (checksum shown) and a native benchmark — proof that
native code runs and holds raw contiguous RAM already larger than tipython's free
heap on 7.1 (~21 KB). The on-device path: Python app -> EVOSETUP (loads EVOKER,
`wrote=41416`) -> home grid, new row below HELP -> EVOKER -> MEM.

Next: step 3, probe how large a block the 7.1 allocator grants (the real RAM
ceiling), by building EVOSETUP with a larger `total_size` via the published
`evopack.make_alloc_payload` and reading back `base`/`wrote`.
