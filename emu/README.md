# emu/ - MicroPython emulation harness (NOT the calculator)

Runs Arch84 as it is shipped (the bundled build, see `tools/bundle.py`; `--separate` for single modules)
under a **32-bit MicroPython 1.13 unix port**, the version the calculator reports, with a
device-sized heap (`-X heapsize=156880`) and shims for `ti_system` / `ti_draw`
(scripted keys, 100-element lists, flaky big ints, draw-call counters).

Fidelity: same bytecode VM, GC, 32-bit object sizes and compile-time memory
behaviour as MicroPython; calibrated so free heap after boot (~49 KB) matches
the device figure in ARCH84_DEVLOG.md (~48.5-50 KB). NOT modelled: the eZ80/ARM
CPU, real clock speed (host timings are relative only), firmware heap
fragmentation, real `ti_system`. Timings from this harness are host timings.

Build (needs gcc-multilib): fetch micropython-1.13, then in ports/unix build 32-bit (`MICROPY_FORCE_32BIT=1`) with
`-DMICROPY_NLR_SETJMP=1` and **without optimisation** (`-O0`): with GCC 16 the optimised build crashes (SIGSEGV)
in some sessions that the `-O0` build runs correctly. Install it as `~/.local/share/arch84/micropython-1.13`, or
`export A84_MICROPYTHON=<path>`.

`run_all.py` runs independent checks side by side. The low-memory key test uses a 110,000 B heap: at 103,000 B, the
figure used with MicroPython 1.20, neither this build nor the one before it can boot under 1.13.
