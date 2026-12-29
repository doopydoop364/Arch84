# emu/ - MicroPython emulation harness (NOT the calculator)

**This is the older build, in TI's Python App.** For the native one use a whole emulated calculator, `tools/evoemu.sh` (`native/mpflash/README.md`).

Runs that build as it is shipped (the bundled build, see `tools/bundle.py`; `--separate` for single modules)
under a **32-bit MicroPython 1.13 unix port**, the version the calculator reports, with a
device-sized heap (`-X heapsize=139000`, `emu.HEAP`) and shims for `ti_system` / `ti_draw`
(scripted keys, 100-element lists, flaky big ints, draw-call counters).

Fidelity: same bytecode VM, GC, 32-bit object sizes and compile-time memory
behaviour as MicroPython. Calibrated with `free` on the calculator (2026-12-23,
five packages installed): it matches a heap of about 139,000-139,400. Python
gets the RAM that is left, and installed packages are lists in RAM, so with no
packages the heap is about 159,000 and with more it is smaller. NOT modelled: the eZ80/ARM
CPU, real clock speed (host timings are relative only), firmware heap
fragmentation, real `ti_system`. Timings from this harness are host timings.

Build (needs gcc-multilib): fetch micropython-1.13, apply `micropython-1.13-qstr.patch`, then in ports/unix:
`make CWARN="-Wall -Wno-error" COPT=-O0 CFLAGS_EXTRA="-DMICROPY_NLR_SETJMP=1 -DMICROPY_GCREGS_SETJMP=1" MICROPY_FORCE_32BIT=1 MICROPY_PY_FFI=0 MICROPY_PY_BTREE=0 MICROPY_SSL_AXTLS=0 MICROPY_SSL_MBEDTLS=0 MICROPY_PY_USSL=0`
Install it as `~/.local/share/arch84/micropython-1.13`, or `export A84_MICROPYTHON=<path>`.

The patch fixes a use-after-free in MicroPython 1.13 itself: when the table of interned names is full and there is no
memory for a bigger one, `qstr_last_chunk` can keep pointing at a chunk that nothing else references, the next GC
frees it, and later names are written into freed memory. Unpatched, one random session crashed the interpreter 4
times out of 4; patched, 0 of 4 (0 of 44 overall). The calculator reports 1.13 too, so it may have this bug: another
reason not to run out of memory there.

`run_all.py` runs independent checks side by side. The low-memory key test uses a 110,000 B heap: at 103,000 B, the
figure used with MicroPython 1.20, neither this build nor the one before it can boot under 1.13.
