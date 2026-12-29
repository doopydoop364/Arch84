# Arch84 native apps

Native ARM (Thumb-2) apps for the TI-84 Evo, built on the published EVOKER SDK
(the rEVOluTIon jailbreak, which the owner has installed on their own device).
Native code runs outside the MicroPython heap: a contiguous region, no GC, no
fragmentation, no per-object tax, and far faster than tipython bytecode.

## Build

    EVOKER_SDK=~/Downloads/rEVOluTIon native/build.sh native/mem/mem.c

Needs an ARM compiler (`clang` with `ld.lld`, or `arm-none-eabi-gcc`). Output is
an `.ev2i` image; install one with the SDK's `installer/install.py --app`.

That is the format of EVOKER 1.2.1. EVOKER 2 needs an `.evapp` (`native/build2.sh` builds our loader so) and runs apps in place from the Archive.

## Why (the memory picture)

**Written on 2026-12-24.** Since then all of Arch84 runs natively (`mpflash/README.md`), and with EVOKER 2 an app gets all free RAM, about 400 KB, not 124.

The Evo's SRAM is far larger than any one program sees — OS data alone spans
hundreds of KB. tipython is handed roughly a 124 KB heap (less on OS 7.1), which
after objects, GC and fragmentation leaves ~20-45 KB usable. A native app gets
its own budget of raw contiguous bytes. The heavy, memory-hungry parts of Arch84
(CAS math, search, compression, the network bridge) are the ones to move native.

Apps here use the published SDK only. See `docs/NATIVE_PLAN.md` for the roadmap.
