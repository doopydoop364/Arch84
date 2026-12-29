# Native Arch84 — plan (OS 7.1, EVOKER jailbreak)

> **A research log: each part was true on its date, and later ones correct earlier ones. The "124 KB for each app" was a limit of EVOKER 1; EVOKER 2 gives an app all free RAM. How things are now: `native/mpflash/README.md`.**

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

## UPDATE 2026-12-25: patch route is a dead end; converter/native is the path

Measured on the real device today (see [[arch84-evoker-launch-limits]]):

- **No spare SRAM to claim.** EVOKER's ~41 KB resident *barely* stages, and only
  from a FRESH boot (from a used heap, EVOSETUP fails with MemoryError). There is
  no large pool of unused SRAM to redirect into a bigger tipython heap. tipython's
  ~21 KB free on 7.1 is small because the runtime+lib consume its region, not
  because of a tunable cap. => **"patch tipython's heap bigger" is not viable.**
- **Native already gets ~6x the RAM.** Native apps run in the whole Python-app RAM
  region as contiguous scratch (~124 KB, no GC) because EVOKER and tipython
  time-share RAM (Python is suspended while native runs). So the RAM win comes for
  free from running native, not from patching anything.
- **Therefore the owner's converter idea is the path:** convert/host Arch84 so it
  runs native (a Python->C transpiler for Arch84's own subset, or a hosted
  MicroPython), reusing the Python work, to get the contiguous ~124 KB.
- **Launch caveat:** reaching EVOKER's app grid needs a physical key press once
  EVOKER is resident (USB `[2nd][mode]` quit is intercepted; `[home]` isn't
  injectable). Arrow/enter work once on the grid. Worth solving for autonomy later.

## The strategy: convert, don't rewrite (decided 2026-12-25 with the owner)

The owner's point, and the right one: a native rewrite of Arch84 in C throws away
~265 KB of working Python across dozens of modules. Don't. There is also **no tool
that converts a program like Arch84 to standalone C**: Cython/Nuitka emit C that
still needs the CPython runtime bundled (impossible here, far too big); plain
transpilers only handle a tiny static subset, not Arch84's dynamic imports,
dict-dispatch, exceptions and `sys.modules` work.

**The "converter" that already works is MicroPython itself** — it is the C program
whose job is to run our Python, and tipython already runs all of Arch84. The only
problem is the OS hands tipython a tiny heap (~21 KB free on 7.1). So the plan that
reuses the work is:

> **Host our own MicroPython as a native EVOKER app and run the existing Arch84
> `.py` on it, with the native scratch region as its heap.** We write only the C
> shims that map `ti_system` / `ti_draw` onto the AppAPI (keyboard + screen); the
> Python is reused as-is.

Four paths, for the record:

| Path | Reuses the Python? | Image cost | Needs more RAM from the firmware? |
|---|---|---|---|
| Rewrite the shell in C | none | small | no |
| Host MicroPython, run existing Arch84 | ~all | **big (interpreter image >64 KB)** | yes |
| **Patch tipython's heap bigger** (owner's idea, 2026-12-25) | **everything, unchanged** | **zero (tipython is already on the calc)** | yes |
| Keep tipython + native helpers | most | small | no, but needs a Py↔native bridge |

**The owner's "just give tipython a bigger heap" idea is the most elegant if the RAM
exists.** tipython is the OS's own MicroPython — already on the calc, already runs
Arch84, costs no image space. When the Python app launches, the 7.1 firmware hands
MicroPython a GC heap (`gc_init(start, end)`). Enlarging it means finding where 7.1
sets that heap and patching it with the jailbreak's memory-write (EVOKER already
locates a `python_metadata` cell for 7.1 in `profiles.py`). Cost: deep RE of the OS
to find the heap config (fine to do), plus the write (exploit-primitive; owner
drives the public tool); risk: the extra RAM must come from SRAM the OS isn't using,
or the Python app crashes (reboot recovers). No MicroPython port, no shims, no
Arch84 changes at all.

**Why this makes the grant the key:** a MicroPython interpreter image is well over
the 64 KB default app image (the x86 unix build's code is ~500 KB; a stripped
Thumb-2 core is still ~100 KB+). So hosting it needs a **larger firmware grant** so
`app.ld` can give the image room *and* leave a real heap. The grant is not a
side-quest — it is the enabler for reusing all the Python. The gating unknown is
whether 7.1 will grant ~256-384 KB; that must be settled before building the port.
(The grant-resize payload is the one exploit-primitive piece; the owner drives the
public rEVOluTIon tool for it. `app.ld` edits and all the shim/port C are ours.)

## Roadmap

1. **Toolchain** — build `.ev2i` apps with Clang + ld.lld. DONE (`native/build.sh`).
2. **First app on-device** — `native/mem` (a memory + speed probe) installed and
   run from EVOKER. DONE (ran on 7.1).
3. **Native I/O spike** — `native/sh84`: a scrollback console + typed input line
   from the real keypad (alpha/number modes, keypadc) + an integer expression
   evaluator. Proves the keyboard+screen+compute layer any hosted MicroPython
   needs. DONE (builds, 3.5 KB; on-device run pending).
4. **Grant probe (gating)** — does 7.1 grant a block big enough (~256-384 KB) for
   a MicroPython image + heap? Owner drives the public tool; read back base/size.
5. **MicroPython port** — build a stripped MicroPython 1.13 for the SDK target;
   C shims for `ti_system`/`ti_draw` → AppAPI; load the existing Arch84 modules.
6. **Python<->native helpers (fallback/complement)** — if the grant is too small,
   keep tipython and move only heavy jobs native, bridged.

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

---

## Firmware RE findings (2026-12-25) — the heap is OS-assigned, patch route confirmed dead

Dumped OS 7.1.0.4421 flash (`installer/dump_flash.py`, timeout bumped 20→120s) and
reverse-engineered it with **real Ghidra 12.1.4** using the `ARM:LE:32:Cortex` processor
(REA's Ghidra only does generic ARM/no-Thumb, so its decompilation of this Cortex-M33 image
is garbage — use headless Ghidra instead). Project kept at
`~/Downloads/rEVOluTIon/evo-flash-dump/ghidra_proj` (name `evoos`); query scripts in
`~/ghidra_scripts/` (EvoMemQuery, DecompAt, GcInit, GcCfg, FindRefs).

**What the decompilation proves:**
- The OS embeds MicroPython. Full `gc.c` mapped: `gc_init` @0x65a8b8, `gc_alloc` @0x65a390,
  `gc_realloc` @0x65aa58, `m_malloc` @0x65c6c0, `m_malloc_fail` @0x65c6e8. GC area struct at
  SRAM 0x200f1894; `gc_init(start,end)` → heap region = [start,end].
- **The Python heap region is NOT a compile-time constant.** `gc_init` is called with
  `(cfg->heap_start, cfg->heap_end)` from a Python-app control struct at SRAM 0x200a86c4,
  which the OS launcher fills at app launch. There is no MicroPython `MP_HEAP_SIZE` constant
  to patch; the bounds are whatever region the OS grants the app.
- **SRAM map** (histogram of flash words pointing into SRAM): ~939 KB main SRAM
  (0x20000000–0x200EAC00), densely used by the OS up to ~0x200f0000 (biggest cluster at
  0x200a0000 = Python structures). No large free contiguous region sits adjacent to the
  Python heap.

**Implication for the RAM goal:** patching tipython's heap bigger would require editing the
OS launcher's region math *and* having spare contiguous SRAM to hand it — and the SRAM is
full (OS working memory, 320×240×2 display buffers, stacks). This is the evidence behind the
earlier reasoning that the patch route is a dead end. The **native / EVOKER timeshare path**
(suspend Python, use ~124 KB contiguous scratch, no GC, ~29M ops/s measured) remains the way
to more RAM — so the **convert-Arch84-to-native** strategy stands. Next decisive step is
still the MicroPython-footprint spike (does a trimmed interpreter fit the 64 KB native image,
or need a bigger grant) vs. a custom transpiler.

---

## Grant probe (built 2026-12-25) — `native/gprobe/`

A native EVOKER app that measures the largest single contiguous region the firmware
will grant a native app on **OS 7.1.0.4421**, by calling the firmware allocator directly
(`alloc(type=3 downward-heap, size) -> base`, addr **0x451021** from profiles.py; the same
call `alloc_payload.S` uses for the resident). Built & verified: `bin/gprobe.evapp` (2180 B).

**Design choices (safety):**
- **OS-signature gate:** reads `*0x380014`/`*0x380018`/`*0x520000`, and only calls alloc if
  they are `0x107`/`0x1145`/`0x0057B142` (7.1.0.4421). On any other build it shows the sig and
  does nothing — a wrong hard-coded address is never invoked.
- **Descending sweep, stop at first success** (0x1C0000..0x10000 = 1.75MB..64KB): only ONE
  allocation is ever outstanding, so no `free()` call (free is a risky 3-arg heap routine) and
  no leak stacking. A reboot reclaims the probed region.
- **Verify:** writes A5A5A5A5 / 5A5A5A5A / DEADBEEF at start/mid/end and reads them back.
- Reads only its own buffer + 3 OS sig cells; writes only its own buffer.

**How to run (on-device, needs the user for physical launch):**
1. Fresh boot (RAM clear), open Python App, run EVOSETUP (stages EVOKER from a clean heap).
2. Install the app over USB: `python3 ~/Downloads/rEVOluTIon/installer/install.py --app
   <worktree>/native/gprobe/bin/gprobe.evapp`
