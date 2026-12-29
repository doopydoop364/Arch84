# Arch84 — MicroPython-in-flash build scope

> **Outdated, kept as history. How things are now: `README.md` and `docs/BIG_PLAN.md`.**

Goal: run the **actual Arch84 Python**, nearly unchanged, with a **~100 KB+ Python heap**
(vs ~21 KB on tipython / OS 7.1) by putting the MicroPython interpreter in **flash (XIP)** and
keeping only its heap + working data in RAM.

## Foundation (all proven on-device 2026-12-25 — see NATIVE_PLAN.md)
- Overlays: a native app reads archive bytes in place from flash (`var_value` / `archive_describe`).
- XIP: a native app executes code in place from flash (returned `CAFE1234`).
- Flash code → runtime: flash-resident code calls the AppAPI (drew a circle, returned `BEEFF00D`).
- tipython **is** MicroPython 1.13, so Arch84's Python already targets this interpreter.

No hardware blocker remains. Everything below is engineering.

---

## 1. Architecture

```
  FLASH (abundant, executable, XIP)          RAM (~130 KB grant)
  ┌─────────────────────────────┐            ┌──────────────────────────────┐
  │ MicroPython .text + .rodata │  XIP  ───► │ GOT (relocated at load)      │
  │  (~82 KB interpreter)       │            │ .data (copied from flash)    │
  │ Frozen Arch84 .py bytecode  │  import ─► │ .bss (zeroed)                │
  │  (shell, VFS, pkg mgr)      │            │ C stack                      │
  └─────────────────────────────┘            │ ── MicroPython heap ~100 KB ─│  ◄─ the win
                                             └──────────────────────────────┘
        I/O: MicroPython print()/input()/screen ──► EVOKER AppAPI (proven in phase 2b)
```

The interpreter's read-only code and constants live in flash and execute in place. Only writable
state (globals, heap, stack) sits in RAM. Arch84's own modules are **frozen** (compiled to bytecode
at build time) and stored in flash, imported without spending heap on source or compilation.

---

## 2. THE core challenge, and the key fork

> **DECIDED 2026-12-25 — FORK A, proven viable PC-side (see NATIVE_PLAN.md).** MicroPython v1.13
> compiles clean with `-fpic -msingle-pic-base -mpic-register=r9`; interpreter code has zero absolute
> relocations (no TEXTREL) → XIP-safe at any flash address; the static pointer tables land in
> `.data.rel.ro` (RAM, loader-relocatable) with simple `R_ARM_RELATIVE` fixups; RAM static footprint
> ~10 KB. Fork B (fixed address) is no longer needed — kept only as an optional later simplification.

The interpreter's flash address is assigned at install time and varies (we saw `0xE78000`,
`0xEBCEE0`, `0xE683FC` across installs). Absolute-linked code baked for one address won't run at
another. Two ways out — resolve this FIRST, it dictates everything:

### Fork A — Position-independent interpreter (robust, harder)
Build MicroPython `-fpic -msingle-pic-base -mpic-register=r9`:
- Intra-code refs become PC-relative; global/data refs go through a **GOT** held in RAM.
- A loader allocates the GOT in RAM, applies relocations (offset → absolute flash/RAM address),
  sets `r9` = GOT base, then jumps to the entry. Standard shared-library mechanics, done by hand.
- Risk: MicroPython's many static pointer tables (qstr pool, module/type tables) must all route
  through the GOT cleanly. This is the main unknown.

### Fork B — Pin the interpreter at a FIXED flash address (simpler, needs a mechanism)
If we can guarantee the blob always loads at the *same* flash address, link it absolute for that
address — **no PIC, no GOT, trivial XIP.** Needs a way to reserve a fixed flash slot (vs the
archive's dynamic placement). EVOSETUP already stages a resident at a known spot; investigate
whether a similar reservation can host a large fixed-address blob.

**Recommendation:** spend the first effort deciding A vs B. B removes enormous complexity if a fixed
flash slot is achievable; A is the fallback that always works. Build a tiny probe for each (a 1 KB
"fixed-address" test blob; a 1 KB `-fpic`+GOT test blob) before committing.

---

## 3. RAM memory map (within the ~130 KB grant)
| Region            | Est. size | Notes                                                       |
|-------------------|-----------|-------------------------------------------------------------|
| GOT               | 4–16 KB   | Fork A only; ~one word per global symbol                    |
| .data (copied)    | 2–6 KB    | Initialized interpreter globals                             |
| .bss (zeroed)     | 2–6 KB    | Interpreter static state                                    |
| C stack           | 4–8 KB    | Recursion depth matters for the parser                      |
| **Python heap**   | **~95–110 KB** | Everything left — the whole point                      |

Framebuffer stays in the resident (drawn via AppAPI), so it costs us nothing here. Fork B drops the
GOT line, giving a few KB more heap.

---

## 4. Arch84 modules — freeze them
MicroPython's **frozen modules** feature is purpose-built for this: compile Arch84's `.py` to
bytecode at build time, embed in the flash blob, `import` directly from flash with near-zero heap
cost for the source. This is the natural home for the shell, VFS, and package manager. Modules that
must stay editable on-device can instead live as flash vars read via `var_value` and compiled on
demand (costs heap only while compiling).

## 5. I/O
MicroPython's `print` / `input` / screen output map onto the EVOKER AppAPI (`draw_text`, `wait_key`,
`fill_rect`, …) — already proven callable from flash code in phase 2b. Arch84's terminal rendering
uses the same path. The VFS backs onto flash archive vars.