3. Open EVOKER from the HELP page, launch **ARCH84 GPROBE** (physical key; USB can't reach grid).
4. Read "MAX single native alloc: N KB, verify OK" = the native RAM ceiling. CLEAR to exit.
5. **Reboot** to reclaim the probed region.

The reported KB is the answer to "how much RAM can we take natively" — compare to tipython's
~21 KB free and the current 124 KB grant. If it's well above 124 KB, a bigger-grant host of
MicroPython (82 KB image + big heap) is viable; see [[arch84-micropython-footprint]].

---

## CORRECTION (2026-12-25): alloc convention is handle+resolve, not alloc->base

Proven from EVOKER's `build_all.py` `build_alloc_payload()` (the authoritative source):
```
handle = alloc(type=3, size)   @ 0x451021   ; results[0]; 0 on failure (cbz r0)
base   = resolve(handle)       @ 0x44E1C9   ; results[1]
```
EVOSETUP's on-screen `handle=2017C5B8 / base=201713E8` are exactly results[0]/[1].
The earlier claim that `alloc(3,size)->base` is "authoritative" was WRONG. gprobe v1/v2
treated the returned HANDLE as a base and wrote test patterns to it -- writing into the
OS handle table (and past SRAM) is almost certainly what rebooted the calc, NOT the
allocator faulting on an over-ask. alloc returns 0 on failure, so a correct probe that
does not write should fail gracefully instead of rebooting.

gprobe v3 (`native/gprobe`, title "GPROBE V3", slot evpn) uses handle+resolve, writes
NOTHING, is key-gated (ENTER +16KB / (+) +64KB / CLEAR exit) so the total is read off
the screen, and tracks contiguity (largest contiguous region is what matters for hosting
MicroPython, not total free). Interpret the result as ON TOP of the app's 124KB scratch
and EVOKER's ~41KB resident. The old SRAM-map upper bound (0x200EAC00) is wrong: EVOKER
sits at 0x201713E8, so usable SRAM extends past there.

## 2026-12-25 PIVOT: stop hand-rolled exploit payloads — measure the grant the safe way

### What the evidence forced
Across this session, EVERY custom thing driven through the exploit primitive crashed/corrupted:
- Native EVOKER app calling the OS allocator mid-run → reboots, every size (alloc only works in loader context, not app context).
- EVOSETUP-style payloads built with our own harness → reboot even on a trivial no-alloc read-only payload, though the harness is byte-identical to real EVOSETUP through `ret=victim()`.
- Triggering EVOSETUP itself on a dirty/half-probed state → flash corruption needing a full OS reinstall (happened ~4x).

What NEVER corrupts: launching an ALREADY-INSTALLED native app (MEM, osmem, the demos) through EVOKER's normal menu. The loader's own asm claims the scratch at launch via the firmware allocator, in the context where alloc works. That is the proven-safe path, and it already exercises exactly the allocation we care about.

### The safe grant-ceiling test (no custom payloads)
The app scratch grant is `APP_SCRATCH_SIZE` and must satisfy `APP_IMAGE_MAX + APP_BSS_MAX == APP_SCRATCH_SIZE`. The heap we want is the BSS region. To raise it, keep IMAGE at 0x10000 and grow BSS + SCRATCH together, in FOUR matched spots:

1. `evoker/tools/evimg.py`  — `APP_BSS_MAX` and `APP_SCRATCH_SIZE`
2. `evoker/sdk/dynamic.S:16` — `.equ APP_SCRATCH_SIZE, <new>`
3. `api/app.ld:32`          — `__heap_high = <new scratch>`
(evopack.py reads the evimg.py constants; its assert at line 71 enforces the arithmetic.)

Current:   IMAGE 0x10000 (64K) | BSS 0x0F000 (60K) | SCRATCH 0x1F000 (124K)
Step 192K: IMAGE 0x10000       | BSS 0x1F000 (124K)| SCRATCH 0x2F000
Step 256K: IMAGE 0x10000       | BSS 0x2F000 (188K)| SCRATCH 0x3F000
Step 384K: IMAGE 0x10000       | BSS 0x4F000 (316K)| SCRATCH 0x5F000

Procedure per step (binary search up from known-good 124K):
- USER rebuilds EVOKER with the patched constants and reinstalls with the installer they already trust.
- Rebuild MEM with BUFBYTES set just under the new heap; install it (--app) when the calc is idle on the home grid.
- Launch MEM from EVOKER's menu. If it draws its screen with the full-buffer checksum, that grant size is REAL and usable. If the app fails to launch or the calc RAM-clears, we've passed the ceiling — step back down.
- No `victim()`, no read32, no hand-written payloads. Only the proven loader+app path.

Residual risk: a too-large grant may RAM-clear (recoverable) rather than corrupt flash; we step up modestly from a known-good baseline and the USER drives each EVOKER rebuild/reinstall.

## 2026-12-25 Grant-bump recipe VERIFIED PC-side (gcc 16.2, arm-none-eabi)
Installed arm-none-eabi-gcc/binutils. Three PC-side gates all passed:
- Gate 1: unchanged core.bin rebuilds, all build_all.py layout asserts pass, 29312 B (hash differs from shipped = compiler drift, harmless).
- Gate 2: 256K-bumped core.bin vs unchanged rebuild = EXACTLY 8 differing bytes at the APP_SCRATCH_SIZE/APP_BSS_MAX immediate sites. Surgical, nothing else changed.
- Gate 3: a 180000-byte-bss MEM app links against the bumped app.ld and yields a valid 832 B EV2I (bss is NOLOAD).

CORRECTED recipe — 5 edits, evimg.py is the source of truth (used by BOTH the resident build and build_app.py's app validation):
1. evoker/tools/evimg.py : APP_BSS_MAX  (0xF000  -> new bss budget)
2. evoker/tools/evimg.py : APP_SCRATCH_SIZE (0x1F000 -> IMAGE_MAX+BSS_MAX)
3. evoker/sdk/dynamic.S  : .equ APP_SCRATCH_SIZE  (match #2)
4. api/app.ld           : bss MEMORY region LENGTH (0xF000 -> new bss budget)
5. api/app.ld           : __heap_high (0x1F000 -> match APP_SCRATCH_SIZE)
(To host MicroPython later, APP_IMAGE_MAX + EV2I_MAX_SIZE must ALSO grow: the
trimmed interpreter is ~82 KB Thumb, over the current 0x10000=64 KB image budget.)

install.py reads the package ONLY from jailbreak/ (no package-dir arg). Flash flow:
- stock backed up at ~/Downloads/rEVOluTIon/jailbreak.stock.bak
- bumped staging at scratchpad/jailbreak-256k/
- to flash: cp staging/* into jailbreak/, run install.py (calc idle on home grid),
  then install.py --app <mem_big.ev2i> --title MEM256 ; EVOSETUP from fresh boot; launch.
- ROLLBACK: cp jailbreak.stock.bak/* into jailbreak/, reinstall.
Grant alloc happens at APP launch (loader fw_call_alloc(3, APP_SCRATCH_SIZE)); EVOSETUP
staging (~41 KB resident) is unaffected, so EVOSETUP behaves identically. A too-big
grant should fail the launch alloc -> RAM-clear (recoverable), not corrupt flash.

## 2026-12-25 EMPIRICAL CEILING — native contiguous RAM tops out ~124-134 KB
On-device grant sweep on OS 7.1.0.4421 (all recoverable, no corruption):
- 256 KB grant (APP_SCRATCH_SIZE 0x40000): firmware alloc returns 0 -> NO app launches at all.
- 192 KB grant (0x30000): alloc "succeeds" (small-bss demo apps launch), BUT a bss ladder
  shows the real cutoff: MEM60 (60 KB bss) opens, MEM80 (80 KB) does NOT. So usable bss ~60-70 KB
  on top of the 64 KB image region = ~124-134 KB usable total.
- That is essentially the SAME usable RAM as the stock 124 KB grant. Raising APP_SCRATCH_SIZE
  does NOT yield more usable RAM: the firmware has no larger contiguous free block in the app-scratch
  region (OS state + ~150 KB LCD framebuffer(s) + EVOKER resident occupy the gap).

CONCLUSION: native apps get ~130 KB total (≈64 KB code region + ≈65 KB data), GC-free and fast.
- That's ~6x tipython's ~21 KB free on 7.1, contiguous and ~29M ops/s — real for FOCUSED native
  engines (a native CAS, search, compression), which is exactly what OOM'd inside tipython.
- But it is TOO SMALL to host a full MicroPython (~82 KB interpreter image alone + a heap), so
  "run all of Arch84 unchanged on a hosted MicroPython with a big heap" is NOT viable at this ceiling.
- Pushing the grant higher is pointless; stop the grant sweep. Stock backup at jailbreak.stock.bak.

## 2026-12-25 FLASH / OVERLAY / XIP FEASIBILITY — the RAM cap is only a *resident* cap
Investigated whether code/data can live in flash so the ~130 KB RAM stops being a code+data ceiling.

EVIDENCE (PC-side, from source + flash dumps evo-flash-dump/):
- Flash is memory-mapped AND executable: every firmware routine we call sits in the dumped flash
  (archive_describe@0x103D3D in the 0x100000-0x190000 region; alloc@0x451021 in 0x400000-0x6ff000).
  The OS runs XIP from flash. Both dumped flash regions therefore execute.
- The EVOKER loader already reads apps IN PLACE from flash. dynamic.S dyn_find:
  archive_lookup -> archive_desc returns flash_base (info+0x24) + inner_offset (info+0x1C);
  `add r0,r0,r1` forms the absolute flash address and `ldr [r0]` dereferences it to read the
  "EVAP" header. It then COPIES to RAM scratch (build_all.py:476) purely by design, not necessity.
- fw_call_var_value (resolver.S FW_OFF_VAR_VALUE=56; used in persistence.S:200) returns a
  "borrowed inner object ptr" = a direct in-place pointer to a variable's bytes (len at [+4]).
  Archive vars live in flash, so a running native app can read any archive var straight from flash.

VERDICT:
- OVERLAYS (read code/data modules from flash at runtime, page into a RAM buffer): PROVEN feasible.
  The SDK already exposes var_value and the loader already dereferences flash pointers. This alone
  breaks the 64 KB code cap — keep a small resident in RAM, page the rest from flash on demand.
- XIP (execute code directly from its flash address, no copy): hardware supports it (OS does it);
  both dumped flash regions are executable. Remaining unknowns, to settle on-device:
    (1) the archive region's execute permission for *app* code specifically;
    (2) PIC: XIP code must be position-independent (flash is read-only, can't apply load-time fixups),
        so compile -fPIC / no absolute relocations; writable data (bss) still lives in RAM.
- IMPLICATION: code moves to abundant flash; the ~130 KB RAM becomes mostly DATA/HEAP.
  * Resurrects hosting MicroPython: ~82 KB interpreter XIP from flash, leaving ~100 KB+ of the RAM
    as Python heap -> run Arch84's ACTUAL Python nearly unchanged, with ~5x today's 21 KB heap.
  * Or an effectively unlimited native Arch84: small RAM kernel + flash-resident body paged in.

MAKE-OR-BREAK ON-DEVICE TEST (next): build a tiny PIC function, store it as an archive var, have a
native stub resolve its flash address (archive_desc / var_value) and CALL it in place. If it runs and
returns -> XIP confirmed, interpreter-in-flash is on. If it faults -> fall back to overlays (copy the
module into a small RAM code buffer and run from RAM), which is already proven to work.

## 2026-12-25 PHASE 1 RESULT (on-device): OVERLAYS CONFIRMED from app context
flashprobe app (native/flashprobe/flashprobe.c) calling firmware archive_lookup(0x15B42D) +
archive_describe(0x103D3D) directly, OS 7.1.0.4421. Screenshot verdict:
- slot 0 (evpa) resolved: flash base 0x00E783DC, inner offset 0x00000008,
  flash addr 0x00E783E4, word@addr = 0x50415645 ("EVAP"). "FLASH READ WORKS".
MEANING:
- A normal native app CAN call the firmware archive calls (ABI replication correct) and READ an
  archived item's bytes IN PLACE from flash. => OVERLAYS from app context are PROVEN. The 64 KB
  code cap is broken: small RAM kernel + code/data modules paged from flash = unlimited-size Arch84.
- The archive bank is at ~0xE78000 — a SEPARATE flash region, NOT the OS executable code region
  (0x400000-0x6ff000). So XIP (executing directly from the archive bank) is NOT implied by this;
  that bank's execute permission is unknown. Phase 2 must actually try to execute from a flash addr.
NEXT (phase 2, has crash risk = reboot if bank is non-executable):
- store a tiny position-independent (-fPIC, leaf, no literals) function as a raw archive var,
  resolve its flash addr, set thumb bit, CALL it, check the return value on screen.
- runs -> XIP confirmed (interpreter-in-flash / big-heap MicroPython path is on).
- faults/reboots -> archive bank not executable; fall back to overlays (copy module to a small RAM
  code buffer and run from RAM), which is already proven and still breaks the size cap.

## 2026-12-25 PHASE 2 RESULT (on-device): *** XIP CONFIRMED ***
xipprobe app called a 10-byte position-independent payload (movw r0,#0x1234; movt r0,#0xCAFE;
bx lr) stored as raw archive var "xipf", executing it IN PLACE at its flash address.
Screenshot verdict: code addr 0x00E683FC, first word 2034F241 (our movw), returned 0xCAFE1234,
"XIP WORKS - ran from flash".

=> The archive flash bank (~0xE6-0xE7xxxx) is EXECUTABLE. A native app can execute code directly
from flash, zero RAM cost, no copy. This removes the fundamental blocker:
- Interpreter-in-flash is hardware-proven: a PIC MicroPython (~82 KB) could XIP from flash, leaving
  the ~130 KB RAM almost entirely as Python heap -> run the ACTUAL Arch84 Python with ~5-6x the
  21 KB heap it has today. (Closest-to-current-Arch84 outcome.)
- Or an unlimited native Arch84 with code modules in flash.

WHAT'S LEFT IS ENGINEERING, NOT HARDWARE:
- Build MicroPython -fPIC with no absolute relocations; place writable globals/bss/heap in RAM,
  read-only code+consts XIP from flash.
- A loader/stub that stages the big interpreter image as a flash var and launches it with the RAM
  heap wired up (the v1 raw-app format already runs "PIC Thumb, entry at offset 0").
- Feed Arch84's .py modules from flash (var_value gives in-place pointers; proven phase 1).
- Open questions to measure next: XIP speed vs RAM (flash wait states); how much of MicroPython can
  be made truly position-independent; RAM data/bss footprint of the interpreter + a useful heap.
NEXT SMALL VALIDATION (recommended before the big port): XIP a larger PIC function that CALLS BACK
into the AppAPI, to prove non-trivial flash-resident code can use the runtime, not just a leaf.

## 2026-12-25 corruption after xipg/XIP2 (reflash needed) - hypothesis + mitigations
XIP (phase 2, xipf/XIPROB) worked cleanly. Corruption appeared only AFTER storing a SECOND raw
code var (xipg) + installing XIP2, late in a long session of many archive writes.
LIKELY CAUSES (not certain):
- Raw code vars (xipf, xipg) were stored under the app class (0x11 / type 15) but are NOT valid
  EVOKER apps (no EVAP header). dyn_find fails them closed, but some OTHER OS/EVOKER enumeration of
  class-0x11 records (menu rebuild, py2ram cleanup) may mis-parse them -> corruption.
- Cumulative archive churn: ~10+ archive writes (MEM*, FPROBE, FPRB2, xipf, XIPROB, xipg, XIP2) with
  no cleanup may have fragmented/filled the archive catalog.
MITIGATIONS for next round (do BEFORE more XIP tests):
- Clean the archive first: remove all test records (MEM*, F*PROB*, xip*, XIP*) so only stock EVOKER
  + its 5 demos remain. Fewer, cleaner writes.
- Do NOT store raw code under the app class. Instead store the payload as a REAL v1 raw EVOKER app
  (EVAP | ver=1 | len | 72B catalog | PIC code) via install --app, so every archive record is a
  valid app. The probe then calls flash_addr + 0x54 (APP_HEADER_SIZE), entry-at-offset-0.
- Keep the calc freshly rebooted + on home grid before each store/install; one write at a time.
NOTE: the key results (phase1 overlays, phase2 XIP) are already proven+recorded; the pending item is
only the phase-2b runtime-call bonus.

## 2026-12-25 added factor (user insight): NO REBOOTS across the whole probe run
Across FPROBE->FPRB2->XIPROB->xipg->XIP2 the calc was never rebooted: EVOKER's resident stayed in
RAM while ~10 archive writes + multiple app launches accumulated on the same dirty RAM state. This
matches earlier same-session corruptions (EVOSETUP / USB ops on half-used RAM). Likely a MAJOR
contributor, possibly more than the malformed-record theory.
CLEAN PROTOCOL (reboot hygiene) for every test round:
  1. reboot -> clean RAM, plain home grid.
  2. do ALL USB archive writes in one batch (store payload + install probe). Archive writes use the
     OS link handler and do NOT need EVOKER staged.
  3. run EVOSETUP ONCE to stage EVOKER.
  4. launch probe, test.
  5. reboot before the next round.
Keep archive records well-formed (store payloads as real v1 apps, not raw class-0x11 vars), and
clean out old test records so the archive stays small.

## 2026-12-25 PHASE 2b RESULT (on-device): *** FLASH CODE CALLS THE RUNTIME ***
After a clean reflash + reboot, xip2probe resolved payload "xipg" at flash 0x00EBCEE0 (first word
6C04B510 verified), and on ENTER executed it IN PLACE from flash. The payload called
api->fill_circle via the AppAPI table and returned 0xBEEFF00D. Screenshot: a blue circle drawn by
the flash-resident code + "XIP+API OK". NO corruption this round (clean boot, single write batch) --
supports the reboot-hygiene theory.

ALL THREE HARDWARE UNKNOWNS NOW PROVEN ON-DEVICE:
  [x] phase 1  - overlays: a native app reads archive bytes in place from flash (var_value/describe)
  [x] phase 2  - XIP: a native app executes code in place from flash (returned CAFE1234)
  [x] phase 2b - flash-resident code calls back into the runtime (drew via api->fill_circle)
=> No remaining HARDWARE blocker for interpreter-in-flash. Everything left is ENGINEERING:
   PIC MicroPython (no absolute relocations; writable globals/heap in RAM), a loader that stages the
   big image in flash and wires the RAM heap, and feeding Arch84's .py from flash. Expected ~100 KB+
   Python heap (vs 21 KB today) running the real Arch84.

## 2026-12-25 M0 DONE + FORK A PROVEN VIABLE (PC-side, no device needed)
Build root: /home/iuselinuxbtw/arch84-mpflash/micropython (MicroPython v1.13 = tipython's version).
Toolchain: arm-none-eabi-gcc 16.2.0 lacks newlib (no passwordless sudo); used devkitARM gcc 16.1.0
at /opt/devkitpro/devkitARM/bin/ which bundles newlib. Removed -Werror from ports/minimal/Makefile
(GCC 16 warns on 2020 code). Built mpy-cross (v1.13, emits mpy v5).

M0: `make -C ports/minimal CROSS=1 CROSS_COMPILE=<devkitARM>` -> firmware.elf:
  text 67476 (~66KB)  data 0  bss 2524 (~2.5KB).  => MP 1.13 compiles to a bare-metal ARM
  interpreter. Code fits flash; static RAM is tiny. Core premise confirmed.

FORK A (-fpic -msingle-pic-base -mpic-register=r9): COMPILES CLEAN. firmware.elf:
  text 62416  data 7172 (GOT + relocatable pointer tables)  .got 312  .got.plt 12  bss 2524.
  - py/vm.o code relocs: R_ARM_THM_CALL, R_ARM_GOT_BREL, R_ARM_REL32 only -> ZERO R_ARM_ABS32 in
    interpreter .text. Code is genuinely position-independent.
  - All 279 R_ARM_ABS32 live in .data.rel.ro.* sections (mp_qstr_const_pool=208,
    mp_module_builtins_globals_table=76, compile_function, tok_kw, mp_type_* tables, locals dicts).
    .data.rel.ro is "read-only AFTER relocation" -> placed in RAM, loader applies relocs, NOT flash
    .rodata. Exactly what Fork A needs.
  - The ONLY .rel.text ABS32 is main.o .text.Reset_Handler (startup/vector table, 7 entries) +
    .rel.isr_vector (11) -> startup code we REPLACE with the EVOKER loader; not interpreter code.
  => Interpreter RAM static footprint ~10 KB (data+GOT+bss), ~120 KB left for heap+stack.

DECISION: Fork A (position-independent interpreter) is VIABLE and removes the dependency on a fixed
flash slot. Fork B (fixed-address link) stays an optional simplification, not required. Proceed on A.

NEXT (M2 path): link the interpreter as a PIE (-pie/-shared) so these become R_ARM_RELATIVE in
.rel.dyn -> a clean relocation list the EVOKER loader walks (add load bias to GOT + .data.rel.ro,
set r9=GOT base, XIP .text from flash). Then retarget cortex-m4 -> cortex-m33 and wire AppAPI I/O.
Open watch item: .data.rel.ro grows with qstr/type count in a full Arch84 build -> keep measuring.

## 2026-12-25 FORK A CAPSTONE: shared-object link -> relocations are loader-trivial
Linked the -fpic objects (minus startup) as a shared object (devkitARM gcc, @responsefile; note zsh
does NOT word-split unquoted $vars -> use @file). readelf -r / -d:
  - NO TEXTREL dynamic tag -> interpreter .text needs zero patching -> XIP-safe at ANY flash addr.
  - 522 R_ARM_RELATIVE (loader just adds load bias). The ABS32/JUMP_SLOT/GLOB_DAT counts are inflated
    only because libc symbols were left undefined (--unresolved-symbols=ignore-all, main.o excluded);
    they collapse to RELATIVE/resolved in a self-contained link.
  - sizes: .text ~58KB (flash), .data.rel.ro ~7KB + .got ~1.6KB (RAM), .rel.dyn/.rel.plt tables
    (~11KB, read once at load, can stay in flash).
=> FORK A CHOSEN. No fixed-flash-slot dependency. Loader = copy data+GOT to RAM, walk R_ARM_RELATIVE
   adding bias, set r9=GOT base, zero bss, XIP .text from flash. M0 + M0.5 complete, PC-side, no
   device risk incurred.

## 2026-12-25 M2 progress: cortex-m33 + relocation model NAILED (PC-side)
Retargeted ports/minimal m4 -> cortex-m33+nodsp, soft float (matches EVOKER SDK). -fpic build
identical/clean (text 62412, data 7496, bss 2524; zero ABS32 in interpreter .text).

Relocation collapse: building -fpic -msingle-pic-base -mpic-register=r9 **-fvisibility=hidden**
(seal the blob -> no interposition -> direct PC-relative calls, no PLT) and linking -shared
-Bsymbolic -znotext gives:
    1048 R_ARM_RELATIVE   (just: *(u32*)addr += load_bias)
       5 R_ARM_GLOB_DAT   (GOT entries loader fills)
       2 R_ARM_ABS32      (reset/ldscript syms _estack etc. -> startup we replace)
       0 R_ARM_JUMP_SLOT  (PLT eliminated)
=> The loader's entire fixup job is ~1053 trivial relocations, all "add bias". Fork A loader spec:
   1. alloc RAM region; copy .data + .data.rel.ro + .got init image from flash; zero .bss.
   2. walk the R_ARM_RELATIVE table; for each: *(u32*)(ram_or_got + off) += load_bias
      (two biases: FLASH_BIAS for text/rodata pointers, RAM_BIAS for data pointers -- or link both
       segments at 0 and use one combined image with a single bias per the two-segment layout).
   3. fill the 5 GLOB_DAT GOT slots; set r9 = GOT base (RAM).
   4. blx entry; interpreter .text executes XIP from flash.
NEXT: custom 2-segment linker script (FLASH: .text/.rodata; RAM: .data/.data.rel.ro/.got/.bss) that
emits a parseable R_ARM_RELATIVE table + segment sizes into the image header; then write the EVOKER
loader app (SDK: -mcpu=cortex-m33+nodsp -mword-relocations, build_app.py) to stage+relocate+launch;
provide any missing libc (MP's lib/libc/string0.c already covers mem*/str*); wire REPL I/O to AppAPI.
Watch item: .data.rel.ro / RELATIVE count grows with qstr+module count in a full Arch84 build.

## 2026-12-25 M2: split-XIP two-bias relocation scheme PROVEN on the real interpreter
Tool: /home/iuselinuxbtw/arch84-mpflash/tools/verify_split.py (parses PT_LOAD segs + R_ARM_RELATIVE
from the -fvisibility=hidden shared image, classifies each reloc's stored VA by segment).
Result on the minimal cortex-m33 interpreter:
  FLASH seg (R+E, XIP): va 0..0x127ef = .rel.dyn+.text+.rodata, ~74 KB
  RAM seg (RW): va 0x137f0.. = .data.rel.ro+.got+.bss, ~10 KB
  1048 R_ARM_RELATIVE: 618 point into FLASH, 430 into RAM, 0 UNCLASSIFIABLE. (+5 GLOB_DAT, 2 ABS32)
  => VERDICT CLEAN. The loader can relocate every entry purely by range-checking the stored value:
     if v < 0x137f0 (RAM-seg base) -> flash pointer, add flash_base; else -> RAM pointer, add ram_base.
     No symbol table, no per-reloc metadata needed. GOT base (r9) = ram_base + (.got - RAM_seg_base).

ENTIRE FORK A MECHANISM NOW VALIDATED PC-SIDE (no device risk incurred this whole session):
  [x] MicroPython 1.13 compiles to bare-metal cortex-m33
  [x] -fpic code is XIP-safe (no TEXTREL, zero ABS32 in interpreter .text)
  [x] relocations collapse to ~1048 R_ARM_RELATIVE (hidden visibility, no PLT)
  [x] two-bias split sound: every reloc classifiable flash-vs-RAM by value
Remaining M2 = pure implementation: (1) custom port + entry (heap setup, REPL->AppAPI I/O);
  (2) image builder packing [header|flash_blob|ram_init|reloc_table] + a C header; (3) the EVOKER
  loader app (SDK cortex-m33+nodsp -mword-relocations, build_app.py) that stages+relocates+launches;
  (4) freeze Arch84 .py (mpy-cross built, emits mpy v5). Then M3 big-heap test on-device.

## 2026-12-25 M2: image packer + loader ALGORITHM validated in Python (no device)
Tools (durable, /home/iuselinuxbtw/arch84-mpflash/tools/):
  mk_mpimage.py  -> packs the linked .so into mp.img = [48B header | flash_seg | ram_init | reloc
                    table]. Result: 87.7 KB total (flash 75759 XIP, ram_filesz 7768, ram_memsz 10292,
                    got_vaddr 0x154f0/size 280, nreloc 1048). Also emits mp_image.h (C header struct).
  sim_relocate.py-> simulates the loader at arbitrary bases: copy ram_init, zero bss, walk the 1048
                    R_ARM_RELATIVE, add flash_base if stored v<ram_vbase else ram_base, write back;
                    r9 = ram_base + (got_vaddr-ram_vbase); entry = (flash_base+entry)|1 (thumb).
  Result at bases (0xE70000/0x20010000) AND (0xA12340/0x20004000): 618 flash + 430 ram ptrs, BAD=0
  both times -> VERDICT: LOADER ALGORITHM VALID, position-independent.
  The only non-RELATIVE relocs (5 GLOB_DAT + 2 ABS32) are linker-script/startup symbols
  (_sidata/_sbss/_sdata/_ebss/_edata/_estack) used only by the minimal port's startup copy-loop,
  which our custom loader replaces -> N/A to the interpreter.

=> The C loader is now a direct translation of sim_relocate.py (~30 lines). Remaining M2:
   (A) custom MicroPython port/entry: replace minimal main/startup with an EVOKER app entry that
       takes AppAPI, sets r9, sets up the heap in RAM, and runs the REPL with print/readline wired
       to AppAPI draw_text/wait_key. Must satisfy __aeabi_* runtime helpers (SDK find_libgcc).
   (B) build the loader as an EVOKER app (build_app.py, cortex-m33+nodsp -mword-relocations); it
       resolves the mp.img flash var (archive calls proven), relocates per above, blx entry.
   (C) store mp.img as a flash var; (D) freeze Arch84 .py via mpy-cross (emits mpy v5).
   Then M3: first on-device big-heap test (reboot-hygiene: clean boot, 1 write batch, 1 EVOSETUP).

## 2026-12-25 M2: device C loader written + compiles (native/mploader/loader.c)
EVOKER app, built via build_app.py (cortex-m33+nodsp -mword-relocations) -> mploader.ev2i 1244 B.
Reuses the proven archive-resolve (fw_lookup 0x15B42D / fw_desc 0x103D3D, info[9]+info[7]=flash
addr) to find image var "mpim" (tokens 0C E8 0F E8 08 E8 0C E8). Translates sim_relocate.py:
parse mp_img_hdr_t, copy ram_init to &__heap_low, zero bss, walk nreloc R_ARM_RELATIVE with the
two-bias rule (sanity-checked -> refuses to jump if any reloc lands out of range), r9 = GOT base,
blx (flash_base+entry|1). Launch trampoline holds all 5 args in callee-saved r4-r8 so they survive
the blx; sets r9 for single-pic-base code; restores r9 after. Diagnostics shown, launch on ENTER.
Entry ABI: EVOKER raw-app entry gets r0=api ONLY (dyn_run_raw); heap window = app.ld __heap_low..
__heap_high (scratch bss-end..0x1F000). Loader passes (api, heap_lo, heap_hi) to the interpreter.

STILL NEEDED before a device test: (1) rebuild mp.img with a CUSTOM entry matching
int entry(AppAPI*, void* heap_lo, void* heap_hi) -- current mp.img entry is the minimal port's
newlib main(), not callable this way; (2) wire mp_hal stdout -> api->draw_text, set up gc heap in
[heap_lo,heap_hi], run a test string; (3) store mp.img as var "mpim"; (4) device test.
NOTE: user granted on-device control (they're away). Caveat: cannot reflash OS myself -> be
conservative on-device (backup, clean reboot hygiene, screenshot before keys); hold the first MP
boot test until the custom port + mp.img are ready and it's genuinely launch-ready.

## 2026-12-25 M2 COMPLETE (PC-side): native MicroPython image with custom entry, loader-ready
Custom entry embed.c (micropython/ports/minimal/embed.c) replaces main.c+uart_core.c: declares a
minimal local AppAPI struct (no SDK include needed), wires mp_hal_stdout_tx_strn -> screen console
(api->draw_text/present), stubs stdin/import, provides gc_collect/nlr_jump_fail. mp_app_entry(api,
heap_lo, heap_hi): clear, mp_init, gc_init(heap window), do_str("print(2+2)") + do_str(
"print('arch84 native py')"), return boot magic 0x4D50B007.
Rebuilt image (relink objects minus main.o/uart_core.o + embed.o, -shared -Bsymbolic
-fvisibility=hidden): relocations are now 1038 R_ARM_RELATIVE and NOTHING ELSE (the 5 GLOB_DAT + 2
ABS32 were startup/linker-script syms in main.o, now gone). mp.img repacked (entry=mp_app_entry
0x22a8): 85 KB (flash 75563 XIP, ram_memsz 8164, nreloc 1038). verify_split CLEAN, sim_relocate
VALID at two bases. Loader mploader.ev2i ready. All validated PC-side.
READY FOR FIRST ON-DEVICE TEST (user granted device control + reflash recovery):
  1. backup Arch84 fs; 2. store mp.img as archive var "mpim"; 3. install mploader.ev2i;
  4. clean reboot -> EVOSETUP -> launch mploader -> ENTER; expect screen: "MicroPython (flash XIP)
     boot", "4", "arch84 native py", and "mp ret 4D50B007". Reboot hygiene throughout.

## 2026-12-25 CONSTRAINT + architecture refinement: 64 KB per archive var
Discovered offline (dry-running the store path): evo_usb cbor_uint AND cbor_bytes both use 16-bit
lengths (0x19 / 0x59, max 65535). The type-15 archive-transfer container therefore caps a single var
at 64 KB of data. evo_usb is upstream/git-ignored -> MUST NOT modify. So mp.img (85 KB) cannot be one
var. Measured XIP blob (.text+.rodata) = 67011 B, i.e. 1476 B over 65535. (.rel.dyn 8304 B is in the
flash PT_LOAD but NOT needed at runtime -- the loader uses our own reloc table -- so exclude it.)

REFINED ARCHITECTURE (handles the limit AND scales the full vision):
  - Interpreter CORE (C .text+.rodata) must be ONE contiguous var for XIP (separate vars land
    non-contiguously in flash) -> must be <= ~64 KB. Currently 67 KB; trim ~3 KB (disable a few
    builtin modules not needed yet; TERSE errors already on). Store as var "mpim".
  - RAM-init (.data.rel.ro+.got) + the reloc table + header -> a SECOND small var "mpix"; the loader
    copies it to RAM, so contiguity is irrelevant. Keeps each var well under 64 KB.
  - Arch84 .py -> frozen .mpy BYTECODE in further vars. Bytecode is interpreted DATA (read via
    var_value / copied to RAM), not XIP'd -> no contiguity requirement -> the 64 KB/var limit is
    sidestepped by spanning many vars. This is the overlay path to the full Arch84 past 64 KB.

PACKER/LOADER CHANGES NEEDED (next, PC-side): mk_mpimage emits TWO blobs (mpim = text+rodata only;
mpix = ram_init + reloc table + header with both var identities). Loader resolves BOTH vars:
flash_base = mpim addr (XIP), reads mpix for ram_init/relocs, relocates (flash ptrs -> mpim range,
ram ptrs -> ram_base), r9, jump. Then shrink interpreter <= 64 KB, rebuild, store both vars, test.
BLOCKER: calc is powered off/unplugged (no USB device) -> first on-device test waits until it's
awake. User is away; cannot press physical ON remotely.

## 2026-12-25 BLOCKER FIXED + CORE VALIDATED IN EMULATION (advisor-driven)
Advisor caught a silent blocker the reloc validators cannot see: GCC defaults to
-mpic-data-is-text-relative, so same-file statics/strings (g_api, g_cx, stack_top, .LC*) were
addressed as PC + a fixed link-time offset (R_ARM_REL32 vs .bss/.data in embed.o) -> breaks under
separate flash/RAM biases AND leaves NO dynamic reloc, so verify_split/sim_relocate passed falsely.
FIX: add -mno-pic-data-is-text-relative to COPT, make clean, rebuild ALL objects + embed.o. Now
embed.o has 15 R_ARM_GOT32 + 0 REL32-vs-data: every data ref goes through r9/GOT (which IS relocated).

Relink hygiene: -Wl,--gc-sections -Wl,-e,mp_app_entry (dropped -znotext need). Results:
  - 0 undefined symbols (image is fully self-contained; no device-side libc/libgcc needed).
  - gc-sections stripped dead code -> text+rodata = 59146 B (<64 KB, no manual module trimming).
  - 1223 R_ARM_RELATIVE, nothing else.

REAL GATE (advisor item 5): tools/emu.py runs the image in Unicorn (Cortex-M33 thumb), mapping flash
(R+E) and RAM (RW) at UNRELATED bases, applying the two-bias relocs, stubbing the AppAPI to capture
draw_text(), r0=api/r1=lo/r2=hi/r9=GOT, calling mp_app_entry. PASS at TWO different base pairs
(flash@0xA14000/ram@0x20004000 and flash@0x8120000/ram@0x2401A000): captured "MicroPython (flash XIP)
boot" + "4" (print(2+2)) + "arch84 native py" + "mp_app_entry returning OK", ret=0x4D50B007 both
times. => relocation + r9/GOT + mp_init + compiler + exec all work, position-independent, BEFORE any
device risk. (.venv-emu has unicorn/capstone/pyelftools.)
Loader fix (advisor item 6): launch() now push/pop {r3,r9} (8-byte stack align per AAPCS).

CLAIM CORRECTIONS:
  - The 64 KB/var limit is evo_usb's ENCODER (cbor_uint/cbor_bytes are 16-bit); the DEVICE receive
    limit is UNKNOWN. CBOR has 32-bit lengths (0x1A/0x5A) we can emit from our own store tool without
    touching evo_usb -> single-var >64 KB may be possible; must verify _cbor_read_len/_put_request and
    a device checksum test when the calc returns. Two-var split remains the safe first-boot path.
  - M4 claim was wrong: in MP 1.13, importing .mpy copies bytecode to the heap and patches qstrs, so
    overlay .mpy vars do NOT save heap. Keeping bytecode in flash needs mpy-tool frozen data built
    against the same qstr pool. (Revisit at M4.)
STILL TODO (PC-side, device off): two-var packer (mpim=text+rodata, mpix=ram_init+reloc+hdr+CRC) +
loader rework + 4-byte flash-align pad/guard; then re-emulate from the two-var format. gc_collect must
scan callee-saved regs before M3 (GC-safety).

## 2026-12-25 GC-safety fix validated in emulation
gc_collect now spills callee-saved regs r4-r11 via inline asm `stm %0,{r4-r11}` into a local array
(NOT libc setjmp -- setjmp is undefined under -nostdlib and crashed the run), then scans from that
array up to stack_top (covers spilled regs + live stack). embed.c mp_app_entry now also exercises it:
allocate `[1,2,3]*8`, gc_collect(), print('gc ok'). Re-emulated: output "...4 ... 24 gc ok
mp_app_entry returning OK", ret=0x4D50B007, 0 undefined symbols. GC register-root scanning works.
Remaining PC-side (device off): two-var packer (mpim=text+rodata / mpix=hdr+ram_init+reloc+CRC) +
loader rework + 4-byte flash-align guard; then re-emulate from the two-var format. Optional: a
32-bit-CBOR store variant to test single-var >64 KB on-device (device receive limit still unknown).

## 2026-12-25 TWO-VAR DEVICE FORMAT COMPLETE + VALIDATED (device still off)
Full device pipeline now built and validated offline:
  - tools/mk_mpimage2.py: packs mpim = [.text..rodata] (59226 B, flash_vbase=0x2740) + mpix =
    [hdr16u32 | ram_init(8396) | reloc offsets(1225xu32)] (13360 B). Both < 64 KB. HARD GATE: every
    flash-bound pointer verified inside mpim (790/790 in [0x2740,0x10e9a), 0 outside) before emit;
    .rel.dyn + ELF dyn sections dropped. mpim CRC32 (zlib/IEEE) stored in hdr. mp2 magic 'MPX2'.
  - tools/emu2.py: emulates FROM the two-var files exactly as the device loader (verify CRC, map
    flash+RAM at unrelated bases, re-bias by range, r9/r0/r1/r2, call entry). PASS: "4" "24" "gc ok"
    ret=0x4D50B007.
  - native/mploader/loader.c reworked to two-var: resolves mpim + mpix archive vars (tokens
    0ce80fe808e80ce8 / ...17e8), guards (magic, flash_size, mpim 4-align, CRC32 match) and refuses to
    jump on any failure; copies ram_init from mpix, zeroes bss, applies two-bias relocs from the mpix
    offset table, r9=GOT, thumb entry, launch(api,heap_lo,heap_hi). Builds -> mploader.ev2i (1644 B).
  - store_var.py dry-run: mpim container 59304 B, mpix container 13438 B -- both < 65535 so the stock
    evo_usb 16-bit CBOR encoder handles them (no 32-bit CBOR needed). Store path ready.

DEVICE TEST READY (waits only on calc power-on). Sequence when calc returns:
  1. backup Arch84 fs; 2. store_var.py --store mpim.bin mpim ; mpix.bin mpix ; 3. install
  mploader.ev2i; 4. clean reboot -> EVOSETUP -> launch mploader -> ENTER. Expect screen: loader shows
  "CRC ok" + sizes, then on ENTER: "4", "24", "gc ok", "mp ret 4D50B007". Reboot hygiene throughout.
Image artifacts: arch84-mpflash/image/{mpim.bin,mpix.bin,mp2_image.h,libmp_app.so}.

================================================================================
2026-12-25  ***ON-DEVICE SUCCESS*** -- MicroPython boots hosted-in-flash (XIP)
================================================================================
First successful on-device boot of real MicroPython running from flash (XIP) via
the EVOKER raw-app loader. Screen showed, with the calc NEVER resetting:
  MicroPython (flash XIP) boot / A:pre-gc / B:gc_init ok / C:mp_init ok
  D:print ok            (print(2+2) compiled+executed; VM alive)
  mp ret 4D50B007       (clean return of the boot magic to the loader)

ROOT-CAUSE of the earlier hard-resets (found via source, fixed, verified):
  The loader took the interpreter heap window from the symbols &__heap_low /
  &__heap_high (app.ld). __heap_low = __bss_end is a SECTION symbol and gets the
  load bias; __heap_high = 0x1F000 is an ABSOLUTE symbol and evimg.py (line ~136,
  `if section == 0xfff1: continue`) deliberately does NOT emit a fixup for it, so
  it stays the raw 0x1F000 at runtime. EVOKER loads apps at a nonzero scratch
  base (observed scratch top ~0x201713A8, EVOSETUP base=0x201713B0), so at run
  time heap_lo ~= 0x20164638 while heap_hi stayed 0x1F000 -> heap_hi < heap_lo ->
  gc_init() memset across all RAM -> hard reset (port re-enumerated ACM0<->ACM1).
  The emulator never caught it: emu2 supplied its own correct heap region.

FIX (native/mploader/loader.c): the resident passes the correct, base-biased
  window as ENTRY ARGS -- run_ev2i (sdk/dynamic.S) calls the app with
  r0=api, r1=scratch_base, r2=heap_low, r3=heap_high (heap_high = scratch_base +
  APP_SCRATCH_SIZE 0x1F000). Loader now declares
  `int app_main(AppAPI*, void* scratch, void* heap_lo, void* heap_hi)` and uses
  heap_lo/heap_hi from the args; &__heap_* abandoned. Added an on-screen diag
  (mpim@, fl/ram/rel, rambase, heap lo/hi, sp) + a launch GUARD: refuses unless
  heap_lo < heap_hi, 0x2000 <= window <= 0x40000, and SP outside [rambase,heap_hi].
  Confirmed on device: heap lo/hi = 20164638 / 201713A8 (~51 KB), sp = 2009A738
  (external), verdict SAFE. mploader.ev2i now 1984 B installed in slot evpp.

RESULT: ~51 KB Python heap in flash-XIP mode (scratch bss region 0x10000..0x1F000
  minus ram_memsz 0x2290), vs tipython's ~21 KB. Heap ceiling in this app model
  is ~60 KB - ram_memsz; larger needs a bigger EVOKER scratch or a different map.

FOLLOW-UPS (not blocking):
  - stdout rendering: print(2+2)'s "4" did not appear on screen (mp_hal stdout
    draw cursor/position); the D: marker + clean mp_deinit + magic prove the VM
    ran. Wire mp_hal_stdout_tx_strn draw position so Python output is visible.
  - revert embed.c diagnostic halts (two wait_key) + markers back to the real
    smoke test (print(2+2); [1,2,3]*8; gc_collect; 'gc ok'); re-pack mpim/mpix.
  - then build a real REPL / run-arch84-from-flash path on top of this.

--- 2026-12-25 (later): FULL smoke test confirmed on device ---
After the heap fix, restored embed.c to the real smoke test and fixed stdout (the
console cursor had started at y=40, on top of the diagnostic markers -> output was
hidden; now starts y=20). Re-stored mpim(59162)/mpix(13352), clean reboot cycle,
EVOSETUP, launched MPLOADER. Diagnostic: heap lo/hi 20164638/201713A8, SAFE.
On-screen output (calc never reset, still ACM0):
  mp ret 4D50B007
  MicroPython flash XIP
  4                    <- print(2+2)
  arch84 native py
  24                   <- len([1,2,3]*8): heap ALLOCATION works
  gc ok                <- gc_collect() (reg-scanning GC) works in flash-XIP
M2 fully proven incl. working heap + GC. Only cosmetic nit: the loader's red
"mp ret <magic>" overlay at the top row clips the first interpreter output line
(offset the mp-ret draw, or clear before it / start stdout lower, to fix).
Next: M3 heap expansion (reclaim the unused 64KB image region for ~100KB heap),
then M4 (freeze Arch84 modules -> shell prompt).

================================================================================
2026-12-25  ***M3 DONE*** — heap expanded to 111 KB usable (on-device)
================================================================================
Reclaimed EVOKER's unused app image region. The resident reserves [scratch..+0x10000]
(64KB) for the app image, but our interpreter XIPs from flash — only the ~0x750-byte
loader lives there (bss_size=0, no live state above __image_end after launch). So the
loader now places the interpreter RAM seg + heap starting at align8(&__image_end)
instead of the resident heap_low (scratch+0x10000), running up to heap_high
(scratch+0x1F000). Guard additionally requires ev_heap_lo == ev_scratch+0x10000
(proves bss==0) and ram_base >= ev_scratch.
On device (never reset): rambase 20152AF8 (was 201623A8), heap lo/hi 20154D88/201713A8
= 0x1C620 (~114KB window), SAFE. Launch output:
  heap=111 KB    <- gc_info total (GC reserves ~3KB of the 114KB window)
  4
  90 0           <- 90 lists x[i]*250 held live (~90KB) + churn; stack-scanning GC ok
  gc ok
  free=111 KB
  mp ret 4D50B007
Validation (tools/emu2_heap.py, real interpreter in Unicorn, parameterized heap):
  114KB -> "90 0" PASS ; 51KB -> OOM after "4" (proves the workload discriminates).
  Peak C-stack depth during workload = 768 B (shallow; see M4 stack note).
Heap: ~51KB -> 111KB usable (>95KB scope target). vs tipython ~21KB = ~5.3x.
Loader now 2068 B (image 0x750, bss 0, 20 fixups). mpim 59514 / mpix 13352.

M4 stack note (advisor): we run on the OS task stack (external, SP ~0x2009A738),
size unknown. MICROPY_STACK_CHECK is OFF -> deep Python recursion could silently
corrupt OS RAM. Settle a stack limit (enable MICROPY_STACK_CHECK + mp_stack_set_limit)
before freezing Arch84. Normal workloads use <1KB, so M3 is unaffected.

================================================================================
2026-12-25  **M4 BLOCKER FOUND** — exceptions fault on the PIC build
================================================================================
emu2_heap.py exception test (1//0 / try-import / MemoryError) at 114 KB: prints
"heap=111 KB","4","ex test" then UC_ERR_READ_UNMAPPED. Every raise faults — this
is why the 51 KB run died instead of raising MemoryError, and it blocks any shell.

Fault site: mp_obj_exception_add_traceback (objexcept.c), at `ldr r0,[r4,#8]`
after GET_NATIVE_EXCEPTION. The macro compares type(self)->make_new against
&mp_obj_exception_make_new; if != it treats self as a subclass and does
r4=[self+16] then [r4+8] -> fault.
Traced regs at the compare: r2 (type->make_new)=0x8124dfd = mp_obj_int_make_new;
r3 (GOT &mp_obj_exception_make_new)=0x8124059 = correct. i.e. mp_obj_get_type(self)
returned mp_type_int, so add_traceback was handed a SMALL INT, not the exception.
Ruled out: the .so is correct (ZeroDivisionError.make_new=0x67c1=exception_make_new,
R_ARM_RELATIVE at 0x12e94); mk_mpimage2 ram_data at that field is also 0x67c1 and
biases to 0x8124059. So type structs & relocs are fine; the wrong VALUE (a small
int) is reaching the traceback recorder as the "exception". Root cause of the bad
operand still open (reloc on the raised obj? VM operand under PIC?). Normal code,
alloc, len(), 90 KB workload all work; only the raise path is broken.
Next: determine why the raised object is a small int (instrument mp_raise /
vm RAISE), fix, re-verify exceptions in emu, THEN resume M4 config/size work.

--------------------------------------------------------------------------------
2026-12-25  **M4 BLOCKER FIXED** — nlr_jump dead-store elimination
--------------------------------------------------------------------------------
Root cause (corrects the entry above — NOT PIC/reloc/VM): py/nlrthumb.c nlr_jump
had an EMPTY inline-asm clobber list. MP_NLR_JUMP_HEAD writes top->ret_val=val and
nlr_top=top->prev in C just before the asm; with no "memory" clobber and the fn
being NORETURN, GCC dead-store-eliminated BOTH. So after a longjmp the catcher read
an uninitialised nlr.ret_val (stack garbage ~ a small int) and nlr_top was never
popped. The garbage "exception" (a small int) reached mp_obj_exception_add_traceback
-> GET_NATIVE_EXCEPTION misclassified it (type=mp_type_int) -> bad deref -> fault.
Fix: add `: "memory"` to nlr_jump's asm clobber. Disasm now shows `str r0,[r3,#4]`
(ret_val) + `str r1,[r2,#12]` (nlr_top pop). Verified in emu @114KB:
  ex test / zde ok / imp ok / mem ok / after1-3 / loop 1000 (1000 raise-catch) /
  uncaught 1//0 -> full Traceback printed / recovered / gc ok / ret 4D50B007.
My own asms (embed.c gc_collect `stm`, loader.c launch) already had "memory" — ok.
NOTE: the image currently flashed on the calc still has the OLD nlr bug -> any
exception there crashes it. Reflash with the fixed build before further device use.

M4 survey facts (for size step): Arch84 needs SLICE(350 uses), bytearray(17),
min/max(7), set(2) -- all currently OFF -- plus FLOAT(36) and %(31). sys+gc imported
top-level (hard). __import__(9)+sys.modules(32): commands load/unload by name.
A84UI.PlainTerm + A84ST.MemStorage exist (text-mode shell may need NO ti_* shims,
only print/input). Check A84ST.pack5/unpack5 (40-bit) & adler(32-bit) -> may force
MPZ longint into the size budget. mpim headroom under 64KB is ~6KB, so a 3rd var for
frozen .rodata is likely once features are on.

Size-prep (confirmed 2026-12-25): pick_term try/excepts down to PlainTerm(), and
make_storage() falls back to MemStorage() -> first prompt + basic cmds need NO ti_*
shims, only print/input. longint is NOT needed (A84ST.pack5/unpack5 use float math
on purpose to avoid 40-bit big-ints) BUT that needs DOUBLE-precision float
(MICROPY_FLOAT_IMPL_DOUBLE; M33 FPU is single-only so doubles = software, sizeable)
and only on the storage path. adler() stays <2^16 (small-int safe). So measure two
configs: (a) first-prompt = +SLICE+BYTEARRAY+MIN_MAX+SET+gc+sys (no float);
(b) storage = (a)+double float. Likely a 3rd var once (b) is on.

--------------------------------------------------------------------------------
2026-12-25  M4 size measurement + var-layout decision
--------------------------------------------------------------------------------
Config (a) = first-prompt features ON: SLICE, BYTEARRAY, SET, MIN_MAX, PY_GC,
PY_SYS (mpconfigport.h). Clean rebuild, undefs=0, boots clean in emu (all exc
tests + features). Sizes:
  mpim (.text+.rodata) = 66079  -> OVER the 64 KB var cap by ~550 B
  .text   = 58824  (fits a var, ~6.7 KB headroom)
  .rodata =  7259  (tiny)
  ram_memsz = 10140
Config (b) = (a)+double float: REJECTED for M4/M5-default. Pulls in 35 unresolved
soft-float/libm syms (__aeabi_dadd, acos, ...) that -nostdlib omits, and .text
alone hits 66260. float lives only in storage/net/misc modules (A84ST/SW/NT/BM/
NC/VM...), NOT the core shell (A84SH/CD/FS/UI/KN). `%` in the shell is integer
modulo, so STR_OP_MODULO stays OFF. longint also not needed for M4.

DECISION: M4 = config (a) + split .rodata into a THIRD flash var.
  mpim = .text (XIP), mpir = .rodata (XIP, new), mpix = header+ram_init+relocs.
Each flash var now < 64 KB. Float/longint deferred to M5 (storage persist); prefer
MPZ longint (self-contained, no libgcc) over double float, and patch A84ST.pack5/
unpack5 to integer math then.

NEXT (3-var split implementation):
 1. mk_mpimage2: emit .rodata as its own blob (rodata_vbase/size); keep mpim=.text.
 2. Reloc classifier (mk + loader + emu): 3-way by stored value S ->
    .text range / .rodata range / ram range -> 3 bases. (.rodata ptrs currently
    fold into the flash bias; now need their own base.)
 3. loader: resolve a 3rd device var (mpir), add its base to the diagnostic +
    the reloc apply; CRC it like mpim.
 4. emu2/emu2_heap: map .rodata at its own base, apply 3-way relocs. Re-run exc
    + feature tests. Then real-loader test (emu2 won't exercise the new reloc code).
 5. Store mpim/mpir/mpix on device, install fixed loader, run. Reflash note: the
    calc image is pre-nlr-fix; this cycle replaces it with the exception-fixed build.

--------------------------------------------------------------------------------
2026-12-25  Frozen-size measurement -> architecture fork
--------------------------------------------------------------------------------
mpy-cross (existing binary, mpy v5) compiled ALL 60 modules (A84*.py+ARCH84.py)
with 0 failures. Sizes:
  total .mpy = 163170 B (~159 KB)   <- freezing everything = ~3 rodata vars
  largest single = A84TD 7256 B     <- no module near the 64 KB cap
  core subset (ARCH84,A84KN/SH/UI/FS/CD/PE/CP/SD/ST/CY/CZ/BL/PS/PM/AI) = 47716 B
Interpreter config(a): .text 58.8KB (fits), .rodata 7.3KB -> already needs 1 split.

Architecture options for getting Arch84 modules on-device:
 (1) Freeze CORE subset (~48 KB) -> 1 extra rodata var; first prompt works, but
     lazy commands (A84C*, etc.) still need a store to load from.
 (2) Freeze ALL (~159 KB) -> ~3 rodata flash vars; N-way reloc classifier.
 (3) Runtime .mpy import from a flash store (MICROPY_PERSISTENT_CODE_LOAD + a VFS
     reader over a flash region/archive vars). Interpreter stays minimal. MATCHES
     Arch84's existing design: A84CD already does lazy __import__ + evict/unload
     under memory pressure. Scales to all 60 + future growth; most infra.
Pending advisor input on the fork before building. (Heap is 111 KB; lazy working
set must fit alongside the VFS + bytecode.)

--------------------------------------------------------------------------------
2026-12-25  **Compiler OFF -> fits ONE var, no split** (advisor step 1)
--------------------------------------------------------------------------------
All Arch84 code ships as .mpy (no exec/eval/compile in the source), so set
MICROPY_ENABLE_COMPILER=0 + MICROPY_HELPER_REPL=0 and dropped do_str (embed.c now
a C-level alloc/gc smoke). Clean rebuild, undefs=0:
  mpim = 29922 B  (.text 25516 + .rodata 4406)  -> UNDER 64 KB, ~35 KB headroom
  (was 66079 with compiler on; saved ~36 KB, more than README's ~20 KB)
  ram_memsz = 5504
=> The 3-var .rodata split is NOT needed. Back to the simple 2-var format
(mpim + mpix). Modules load at runtime as a read-only .mpy PACK (option 3), which
matches Arch84's lazy __import__/evict. Plenty of room now to add double float.
Cost: no REPL / no running .py source on-device (fine; everything is .mpy).
Next: (2) add double float (MATH/CMATH/COMPLEX off, link -lgcc w/ matching -mcpu/
float-abi) since A84ST/A84AI have float consts parsed at .mpy LOAD time; (3) .mpy
pack loader: MICROPY_PERSISTENT_CODE_LOAD=1, mp_import_stat + mp_reader over pack,
match mpy-cross unicode flag, init mp_sys_path/argv; (4) input()+line editor.

--------------------------------------------------------------------------------
2026-12-25  Float (step 2) — in progress, toolchain friction
--------------------------------------------------------------------------------
Config: PY_BUILTINS_FLOAT=1, FLOAT_IMPL=DOUBLE, MATH/CMATH/COMPLEX=0. Removed
-fsingle-precision-constant from Makefile (would break pack5 exactness). Interp
with float builds: mpim ~34 KB (from 30 KB), still 1 var.
Soft-double runtime: devkitARM has NO v8-m.main libgcc multilib (driver falls to
ARMv4T base -> "conflicting CPU architectures"). Worked around by linking
.../thumb/v6-m/nofp/libgcc.a explicitly (v6-m thumb is a subset of v8-m.main; no
conflict). floor/fmod/pow compiled from lib/libm_dbl with PIC flags.
REMAINING: (a) 2 undefs scalbn+sqrt (add libm_dbl scalbn.c, sqrt.c);
(b) mk_mpimage2 asserts "reloc loc 0xa5ec not in RAM" -- a non-PIC libgcc/libm
object put a relocation in a read-only (flash) section, which the XIP split can't
fix up. Must identify the object/section and either compile it PIC or relocate it.
ALT (advisor fallback, maybe simpler): skip float for M4 by patching A84ST to not
use float consts (stub pack5/unpack5; M4 uses MemStorage so they're not called) +
fix A84AI's 1 float literal. Then float/longint is an M5 decision. Revisit vs the
freeze-vs-pack choice (boot speed).

--------------------------------------------------------------------------------
2026-12-25  **Float (step 2) DONE** — double works, one var, no .text relocs
--------------------------------------------------------------------------------
Resolved the toolchain friction:
 - Link v6-m/nofp libgcc explicitly (devkitARM has no v8-m.main multilib; v6-m
   thumb is a subset of v8-m.main, no arch conflict).
 - Compile floor/fmod/pow/scalbn/sqrt from lib/libm_dbl with our PIC flags.
 - Only 1 .text reloc existed, in libgcc __aeabi_ddiv. Arch84 never divides
   doubles (0 `/` in AST; unpack5 multiplies by reciprocal), so override it with
   a PIC float_stubs.c (ports/minimal/float_stubs.c) returning NaN, linked before
   libgcc so its ddiv object isn't pulled. -> 0 .text relocs.
Result: undefs=0, mpim=44736 B (1 var, ~20 KB headroom), emu prints "float ok"
(the 2^40 pack5/unpack5 exactness check passes -> double precision correct,
-fsingle-precision-constant removal confirmed working).
Build recipe now: objs + float_stubs.o + libm_{floor,fmod,pow,scalbn,sqrt}.o then
the v6-m libgcc.a; link flags include -mthumb -mcpu=cortex-m33+nodsp -mfloat-abi=soft.

Advisor steps 1 (compiler off) + 2 (float) DONE. Next: step 3 = .mpy pack loader
(PERSISTENT_CODE_LOAD, mp_reader over the pack, mp_import_stat, sys.path/argv).
Open design q (boot speed): flash-pack (simple, no I/O so faster than tipython)
vs freeze hot core (fastest, more loader work) — measure load cost once loader exists.

--------------------------------------------------------------------------------
2026-12-25  **Step 3: flash-pack .mpy loader — CODE WRITTEN, not yet built/tested**
--------------------------------------------------------------------------------
User chose flash-pack (vs freeze). Implemented (all durable, NOT yet compiled):
 - ports/minimal/pack.c (NEW): mp_import_stat + mp_reader_new_file over a
   memory-mapped pack. Format 'APK1': u32 magic, u32 count, count x
   {u32 name_off,name_len,data_off,data_len}, names, .mpy blobs (offsets from
   base). arch84_set_pack(base) sets the base. Uses mp_reader_new_mem(.,.,.,0)
   so flash bytes are never GC-freed.
 - mpconfigport.h: +MICROPY_PERSISTENT_CODE_LOAD(1), +MICROPY_HAS_FILE_READER(1)
   (forced on w/o READER_POSIX so reader.c's open() path isn't compiled),
   +MICROPY_PY_BUILTINS_STR_UNICODE(1). The unicode flag is REQUIRED: the stock
   mpy-cross emits .mpy feature byte 0x02 = bit1(STR_UNICODE)=1; MPY_FEATURE_FLAGS
   must match or every module is rejected "incompatible .mpy". (bit0
   CACHE_MAP_LOOKUP=0 on both; small_int_bits 31 matches our 32-bit mp_int_t.)
 - embed.c: mp_app_entry now (api,heap_lo,heap_hi,PACK_BASE) 4th arg; calls
   arch84_set_pack(pack_base); appends "" to mp_sys_path; then a real import test
   (mp_import_name "boot" -> read X) wrapped in nlr, prints "imp X=42" or
   "imp FAIL: <traceback>". Removed embed's old NO_EXIST mp_import_stat stub
   (pack.c owns it now); kept mp_lexer_new_from_file stub.
 - tools/mk_pack.py (NEW): builds the pack from NAME.mpy=path args.

IMPORTANT build detail learned: ports/minimal/Makefile defaults CROSS=0 (POSIX
-m32!). The device build must be `make CROSS=1 COPT="-fpic -msingle-pic-base
-mpic-register=r9 -mno-pic-data-is-text-relative -fvisibility=hidden"` so ALL
port .o are PIC (CFLAGS_CORTEX_M4 in the CROSS=1 branch is correct). pack.c +
float_stubs.c are compiled manually with the same PIC flags (not in SRC_C).

REMAINING (next turn):
 1. boot.py = "X = 7 * 6"; mpy-cross -> boot.mpy; mk_pack.py pack.bin boot.mpy=...
 2. Rebuild port (config changed -> make clean; make CROSS=1 COPT=...). Compile
    pack.o, float_stubs.o, libm_{floor,fmod,pow,scalbn,sqrt}.o PIC. Link objs +
    pack.o + float_stubs.o + libm*.o + v6-m libgcc.a. (persistentcode.o now
    compiled; expect new undefs maybe from unicode path -- resolve.)
 3. mk_mpimage2 -> mpim/mpix (watch size w/ unicode+persistentcode added).
 4. emu2_heap: map pack.bin at a 4-aligned addr, pass as r3 (4th arg). Expect
    "imp X=42". Measure .mpy load cost (cycles) for the boot-speed answer.
 5. Then scale: compile the ~16 core A84 modules to .mpy, pack them (<64KB=1 var),
    test lazy import. Device loader (step 5): resolve pack var, pass base as r3.

--------------------------------------------------------------------------------
2026-12-25  **Step 3 loader PROVEN in emu: "imp X=42" from the flash pack**
--------------------------------------------------------------------------------
Built & ran: a .mpy module loaded from the read-only flash pack through the REAL
import machinery (mp_import_stat -> mp_reader_new_file -> mp_raw_code_load ->
execute), set X=7*6, read back = 42. Clean magic return, 111 KB heap, peak stack
912 B. mpim=65496 B (1 var, ~40 B slack -- tight).
Bugs fixed en route (advisor):
 - mp_sys_path/argv not inited by mp_init in 1.13 -> must mp_obj_list_init() them
   before append (ports do this; my grep missed it). Was crashing in a NULL list
   append (R0=4, no output) -- NOT a config/toolchain regression.
 - emu2_heap ABNORMAL EXIT now prints .so offsets (PC-FLASH_BASE+flash_vbase).
 - Build: make needs CROSS=1 CROSS_COMPILE=/opt/devkitpro/devkitARM/bin/arm-none-eabi-
   (bare system arm-none-eabi-gcc lacks newlib stdint.h).
 - Size note corrected: the earlier 30/44.7 KB builds were small only because
   --gc-sections dropped the VM/import/builtins (embed.c never referenced them).
   mp_import_name pulls them back -> ~65 KB is the true size. NO 20 KB headroom.

CONFIRMED ddiv limitation: the NaN __aeabi_ddiv stub breaks FLOAT CONSTANT PARSE
(mp_parse_num_decimal divides by 10^n; "0.5" -> 5/10 -> NaN). boot.py "Y=int(0.5*84)"
-> "ValueError: can't convert NaN to int" AT IMPORT (module-level float arith).
A84ST/A84AI keep float consts inside functions, so they should still IMPORT (NaN
consts unused until pack5/unpack5 run). But correctness needs a REAL ddiv. NEXT:
implement a correct PIC __aeabi_ddiv (IEEE binary64 restoring division, no reloc),
validate vs host in emu, then re-test boot.py Y==42.

--------------------------------------------------------------------------------
2026-12-25  **Real __aeabi_ddiv DONE + full float import path PROVEN**
--------------------------------------------------------------------------------
Replaced the NaN ddiv stub with a correct PIC IEEE-754 binary64 division
(float_stubs.c): pure integer long-division (compare-then-shift, 55 iters ->
floor(ma*2^54/mb)), round-half-even, subnormal + Inf/NaN/zero cases. Validated
on the host (tools/test_ddiv.c) bit-exact vs native `/` over 30,000,000 random
values + Arch84 constants: fails=0. Early bug (shift-before-compare + 54 iters)
caught by the host test. Emu: boot.py "Y=int(0.5*84)" -> "imp X=42 Y=42" (0.5
parsed from .mpy correctly). Float is now fully correct for pack5/unpack5 too.

SIZE now the blocker: real ddiv pushed mpim to 66296 B (> 64 KB by 760 B). The
prompt (step 4) will add more. Must split or reclaim. See size investigation.

--------------------------------------------------------------------------------
2026-12-25  **Step 3 COMPLETE in emu. Size-split is the next sub-project.**
--------------------------------------------------------------------------------
Known-good state: loader + float + real ddiv all work. emu: "imp X=42 Y=42",
VERDICT PASS, 111 KB heap. mpim = 66296 B = .text(60888) + .rodata(5408).
Over one 64 KB var by 760 B. (STR_UNICODE=0 does NOT help -- gc-sections already
drops unused unicode code; and it breaks .mpy compat. Kept STR_UNICODE=1.)

SIZE-SPLIT options (pick next turn; .text alone = 60888 fits one var):
 A. Move .rodata out of the XIP flash blob into the RAM image. My link is
    `gcc -shared` (NOT the Makefile's stm32f405.ld, which is only for the unused
    firmware.elf), so ld's default -shared script places .rodata in the RX LOAD
    segment -> mpim. Need a custom -shared linker script that puts *(.rodata*) in
    the RW segment (with .data), then mk_mpimage2 puts it in ram_init
    automatically and mpim becomes .text-only (~61 KB). RISK: any PC-relative
    .rodata refs would break; must emu-test "imp X=42 Y=42" after. Costs ~5 KB RAM
    (fine vs 111 KB heap). This is the "3-var .rodata split" noted earlier, but
    simpler (rodata -> RAM, no 2nd flash var).
 B. Two flash vars for .text if it ever exceeds 64 KB: harder (XIP code must be
    contiguous across vars -> loader must place them adjacent). Avoid unless A
    is impossible.
 Recommend A.

THEN (phase 2, real Arch84): compile the ~16 core A84 modules to .mpy (stock
mpy-cross, unicode ON), mk_pack them into one pack var (<64 KB), test lazy import
+ first-prompt module set in emu; measure .mpy load cost (the boot-speed answer).
Device loader step 5: resolve the pack var + pass base as r3 (4th arg); also the
mpim/mpix two-var-aware flashing.

STILL PENDING: reflash calc with the exception-fixed build (current on-device
image has the OLD nlr bug). MICROPY_STACK_CHECK + mp_stack_set_limit (peak stack
seen in emu now 912 B; real nested imports go deeper).

--------------------------------------------------------------------------------
2026-12-25  **Size split DONE (.rodata -> RAM). Interpreter fits one flash var.**
--------------------------------------------------------------------------------
Implemented option A in tools/mk_mpimage2.py (packer-only, no .so rebuild):
 - mpim = .text ONLY (60888 B, ~4.6 KB headroom under 64 KB).
 - .rodata (5408 B) is appended to the RAM image; the 447 R_ARM_RELATIVE relocs
   pointing into .rodata are re-targeted to the new RAM address (ro_new, 8-aligned
   after bss). .text-pointing relocs (347) stay flash.
 - ram materialized as [data | bss-zeros | rodata]; ram_filesz==ram_memsz.
 - mpix = 20788 B (< 64 KB). emu: "imp X=42 Y=42" PASS -> NO PC-relative .rodata
   refs; the full-PIC flags (-mno-pic-data-is-text-relative) keep .rodata
   GOT/reloc-addressed, so moving it is safe.
Confirms the whole step-3 build (loader + float + real ddiv) fits on-device now,
with room for the prompt. emu2_heap needed NO change (it copies ram_filesz and
re-biases by range).

NEXT PHASE (real Arch84): compile core A84 modules to .mpy (stock mpy-cross,
unicode ON), pack <64 KB, import through the real machinery, measure .mpy load
cost (boot-speed answer). Then step 4 prompt (INPUT), device loader (resolve pack
var + pass base as r3), reflash with the exception-fixed image.

--------------------------------------------------------------------------------
2026-12-25  **REAL Arch84 module imports: "A84FS v=0.0.7"**
--------------------------------------------------------------------------------
Imported the actual A84FS.py (462 lines, 5264 B .mpy) from the flash pack and
read its VERSION. Its module-level `try: import ti_system/time` fallbacks worked
(both missing -> ImportError caught -> fallback path). Import cost ~8 KB heap
(free 111->103 KB). Proves the loader on real code: lazy-import fallbacks,
strings, module-level exec all fine. mpim still 60888 (one var).
NEXT: measure .mpy load cost (cycles) for the boot-speed answer; then the full
first-boot import chain (ARCH84 -> A84CD/CE/CZ/FS/ST/UI, lazy). Closure may
exceed 64 KB -> multi-var pack + device loader that resolves N pack vars.

--------------------------------------------------------------------------------
2026-12-25  **Load-cost measured (boot-speed answer)**
--------------------------------------------------------------------------------
emu2_heap MEASURE=1 instruction counts (UC_HOOK_CODE):
  baseline (boot+mp_init+gc, no import) : 692,861 instr
  + import A84FS (5264 B .mpy, 462 LOC) : 1,450,942 instr
  => A84FS import cost ~= 758,000 instructions, ZERO file I/O (pack is
     memory-mapped flash; only mp_raw_code_load parse+reloc).
At a typical Cortex-M clock this is ~10-20 ms/module; a ~16-module first boot is
< ~0.5 s. This is the key contrast with tipython's slow .mpy (that was TI
file-store I/O, which the flash pack eliminates). If a module ever feels slow,
freezing the hot core (bytecode runs from flash, zero per-import parse) remains
an option, but the pack is already fast. Answered the user's .mpy boot-speed
concern with numbers.

--------------------------------------------------------------------------------
2026-12-25  **ARCH84 BOOTS in flash MicroPython (emu)!**
--------------------------------------------------------------------------------
Packed the 13-module boot closure (45 KB, one var), enabled input() + a custom
no-VT100 mp_hal_readline (arch84_readline) fed by scripted stdin, and imported
ARCH84 (runs main()->boot). Emu output:
  Arch84 0.0.7 booting
  [OK] Created new filesystem / Checked system files / Mounted VFS root
  [OK] Loaded history / Ran /etc/profile / .profile / .ashrc
  [OK] Reached target Shell
  arch84 login: evo (auto)
  terminal error: NameError('name not defined',)   <-- at the prompt
  [boot returned]  (ret 0x4d50b007, clean)  free=46 KB, peak stack 2480 B
So the FULL boot path runs (VFS, rc scripts, shell target, login). One NameError
at the prompt (greet/prompt/readline/echo path); TERSE reporting hides the name.
Debugging with ERROR_REPORTING=NORMAL to reveal it. Boot closure = A84CD CE CP CZ
FS GX KN PE SD SH ST UI + ARCH84. mpim 60888 (one var), free 46 KB after boot.

--------------------------------------------------------------------------------
2026-12-25  **Arch84 shell RUNS REAL COMMANDS in flash (emu) — M4 done**
--------------------------------------------------------------------------------
Root cause of the earlier prompt NameError: input() was never compiled in. The
build/ dir was stale (make clean wasn't fully regenerating), and a true clean
rebuild exposed that modbuiltins.c failed to compile -- MICROPY_PY_BUILTINS_INPUT
needs mp_hal_readline declared, and our custom arch84_readline had no visible
prototype (implicit-decl = error). Fix: forward-declare `struct _vstr_t;` then
`int arch84_readline(struct _vstr_t*, const char*);` before the macro in
mpconfigport.h. (Lesson: always `make -C micropython/ports/minimal` and never hide its output;
grep the log for 'error:'. make exits 2 on the unused firmware.elf link only AFTER
all .o compile -- verify that in the log, don't assume.)
Full boot + command session (scripted stdin -> input()):
  [evo@arch84 ~]$ pwd            -> /home/evo
  [evo@arch84 ~]$ ls /           -> bin boot dev etc home proc root run tmp usr var
  [evo@arch84 ~]$ mkdir /home/evo/demo
  [evo@arch84 ~]$ ls /home/evo   -> demo/      (mkdir persisted)
  [evo@arch84 ~]$ echo hello-from-flash -> hello-from-flash
  [evo@arch84 ~]$ exit           -> ImportError A84CY (A84SW's dep, not packed)
Builtin cmds (A84CD COMMANDS: help clear pwd ls cd mkdir touch cat echo) all work
with the 13-module boot pack. Lazy cmds import their module (A84CD.LAZY); exit ->
A84SW -> A84CY. mpim 61672 (+input), free 46 KB after boot, peak stack 3424 B.
Custom mp_hal_readline (arch84_readline) reads scripted stdin, EOF->CHAR_CTRL_D.
Remaining: pack A84CY for clean exit; real key->ASCII on device; multi-var pack
for the full 60-module command set; reflash device with exception-fixed build.

--------------------------------------------------------------------------------
2026-12-25  **M4 CORE shell runs in emu (NOT full M4): boots, runs builtin cmds, clean exit**
--------------------------------------------------------------------------------
Full session, scripted stdin -> input() -> shell:
  [evo@arch84 ~]$ pwd   -> /home/evo
  [evo@arch84 ~]$ ls /  -> bin boot dev etc home proc root run tmp usr var
  [evo@arch84 ~]$ mkdir /home/evo/demo ; ls /home/evo -> demo/
  [evo@arch84 ~]$ echo hello-from-flash -> hello-from-flash
  [evo@arch84 ~]$ exit
  [  OK  ] Saved command history / Synced filesystem / Reached target Shutdown
mpim 64044 B (fits ONE 64 KB var), free 46 KB after boot, peak C stack 3856 B.
Config added this session: CPYTHON_COMPAT=1 (str.encode/decode, used 12-13x),
LONGINT_IMPL=LONGLONG (checksum = (b<<16)|a overflows 31-bit small int; MPZ was
correct but 67032 B > 64 KB, LONGLONG is 64044 B). Needed with LONGLONG:
  - strtoll.c (new): minimal strtoll/strtoull, -nostdlib, PIC, no .rodata.
  - Makefile freeze flag -mlongint-impl=none -> longlong (frozentest.mpy guard).
  - py/objint_longlong.c PATCH: add float-rhs promotion in mp_obj_int_binary_op
    (mirrors objint_mpz.c). Stock longlong delegates float to extra_cases, which
    doesn't handle float -> "unsupported type for operator" on checksum()+0.5.
Arch84 stores data as TI float-lists: packs ints into double mantissas
(hi*1048576.0+lo, range 2^40), so FLOAT_IMPL_DOUBLE is mandatory (69 float lits).
Boot/exit pack = 18 .mpy in one pack var (55244 B): 13 boot-closure + A84SW A84CY
A84BL A84BM A84CG (exit's closure). Builtin cmds (help clear pwd ls cd mkdir touch
cat echo) need no extra module; lazy cmds import their module from the flash pack.
Next: MICROPY_STACK_CHECK + limit (peak 3856 B, no check yet -- do before device);
device loader (resolve var, pass pack base as r3, flash two-var mpim/mpix + pack;
multi-var for full 60-module 159 KB set); real key->ASCII input; reflash device
with exception-fixed build. mpy-cross small_int_bits stays 31 -> .mpy compat intact.

--------------------------------------------------------------------------------
2026-12-25  Correction + feature scan (do not overclaim M4)
--------------------------------------------------------------------------------
"M4 core shell" != M4. Still OUTSTANDING (advisor): ti_system/ti_draw shims,
`time`, PERSISTENCE, and key input. make_storage() returns MemStorage() here
because _ti (ti_system) is None -> storage is IN-MEMORY, lost on restart. The
"Synced filesystem" line does NOT prove persistence. Real persistence needs
ti_system store_list/recall_list shims (-> ListStore) or flash-backed storage.
The user specifically asked about TI modules + lists: that work is not done.

AST feature scan over all 60 modules (for a single config pass later):
  - true-divide `/`: 0 uses  -> longlong has no true-div case, but it's never hit.
  - `**` power: 0 uses       -> libm_pow is dead; stub it to reclaim mpim space.
  - string-format `"%..." % x`: 3 uses (A84PF proc tools, A84PM pacman) -> need
    MICROPY_PY_BUILTINS_STR_OP_MODULO=1 for those lazy commands (not boot).
  - str/list `.count(`: 4 uses (A84ED A84PF A84PB A84KN) -> if any on str, need
    MICROPY_PY_BUILTINS_STR_COUNT=1 (boot ran, so A84KN's is list or unreached).
  - integer `%` (checksum %65521 etc.): works (numeric, not STR_OP_MODULO).

Blocks flashing (next, needs device): (a) stack limit now 6 KB not 12 KB
(smaller = safer until measured); MEASURE real app-stack via loader SP diag /
PSPLIM. (b) on-device loader must make the 4-ARG call (r3 = pack base) and
resolve+validate the pack var ('APK1' magic/size, pass 0 if missing) -- the
current device loader is 3-arg, so r3 would be garbage and pack_find would read
a wild pointer. Install loader+mpim+mpix+pack as ONE set. First device test can
reuse THIS scripted-stdin build (no key input, known output) to validate pack,
loader, stack and the exception fix on hardware.
mpim headroom: only ~1356 B (64180 of 65536) -- measure with nm -S --size-sort
before adding shims; stub libm_pow first.

Tooling: `arch84-mpflash/tools/build_flash.sh` — one-shot `set -e` build
(cleans stale outputs, compiles the 18-module .mpy pack from evo_usb_py, builds
the port, links, validates no error/undef/over-64KB, emulates). Use it for every
build; it prevents the stale-image "passes on old binary" trap hit 3x this session.

--------------------------------------------------------------------------------
2026-12-25  Loader prepped for the flash pack (4-arg entry) — device-independent
--------------------------------------------------------------------------------
native/mploader/loader.c now makes the 4-ARG entry call (api, heap_lo, heap_hi,
pack_base) matching embed.c's mp_app_entry. Changes: mp_entry_fn typedef +4th arg;
launch() takes pack, loads it into r3 after the 8-align push (r10 holds it across
blx); app_main resolves var "mpip" (tokens {0C E8,0F E8,08 E8,0F E8}), validates
flash range + 'APK1' magic (0x314B5041), passes 0 if absent/bad (no wild read);
added a "pack/no pack" diagnostic line. Rebuilt with build_app.py (cortex-m33+
nodsp -mword-relocations) -> mploader.ev2i 2148 B (was 1984), compiles exit 0.
NOT yet flash-tested (no loader emulator) -- validated only against the proven
emu r3=pack_base contract. STILL TODO on the deploy side before a device test:
the deploy/USB tool must WRITE the pack as archive var "mpip" (alongside mpim/
mpix). Then flash loader+mpim+mpix+mpip as one set and run the scripted-stdin
build on hardware (also: measure real app-stack, tune APP_STACK_LIMIT).

--------------------------------------------------------------------------------
2026-12-25  Reclaimed ~2.4 KB mpim: pow stub (device-independent)
--------------------------------------------------------------------------------
nm -S showed libm pow() was 2520 B -- the biggest leaf in the image. Arch84 uses
no `**` and no exponent float literals, and the only static callers (parsenum
10^exp, round 10^ndigits, objfloat **) that are reachable pass INTEGER exponents.
Replaced lib/libm_dbl/pow.c with ports/minimal/pow_stub.c: binary-exponentiation
pow for integer y (exact enough for 10^exp / round), NaN for fractional y (never
used). pow now 140 B. mpim 64172 -> 61288 B; headroom ~4.2 KB (was ~1.3 KB) for
the TI shims. build_flash.sh compiles pow_stub.c -> libm_pow.o. Emu still PASSes
clean (float-list storage exercises the integer-exp paths), so float is intact.
If a future command needs real fractional pow, restore lib/libm_dbl/pow.c.

**Device test procedure:** see `docs/DEVICE_FLASH_CHECKLIST.md` — exact
ordered steps to store mpim/mpix/mpip, install the loader, measure the stack, and
the expected on-screen output. The raw-binary var store is the one piece that is
NOT a committed script and must be done carefully with read-back (device-blocked).

2026-12-25 heartbeat: interactive key input is ALSO device-blocked -- evo_api.h
documents only a partial EVOKER scancode set (arrows/enter/clear/modifiers/F/digits);
letter scancodes are undocumented and must be harvested on-device before a
scancode->ASCII keymap can be written. Recorded the harvest plan in
docs/DEVICE_FLASH_CHECKLIST.md. All remaining steps now need the calculator.

2026-12-25 heartbeat: raw-binary var store is now a committed script.
arch84-mpflash/tools/store_mpvars.py wraps the proven installer path
(install._binary_container + store_archive_container type 15 -- same method that
stored xipf/xipg/mpim/mpix) to store mpim/mpix/mpip; dry-run by default, --store
to write. Dry run verified: tokens match the loader exactly, containers
61366/21334/55922 B (all <64 KB), pre-validates before any write. Removes the
last PC-side blocker; the device flash is now one command. Still needs the user
+ device to actually run (--store).

2026-12-25 heartbeat: audited the flash procedure, fixed a DANGEROUS error
and finished scripting it. (1) Checklist step 1 wrongly used `a84backup.py
after-clear` as the pre-flash backup -- after-clear is the POST-clear restore
(re-upload); the pre-flash backup is `a84backup.py backup` (default). Fixed.
(2) Committed arch84-mpflash/tools/install_loader.py (mirrors the scratchpad
install_app.py): installs mploader.ev2i via install.install_app with an EXPLICIT
slot so list_files never runs; dry-run default, --install to write. Dry run OK
(finds the 2148 B loader, slot evpp). The device flash is now fully reproducible
from committed scripts: store_mpvars.py --store ; install_loader.py --install ;
reboot; launch. All three dry-run-safe.

--------------------------------------------------------------------------------
2026-12-25  PERSISTENCE finding: the EVOKER sandbox answers the TI-modules question
--------------------------------------------------------------------------------
Read the full AppAPI (Downloads/rEVOluTIon/api/evo_api.h). The raw-app sandbox a
flash build runs in exposes ONLY these persistence calls:
  save_write(slot,data,len)  slots 0..3, <=256 B each, persisted in PS
  save_read(slot,data,len) / save_size(slot)
  => 4 x 256 B = 1 KB TOTAL persistent storage. No flash-write, no archive-var
     write, and crucially NO TI-OS list-variable API (no store_list/recall_list).
  ensure_persistent/checkpoint are legacy no-ops.

IMPLICATION (overturns an earlier note): a ti_system store_list/recall_list shim
is a DEAD END in the flash build -- there is no TI-OS list API in the sandbox for
it to call. tipython had store_list only because it ran INSIDE TI-OS Python; the
EVOKER flash app does not. So the flash build CANNOT persist a full Arch84
filesystem the way tipython did. That is the real tradeoff for the 111 KB heap.
Persistence options for the flash build:
  (a) in-memory per session (current MemStorage) -- fs lost on exit; OR
  (b) a small <=1 KB state blob (settings / a compact index) in a save slot via
      save_write, with the bulk fs in-memory.
Full-fs persistence would need a mechanism the AppAPI doesn't offer (e.g. the
resident writing an archive var on the app's behalf) -- out of scope now.

Other AppAPI capabilities confirmed, for later:
  - time module IS feasible: get_time(h,m), ticks() (monotonic ms), set_time.
  - key input: digit + control scancodes are in the header (K_D0..9 = 33,34,26,
    18,35,27,19,36,28,20; arrows/enter/clear/alpha/2nd/del/F1-5). LETTER scancodes
    still absent -> must be harvested on device (see earlier entry).

--------------------------------------------------------------------------------
2026-12-25  CORRECTION: persistence is NOT a dead end -- firmware archive write exists
--------------------------------------------------------------------------------
The earlier "sandbox gives only 1 KB" conclusion was WRONG: it only looked at the
public AppAPI. Reading the EVOKER SDK resident source shows the real capability:
  * evoker/sdk/save_ps.S api_save_write: the slot<4 / len<=256 caps are HARDCODED
    POLICY checks; it then calls fw_call_ps_set(uid_lo,uid_hi,len,src,flags) -- a
    general firmware persistent-storage routine. The 1 KB limit is the API's, not
    the hardware's.
  * evoker/sdk/persistence.S: a FULL on-device archive-var writer --
    fw_call_archive_create + fw_call_archive_write (FW_OFF_ARCHIVE_WRITE=44 via
    resolver.S) + persist_remove_archive. This is how EVOKER persists Python
    AppVars to the archive (flash) on the calc, the same record format
    store_mpvars.py writes over USB.

=> The flash build CAN have real persistence that survives power-off AND RAM
   clear (archive = flash). Mechanism / design (NOT yet built):
   1. Our loader (mploader) is an EVOKER app built with the SDK, so it links
      resolver.S and can call fw_call_archive_write/create/ps_set itself.
   2. Pass the interpreter an EXTENDED api table (superset of AppAPI) with
      archive_write/archive_create/ps_set trampolines the loader resolves. The
      resident stays UNMODIFIED (public jailbreak) -- only our loader + the
      interpreter change.
   3. A C storage backend in the port implements store_list/recall_list-equivalent
      (or a direct fs blob writer) over those trampolines; Arch84 make_storage()
      binds to it instead of MemStorage. Decide the on-device var layout (one
      AppVar per fs block, like tipython's list blocks, or one packed blob).
   TODO: verify build_app.py links the SDK resolver for our loader; confirm the
   fw_call_* ABI (args/return) from resolver.S; size/erase-granularity of archive
   writes; GC/defrag interaction (persistence.S passes "allow GC if needed").
   Simpler interim: RAM-survives-relaunch store (needs a RAM region the resident
   preserves across app exit) -> survives until RAM clear only. Archive is better.

--------------------------------------------------------------------------------
2026-12-26  ARCHIVE PERSISTENCE — full design spec (ABI confirmed, ready to build)
--------------------------------------------------------------------------------
Confirmed the firmware archive-write ABI from the EVOKER SDK source so real
flash persistence (survives power-off AND RAM clear) can be built. NOT yet
implemented; this is the complete spec. The byte layout can only be verified on
device (no loader emulator; loader not flash-tested), so build each layer to
COMPILE + keep the emu PASS, and verify archive correctness on hardware with Eli.

== Firmware ABI (from evoker/sdk/persistence.S + resolver.S; AAPCS, args r0-r3+stack) ==
  archive_lookup(cls, name, nameBytes) -> handle (0 if none)
  archive_describe(handle, u32 out[16]) ; var bytes flash addr = out[9]+out[7]
  archive_retire(cls, name, nameBytes, flags)
  archive_create(cls, name, nameBytes, totalLen, innerOff, allowGC, info)   [7 args]
  archive_write (cls, name, nameBytes, offset, src, len)                    [6 args]
  Record layout (copy persist_copy_ram_to_archive EXACTLY): create with
  innerOff=8, allowGC=1, info=0, totalLen=L(inner body len); then
  write(off=0, prefix8, 8) + write(off=8, body, L). prefix8 = 01 00 00 00 01
  <class> 00 00 (class byte at [5]). class = 0x11 (legacy; matches the loader's
  read class lk(0x11,...)).

== ROM addresses, OS 7.1.0.4421 (profiles.py profile w/ lookup=0x15B42D, matches
   loader's existing hardcodes). OR-in 1 for thumb when casting to fn ptr: ==
  archive_lookup=0x15B42D  archive_describe=0x103D3D  archive_retire=0x103F99
  archive_create=0x1039B1  archive_write=0x10405D     (ps_set=0x1629B1 if PS wanted)
  NOTE multi-OS robustness later: use SDK resolver (fw_resolve+fw_slots) instead of
  hardcoding; loader currently hardcodes lookup/desc, so stay consistent for now.

== Layer 1 — loader (native/mploader/loader.c): extended api ==
  Shared struct (new header, e.g. native/mploader/evo_api_ext.h, also included by
  embed.c):
    typedef struct { AppAPI base; u32 ext_magic; /* 'AX84'=0x34385841 */
      int (*ar_lookup)(unsigned,const void*,unsigned);
      int (*ar_desc)(int,void*);
      int (*ar_retire)(unsigned,const void*,unsigned,int);
      int (*ar_create)(unsigned,const void*,unsigned,unsigned,unsigned,int,int);
      int (*ar_write)(unsigned,const void*,unsigned,unsigned,const void*,unsigned);
    } AppAPIExt;
  In app_main: static AppAPIExt ext;  ext.base = *api;  ext.ext_magic = 0x34385841;
  set the 5 fn ptrs to the ROM addrs|1; pass &ext (NOT api) as the entry's 1st arg.
  Safe: `base` is first member so (AppAPI*)&ext->clear etc. still work; `static`
  lives in the loader image below __image_end (preserved; interpreter heap starts
  at __image_end). Backward-compatible with the current interpreter (ignores ext).

== Layer 2 — embed.c: C save/load over the ext api ==
  Cast g_api to AppAPIExt*; if ext_magic != 'AX84' -> no persistence (emu / old
  loader) -> Python falls back to MemStorage. Provide:
    int  arch84_persist_save(const u8 *blob, u32 len);  // retire+create+write "arfs"
    int  arch84_persist_load(const u8 **out, u32 *len); // lookup+desc -> flash ptr
  Var name "arfs" tokens (a=0,r=17,f=5,s=18 as 0xE8<idx>, LE 16-bit):
    {0x00,0xE8, 0x11,0xE8, 0x05,0xE8, 0x12,0xE8}. class 0x11, 8-byte name.
  save: ar_retire(0x11,nm,8,0); ar_create(0x11,nm,8, L, 8,1,0);
        ar_write(0x11,nm,8, 0, prefix8, 8); ar_write(0x11,nm,8, 8, blob, L).
  load: h=ar_lookup(0x11,nm,8); if !h ->none; ar_desc(h,info);
        base=info[9]+info[7]; blob at base+8 (skip prefix); len from the record
        (store our own u32 len at blob[0..3] to be safe, or derive from desc).
  Guard every ar_* call behind the magic check; keep emu build (no ext) working.

== Layer 3 — Python C-shim (new builtin module, e.g. `_arfs`) ==
  mp functions _arfs.save(bytes)->int, _arfs.load()->bytes|None wrapping the embed.c
  funcs. Register in mpconfigport / the frozen manifest. Keep it tiny.

== Layer 4 — Arch84 (MAIN Arch84 repo, not this worktree): make_storage() ==
  An ArchiveStorage backend: on mount, _arfs.load() -> deserialize fs (fall back to
  empty if None); on sync/flush/unmount, serialize whole fs -> _arfs.save(blob).
  v1 = ONE packed blob (simplest; whole-fs rewrite per save; fine for a small calc
  fs). v2 later = per-block AppVars (evoa..evoz style) to avoid full rewrites.
  make_storage() picks ArchiveStorage when _arfs present+working, else MemStorage.

== Build/verify plan (incremental, each step independently checkable) ==
  1. Add evo_api_ext.h + loader change; rebuild loader (build_app.py) -> compiles,
     mploader.ev2i size noted. (No reinstall; calc is held.)
  2. embed.c save/load + shim; rebuild flash image (tools/build_flash.sh) -> emu
     PASS (archive path dormant: no ext magic in emu).
  3. Arch84 ArchiveStorage in the main repo; freeze; emu PASS (MemStorage fallback).
  4. ON DEVICE (with Eli, charged): flash, save a file, power-cycle / RAM-clear,
     reboot+EVOSETUP+relaunch, confirm the file persists. This verifies the byte
     layout — the one thing untestable off-device.

  --- 2026-12-26 UPDATE: record layout VERIFIED on host (no device needed) ---
  Re-read persistence.S (persist_copy_ram_to_archive, lines 204-246) and confirmed
  the create semantics: archive_create's totalLen = L = INNER BODY length only; the
  8-byte prefix is NOT in L, it is covered by innerOff=8, so the record allocates
  innerOff+totalLen = 8+L. (Earlier overrun worry resolved: no overrun.)
  New harness `arch84-mpflash/tools/test_archive_persist.py` mocks the archive ROM
  (create/write/lookup/describe/retire) over a buffer and PASSES: save/load round-
  trip, record=8+L, exact-fit write accepted, oversize write rejected, two-boot
  overwrite survives, old value not leaking. Passes under BOTH describe conventions
  (base=prefix vs base=body) — load() handles either, so the SINGLE remaining
  on-device unknown is just which convention archive_describe uses (one flag:
  DESCRIBE_RETURNS_BODY). Everything else in the save/load path is now proven.
  Layer-2 load() in the spec above (base+8 skip prefix) = the DESCRIBE_RETURNS_BODY
  =False branch, which is the mpim-style read the loader already does.

  === 2026-12-26 UPDATE 2: persistence design REFINED (supersedes Layers 3-4 above) ===
  Read the REAL Arch84 storage code (evo_usb_py/A84ST.py, A84SW.py). Arch84 storage
  is `ListStore`, built on exactly TWO primitives: put(name, list) / get(name)->list.
  make_storage() ALREADY auto-selects the persistent path when ti_system is present:
      ListStore(ti_system.store_list, ti_system.recall_list, "ti-lists")
  and only falls back to MemStorage because the minimal port has no ti_system (_ti None).
  => PERSISTENCE = provide a `ti_system` module in the port exposing store_list(name,
     list) + recall_list(name), backed by the flash archive. NO change to A84ST / A84SW
     / ARCH84 — all the block packing (pack5, 99 elems/list), two-slot write-verify
     safety, meta list "A84", adler checksum, v1->v2 migration are REUSED as-is.
  This SUPERSEDES the earlier "arfs single blob + new ArchiveStorage" (Layers 3-4),
  which would have duplicated A84ST's block logic. DO NOT build that; build the shim.

  Shim contract (store_list/recall_list):
   - store_list(name, elems): elems is a list of <=100 floats, each a 40-bit value
     v+0.5 (A84ST packs 5 bytes/elem into a double mantissa; FLOAT_IMPL_DOUBLE makes
     these EXACT). The shim must persist them BIT-EXACT and survive RAM-clear -> write
     an archive var (archive_create/write, record layout proven below) whose body is
     the elements as raw 8-byte IEEE-754 doubles (or the 40-bit int payloads). On real
     TI, store_list writes a RAM list; to survive reboot it must be archived, so the
     shim archives directly.
   - recall_list(name): read that archive var back to the float list; missing -> raise
     (ListStore._recall treats any raise as "absent"); MemoryError must propagate.
   - names: meta "A84" + block lists "S0000".."S1998" (<=8 chars). Map each to an
     archive var name; class 0x11 (loader read path). Resolve the one describe-offset
     flag (see below) on device.

  Validation status (all device-independent, DONE):
   - Record byte layout: tools/test_archive_persist.py PASSES (round-trip, 8+L alloc,
     oversize-reject, two-boot survive) both describe conventions.
   - ListStore block/meta/checksum/Writer/read logic: evo_usb_py/fuzz_archive.py PASSES
     15/15 seeds (bad 0, model tree SAME). MemStorage shares ALL ListStore code with the
     "ti-lists" path (overrides only put/get), so that logic is already proven on host.
   - REMAINING (device-gated): the shim's store_list/recall_list <-> archive wiring,
     which needs the loader's extended archive-api (DEFERRED until the launch is
     flash-validated, per advisor). Float bit-exactness of the archive body is the only
     new logic to unit-test when that lands.

  === 2026-12-26 UPDATE 3: shim serialization PROVEN bit-exact (last off-device piece) ===
  The one piece of new logic the ti_system shim needs — serializing a TI list (<=100
  elements, each v+0.5 with v a 40-bit int) to archive bytes and back, BIT-EXACT — is
  now proven. Format: 1-byte element count + 5 bytes big-endian v per element (recall
  rebuilds v+0.5). Exact because v is an exact integer and +0.5 is exact in IEEE-754
  double, the same invariant A84ST.pack5 relies on. (Chose 5-byte v over 8-byte IEEE
  doubles: 37% smaller per element and it rests on the proven integer invariant, not
  raw double bit-reproduction.)
  Proof: arch84-mpflash/tools/test_tisystem_shim.py PASSES — drives the REAL A84ST.Writer
  to make real block+meta lists for empty/small/256-binary/many-line payloads, checks
  every list serializes bit-exact, and runs the full save->serialize->archive->REBOOT->
  recall->deserialize->ListStore.read() path reconstructing the fs byte stream exactly;
  fresh flash -> None; max 40-bit element survives.

  PERSISTENCE NOW FULLY VALIDATED OFF-DEVICE (three independent proofs):
    1. archive record byte layout      -> tools/test_archive_persist.py   PASS
    2. ListStore block/meta/checksum   -> evo_usb_py/fuzz_archive.py       PASS 15/15
    3. ti_system shim serialization    -> tools/test_tisystem_shim.py      PASS
  Only the on-device wiring remains (store_list/recall_list -> real archive ROM via the
  loader's extended api), which is DEFERRED until the MPLOADER launch is flash-validated
  (advisor: don't touch the loader until then). When that lands, the port work is: a
  tiny `ti_system` C/py module calling archive_{lookup,describe,create,write,retire} with
  the proven layout + the 5-byte serialization above. Nothing else in persistence is
  unknown.

  === 2026-12-26 UPDATE 4: key-input state machine implemented + host-tested ===
  Started the interactive-input path (advisor step 2; port-only, does NOT touch the
  loader). Split the problem: (1) raw EVOKER scancode -> logical key (numbers must be
  HARVESTED on device; provisional in sc_to_logkey), (2) logical key + 2nd/alpha mode
  -> ASCII (standard TI-84 layout, KNOWN). Files (new, in ports/minimal):
    arch84_keymap.h / arch84_keymap.c  -- key_state_t + arch84_map_scancode():
      2nd = one-shot, alpha = toggle-lock (chosen over TI one-shot: a shell types
      whole words), ENTER->'\n', DEL->'\b', CLEAR->KEY_EOF (shell exit), modifiers
      and unmapped scancodes -> KEY_NONE (caller waits for the next key).
  Host test tools/test_keymap.c (cc -I ports/minimal) PASSES 9/9: base digits, alpha
  lock on/off, 2nd one-shot then base, 2nd-twice cancel, enter/backspace, CLEAR->EOF,
  alpha word+space, 2nd cleared by enter. The state-machine LOGIC is final.
  REMAINING for interactive input (follow-on):
   - HARVEST scancodes on device (loader/interp key loop that prints raw codes; press
     every key) -> fill sc_to_logkey + extend logkey_ascii to the full ~50-key layout.
   - Wire embed.c: under -DARCH84_KEY_INPUT, mp_hal_stdin_rx_chr loops wait_key() ->
     arch84_map_scancode; scripted g_script stays the DEFAULT (keeps the known-good
     launch build). Enhance arch84_readline for '\b' (drop last vstr byte) + echo.
   - emu: extend tools/emu2_heap.py wait_key stub (currently returns 0) to feed a
     scancode queue, for an end-to-end emu integration test.

  === 2026-12-26 UPDATE 5: key input wired + PROVEN END-TO-END in the emulator ===
  Wired the keymap into the interpreter and proved the whole interactive path in emu
  (still device-independent; loader untouched):
   - embed.c: under -DARCH84_KEY_INPUT, mp_hal_stdin_rx_chr loops g_api->wait_key() ->
     arch84_map_scancode; arch84_readline now handles '\b' (erase last). Scripted
     stdin stays the DEFAULT (#else), so the known-good launch build is byte-identical.
   - build_flash.sh: KEY_INPUT=1 opt-in -> compiles arch84_keymap.o + -DARCH84_KEY_INPUT.
     Default build verified UNCHANGED (regression: boots, "hello-from-flash", PASS).
   - tools/emu2_heap.py: wait_key now feeds ARCH84_KEYS="<scancodes>" (empty -> 15/CLEAR
     -> EOF so the key shell exits).
   - Alpha maps to LOWERCASE (Unix shell wants lowercase; uppercase = future shift).
  PROOF: `KEY_INPUT=1 ARCH84_KEYS="48 30 28 34 43 33 34 35 9" tools/build_flash.sh`
  (alpha,e,c,h,o,space,h,i,enter) -> shell shows `[evo@arch84 ~]$ hi` (ran "echo hi"),
  then clean shutdown. VERDICT PASS. So scancode->ASCII->readline->shell->exec all work.
  ONLY remaining for device key input: HARVEST the real EVOKER scancodes (fill
  sc_to_logkey) + extend logkey_ascii to the full ~50-key layout + add on-screen echo
  of typed chars (cosmetic). The logic + wiring are done and proven.

  === 2026-12-26 UPDATE 6: key input gets on-screen echo + backspace (emu-proven) ===
  embed.c arch84_readline (under ARCH84_KEY_INPUT) now echoes typed chars via
  mp_hal_stdout_tx_strn, echoes the newline on enter, and on '\b' blanks the last
  glyph cell with fill_rect + drops the last vstr byte. Default (scripted) build
  unaffected (all echo code is #ifdef'd). mpim key-build = 61540 B (<64 KB).
  Emu proofs (ARCH84_KEYS feed): "echo hi" -> shell shows "echo hi" then "hi" (echo
  now visible); "echo h,b,DEL,i" -> result is "hi" (backspace erased 'b' from the
  buffer; the emu capture still shows the b glyph only because it doesn't model the
  fill_rect erase). Interactive input is now functionally COMPLETE in emu: scancode
  -> ASCII (2nd/alpha) -> echo -> readline (with edit) -> shell -> exec.
  Still device-only: harvest real scancodes + full ~50-key layout (from the keypad
  labels at harvest time). Nothing else about key input is unproven.

  === 2026-12-26 UPDATE 7: scancode HARVEST tool built (unblocks device key input) ===
  Built the diagnostic that captures the real EVOKER scancodes. embed.c under
  -DARCH84_KEY_HARVEST skips the Arch84 boot and instead loops g_api->wait_key(),
  printing "sc=<n>" for each press until CLEAR (15). build_flash.sh: KEY_HARVEST=1.
  Emu-proven: ARCH84_KEYS="26 27 48 9 15" -> "HARVEST... sc=26 sc=27 sc=48 sc=9 sc=15".
  ON-DEVICE HARVEST PROCEDURE (when calc is back): build `KEY_HARVEST=1 tools/
  build_flash.sh --no-emu`, flash the mpim/mpix (pack not needed), launch, press each
  key reading the code against the key's printed label, record scancode->char (base/
  alpha/2nd), then fill arch84_keymap.c sc_to_logkey + extend logkey_ascii. After that,
  `KEY_INPUT=1` build = interactive shell.
  >>> DEVICE-INDEPENDENT KEY-INPUT WORK IS NOW COMPLETE: state machine (host-tested),
      wiring+echo+backspace (emu-proven end to end), and the harvest tool. All that
      remains needs the physical calculator.

  === 2026-12-26 UPDATE 8: scancodes RESOLVED (no harvest needed); keymap filled + proven ===
  Confirmed from the rEVOluTIon SDK that EVOKER's wait_key returns STANDARD TI-84 CE
  _GetCSC scancodes: api_wait_key -> wait_key_ext -> read_key -> fw_board_rawkey, and
  fw_board_rawkey is a firmware board call (the OS GetCSC routine). read_key treats 54
  as 2nd and 15 as CLEAR (the _GetCSC decimal values). Same code space as tools/csc.py
  ("all 49 keys verified on a TI-84 Evo") and evo_usb.py --key. So the device harvest is
  NOT needed and the earlier "EVOKER non-standard" note was wrong.
  Rewrote arch84_keymap.c with a direct _GetCSC-indexed table (csc_ascii[sc][layer]) and
  the REAL TI-84 CE alpha layout (math=a sin=e ... 1=y 2=z; alpha lowercased for a Unix
  shell; 2nd layer left empty - TI 2nd symbols are menu-driven). Control codes unchanged
  (ENTER 9, CLEAR 15, DEL 56, 2ND 54, ALPHA 48). Host test (test_keymap.c) rewritten to
  the real codes: PASS 9/9. Emu end-to-end with REAL scancodes
  (ARCH84_KEYS="48 38 31 14 36 33 14 45 9" = alpha,e,c,h,o,space,h,i,enter) -> shell shows
  "echo hi" then "hi". KEY_INPUT is now DEVICE-READY; the harvest tool (KEY_HARVEST=1)
  remains only as an optional on-device spot-check.

  === 2026-12-26 UPDATE 9: files are saved, PROVEN ON THE CALCULATOR ===
  Saved a file, exited, rebooted (clears RAM), launched again: file and command history were there.
  Outdated above, found by reading the routines in the 7.1.0.4421 dump:
    - allowGC=1: must be 0 (archive_create's 6th argument, archive_retire's 4th). The collection compacts the
      Archive, which moves mpim and the packs while they are running.
    - archive_create returns "a collection ran", so 0 is the normal answer, not a failure.
    - "blob at base+8": the body starts at info[9]+info[7] and is info[5]-info[7] bytes long.
    - the loader's ext-API is not needed: port/arch84_store.c calls the routines itself.
  A routine that fails (duplicate name, missing name, no room) does not return but stops the calculator, so every
  condition is checked before the call. On an OS other than 7.1.0.4421 nothing is written.
  Each list has two record names; the new one is written and read back before the old one is retired. Tested by
  cutting the power at each of the writes of a save: always the old or the new version, never none.
  Tests: tools/test_persist_fw.py runs the real archive code of the dump in the emulator (12 s);
  tools/STOREPRB.py writes, finds and deletes one throwaway list on the calculator.
  Also found: mpy-cross stored 8484.5 as 8484.500000000002 (repr), which store_list refuses. Fixed in
  micropython-1.13-py.patch: the shortest text that reads back as the same number.

  === 2026-12-26 UPDATE 10: modules run in place; 73 KB free instead of 14 (emulator), 72,768 bytes on the calculator ===
  Of the 90 KB in use, 54 KB were copies of the start-up modules' code and most of the rest their names. A .mpy has its
  names as text; the loader writes their numbers into a copy of the code. tools/mk_xip.py gives every name its number on
  the PC (after those of the firmware's own list), so the code never changes and stays in flash. The names are one table
  in pack 0, sorted by hash, read in place by py/qstr.c. In RAM remain the tables of constants: they hold addresses,
  and the Archive moves its records. Not MicroPython's "freezing": it needs fixed addresses.
  Texts of the start-up modules are names too, as far as pack 0 has room: no 16-byte object each.
  Every pack has a build id, its number and the sum of the firmware's names; port/pack.c refuses a set that does not match.
  The frozen module and the .mpy reader are gone from mpim. In their room: % for texts, count, reversed, memoryview (Arch84
  uses them; `find | head` failed without). mpim: 64,628 of 65,535 bytes, so the next addition needs room first.
  Tests: tools/test_xip.py (all modules load, mixed packs refused, memory, stack) and test_persist_fw.py.

  === 2026-12-26 UPDATE 11: stack, clock, direct start (all on the calculator) ===
  The app runs privileged on PSP (CONTROL = 2), so PSPLIM can be read: 0x20093000; SP in the loader 0x2009A6F8.
  Clock chip at 0x40102000: +0 seconds, +4 minutes, +8 hours, +0xC days; +0x24..0x30 set them, bit 6 of +0x20 loads
  (from EVOKER's runtime_extra.S). 55 s after a reboot it read 0 days 0:00:55, so nothing sets it. time.monotonic uses it.
  Saved files were whole after the OS defragmented the Archive (during a send).

  === 2026-12-26 UPDATE 12: cleaning the Archive, C for saving, a smaller float library ===
  Collection: 0x103A1C, no arguments (checks the base, jumps to 0x153508). Records are listed from the end of the Archive downwards:
  44-byte headers, magic 0x23455432, second word 0xFF = in use, contents below, step (length + 47) & ~3. It shifts the living ones up,
  4 KB at a time, by way of one spare sector. tools/test_clean.py runs it from the dump: every record whole, all dead space back; but
  with the power cut in the middle, records were lost at 47 of 71 places (what the OS repairs at the next start is not known).
  On the calculator it ran once, and not as planned: two sends of all packs had used 800 KB, and the test script typed ENTER into the
  question without looking. Files, history, EVOKER's apps and EVOSETUP were all there afterwards. device.sh has need_arch84 since.
  libgcc: devkitARM has only v6-m; the one of the system's arm-none-eabi-gcc for v8-m.main is 4.9 KB smaller. mpim: 60,932 bytes,
  with the new C code, so there are 4.6 KB of room again.
  The compressor works on the stack (4.3 KB): with files loaded the largest free piece of the heap was 1,914 bytes of 50 KB, so its 2 KB
  table did not fit and data was stored as it is.

  === 2026-12-26 UPDATE 13: the two "weird modes" are one bug, and the clock's mark ===
  Seen: (a) after EVOSETUP, [2nd][quit] in the Python app types "(c)1990-2026 Texas Instruments"; (b) the bar of the home screen reads
  DIAGNOSTICS ON:ENG... or FIX>DEGREE>(c)1990... A reboot clears both.
  Cause: EVOKER's resident lies in the OS's downward heap, whose blocks MOVE when one above them changes size. The table of variables
  does, by 4 bytes per variable. EVOKER has pointed the OS's text table (locale_ptr_cell 0x200A7F98) at a copy inside that block, to
  name its tile; the pointer stays behind, so text n becomes text n-1, n+1 or n-2. Table 0x5165BC: 4 = the copyright line, 6 =
  "[2nd][quit]"; 171 DIAGNOSTICS ON, 172 NORMAL; 174 ENG, 175 FLOAT, 176 FIX. EVOKER's rows, app directory and code pointers stay
  behind too: in the weird mode do NOT open EVOKER, reboot.
  Proof on the calculator: with EVOKER in RAM one list was sent (refused, yet enough): FLOAT -> FIX, RADIAN -> DEGREE. And EVOSETUP
  with an odd number of extra records: 3 of 3 runs bad (handle ..570); without, 2 of 2 good (..574); with two, 1 of 1 good (..56C). So on
  leaving Python the block moves by 8 bytes when the count is odd. Any new or deleted program, list or app changes that.
  Now: open_loader.sh sees that the "Quit Python App?" window is missing, reboots, adds or removes a filler record (slots.py --pad) and
  tries once more (tested by making the count odd). EVOSETUP itself is unchanged. By hand: reboot, make or delete one variable, again.
  Yesterday's "only an OS reinstall helps" fits: it changed the number of variables.
  Clock: +0x10..0x18 (alarm; it is off) keep what is written and are 0 after a reboot; +0x1C keeps nothing. time.mark(n) puts 15 bits
  there, with an hour from 24 to 31 that never comes; `date -s` and ntpdate set it, A84FS.same_start compares.