---

## 6. Milestones (incremental, each de-risks the next)
- **M0 — Toolchain.** Build MicroPython 1.13 for bare Cortex-M33 (minimal/custom port). Get it
  compiling and linking as a freestanding blob.
- **M0.5 — Decide the fork.** Tiny probes for Fork A (`-fpic`+GOT) and Fork B (fixed flash slot).
  Pick the path.
- **M1 — Hello MicroPython in RAM.** Run `print(2+2)` from a static C harness (interpreter in RAM),
  I/O via AppAPI. Proves the port + I/O independent of XIP.
- **M2 — XIP the interpreter.** Move code to flash; loader sets up GOT/.data/.bss in RAM; run
  `print(2+2)` executing from flash. *The riskiest, most important milestone.*
- **M3 — Big heap.** Wire the ~100 KB heap; run a Python workload that OOMs under tipython. Prove
  the heap win and measure XIP speed vs RAM.
- **M4 — Frozen Arch84.** Freeze Arch84's modules into the blob; boot the Arch84 shell prompt.
- **M5 — Full system.** VFS from flash, package manager, perf tuning, cleanup/packaging.

## 7. Risks (ordered) + fallbacks
1. **PIC MicroPython (M2).** Biggest unknown. Fallback: Fork B (fixed address) sidesteps PIC entirely.
2. **Loader/GOT relocation correctness.** Keep the loader tiny and testable; reuse the proven
   archive-resolve + XIP primitives.
3. **Flash var size limits.** Blob (~82 KB) + frozen Arch84 may exceed the per-app limit
   (`EV2I_MAX_SIZE 0x20020` ≈ 128 KB). Check; may need a multi-var / large-raw-var store path.
4. **XIP speed** (flash wait states). Interpreter runs slower than from RAM. Measure at M3; the OS
   runs from flash, so it's likely acceptable; hot loops could be copied to RAM selectively.
5. **Usable heap** after GOT/.data/.bss/stack — target ≥95 KB; confirm empirically at M3.

## 8. Resolve first (before committing to the big build)
- Fork A vs B (M0.5) — the single highest-leverage decision.
- Can a large blob be pinned at a fixed flash address? (makes B viable)
- Does MicroPython 1.13 build clean `-fpic -msingle-pic-base` for Cortex-M33? (makes A viable)
- Per-var size ceiling for the stored blob.

## Process note (hard-won this session)
Reboot hygiene matters: fresh boot → one clean USB write batch → one EVOSETUP → test → reboot.
Keep archive records well-formed (real apps, not raw class-0x11 vars) and clear old test records.
```

## 9. Arch84 compatibility audit (2026-12-25) — drives M4/M5 scope
Checked ARCH84.py + A84*.py against our minimal build. Our flash-XIP MicroPython
is clean upstream 1.13 — it has NONE of TI's proprietary C modules.
Arch84's external deps and how to satisfy them:
- **ti_draw** (graphics): centralized in A84GX (color terminal) + a few raw calls in
  ARCH84.py. -> write ONE shim module `ti_draw` mapping to EVOKER api
  (fill_rect/draw_text/draw_line/present). A84GX is the single chokepoint.
- **ti_system**: A84FS/A84ST use store_list/recall_list (VFS persistence) + keyboard.
  Keyboard -> shim to api->wait_key/poll_key. store_list/recall_list -> needs a
  persistence backend; EVOKER save slots are only 256 B each, so real Arch84 storage
  is the M5 "VFS from flash" work (short term: RAM-backed or a bounded flash area).
- **gc / sys / time modules**: currently OFF (MICROPY_PY_GC=0, MICROPY_PY_SYS=0, no
  utime). Arch84 imports all three -> enable the flags (cheap) or shim time via api ticks.
- **A84* modules**: freeze into the blob (MICROPY_MODULE_FROZEN_MPY=1 already on). ✓
- lists/dicts/compiler: fine.
So M4 = freeze A84* + ti_draw/ti_system shims + enable gc/sys/time; M5 = persistent VFS.
Good news: all TI access funnels through A84GX/A84FS/A84ST, so the shim surface is small.
