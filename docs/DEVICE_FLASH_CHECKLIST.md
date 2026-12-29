# Arch84 flash build — on-device test checklist

> **Outdated, kept as history. How things are now: `README.md` and `docs/BIG_PLAN.md`.**

Prepared 2026-12-25 (autonomous). The emulator proves the build; this is the
procedure for the **first on-device test of the flash .mpy shell**, to run with
the user present (RAM-clear risk, USB lock, recovery). Nothing here has been run.

## What to flash (built, in `arch84-mpflash/image/`)
Rebuild first with the one-shot script, which fails on any error/undef/over-64KB:
```
bash arch84-mpflash/tools/build_flash.sh        # -> mpim.bin mpix.bin pack.bin + emu PASS
```
Produces (last known sizes): `mpim.bin` 61288 B (XIP code, one var), `mpix.bin`
(header+ram_init+reloc+CRC), `pack.bin` 55844 B (18-module .mpy pack).
Loader: `native/mploader/loader.c` -> `mploader.ev2i` 2148 B (4-arg, reads pack).

## Three archive vars to store (raw bytes, archive=True)
The loader resolves them by token name (class 0x11):
- `mpim`  = `image/mpim.bin`   tokens 0C E8 0F E8 08 E8 0C E8
- `mpix`  = `image/mpix.bin`   tokens 0C E8 0F E8 08 E8 17 E8
- `mpip`  = `image/pack.bin`   tokens 0C E8 0F E8 08 E8 0F E8   (**NEW this build**)
All three are < 64 KB, so evo_usb's 16-bit CBOR encoder handles each in one var.

**Store them with `arch84-mpflash/tools/store_mpvars.py`** (resolved 2026-12-25).
It uses the PROVEN rEVOluTIon installer path `install._binary_container` +
`store_archive_container(tok, cont, 15)` — the same method that stored xipf/xipg
and mpim/mpix before — so the container is a WELL-FORMED type-15 CBOR var, not a
raw class-0x11 blob (no Archive-corruption risk). It is dry-run by default:
```
python3 arch84-mpflash/tools/store_mpvars.py          # dry run: prints tokens/sizes
python3 arch84-mpflash/tools/store_mpvars.py --store  # writes all three over USB
```
Dry run verified: tokens match the loader (mpim 0ce80fe808e80ce8, mpix ...17e8,
mpip ...0fe8), containers 61366 / 21334 / 55922 B (all < 64 KB). It pre-validates
every payload before any write, and refuses a >=64 KB var. It does NOT read back —
confirm on-device via the loader's `pack <addr>` line (do not add a --list-files
read-back; that desyncs USB). Set REVOLUTION_ROOT if the installer isn't at
~/Downloads/rEVOluTIon. Run only with the user present, after the backup, and when
nothing else holds the USB.

## Order (EVOKER and Arch84 time-share RAM — see HANDOFF §0.5)
1. **Back up** the Arch84 fs — RAM-clear risk. Exit Arch84 first if it's running
   (type `exit` on the calc), then:
   ```
   python3 tools/a84backup.py backup            # saves to a timestamped ~/ folder
   python3 tools/a84backup.py verify <that dir>  # confirm it reads back
   ```
   (`backup` is the default action; it fetches the current fs. If the calc has
   NO save — e.g. after a clear — `backup` refuses; the RECOVERY path is then
   `python3 tools/a84backup.py after-clear <backup dir>` to re-upload. Do NOT use
   `after-clear` as the pre-flash backup — it's the post-clear restore.)
2. `store_mpvars.py --store` to store `mpim`, `mpix`, `mpip` (above).
3. Install the loader:
   ```
   python3 arch84-mpflash/tools/install_loader.py --install   # slot evpp
   ```
   (Dry-run by default; `--install` writes. Passes an EXPLICIT slot so it never
   calls `list_files` — which would desync USB. Do the var store in step 2
   BEFORE this; both are USB writes and must finish before you reach the grid.)
4. Reboot (clears EVOKER's resident), run EVOSETUP to bring EVOKER back if needed.
5. Launch the loader from the grid. Screenshot before every key.
6. Loader screen should show: `mpim @...`, fl/ram/rel sizes, heap lo/hi, sp,
   **`pack <addr>`** (confirms the pack var resolved + APK1 magic), and
   `SAFE  ENTER = launch`. If `no pack`, the mpip var is missing/bad.
7. ENTER to launch. This build runs the SCRIPTED stdin session (no key input):
   expected screen output ≈
   ```
   Arch84 0.0.7 booting ... Reached target Shell
   arch84 login: evo (auto)
   [evo@arch84 ~]$ /home/evo            (pwd)
   [evo@arch84 ~]$ bin boot dev etc ... (ls /)
   [evo@arch84 ~]$ demo/                (mkdir + ls)
   [evo@arch84 ~]$ hello-from-flash     (echo)
   [evo@arch84 ~]$ Saved command history / Synced filesystem / Reached target Shutdown
   mp ret 4D50B007
   ```
   `mp ret 4D50B007` = clean return (matches the emulator magic).

## While there, also (blocks relying on the build)
- **Measure the real app stack** (loader SP diagnostic / PSPLIM) and set
  `APP_STACK_LIMIT` in `embed.c` accordingly (now a conservative 6 KB; emu peak
  3856 B). If the real stack is < 6 KB, deep recursion faults before the check.
- Confirm this build carries the **nlr exception fix** (the on-device image from
  M3 still has the old nlr-clobber bug — see [[arch84-nlr-memory-clobber]]); any
  exception on the old image crashes. This build is fine; just don't test against
  a stale flashed copy.

## If it passes
Then (and only then) do the deferred work:
- **Real key->ASCII input.** BLOCKER found 2026-12-25: evo_api.h documents only a
  PARTIAL scancode set (K_DOWN=1 K_LEFT=2 K_RIGHT=3 K_UP=4 K_ENTER=9 K_CLEAR=15
  K_ALPHA=48 K_2ND=54 K_MODE=55 K_DEL=56 K_F1..5=53..49, K_D0=33..). EVOKER uses
  its OWN scancode numbering (not standard TI key codes), and the LETTER keys
  (A-Z, under ALPHA) are NOT in the header -- keypadc.c has no char map either.
  So the keymap can't be written blind. FIRST harvest the letter scancodes on
  device: add a tiny probe (loop wait_key(), draw the returned number) or extend
  the loader's key loop to show scancodes, press every key, record the table.
  THEN build a host-tested scancode->ASCII map (ALPHA for letters, 2nd overlay,
  Enter->\n, DEL->backspace, CLEAR->cancel) and wire it into mp_hal_stdin_rx_chr
  (call api->wait_key instead of the scripted buffer).
- Other deferred work: TI-module persistence (C `ti_system` store_list/
recall_list backed by calc storage — the Python shim is emu-only), `time`, and a
multi-var pack for the full 60-module command set.

## If it fails
- `no pack` on the loader screen -> mpip var missing/wrong name/not APK1.
- hard reset / re-enumerate (ACM0<->ACM1) -> heap window wrong (see the heap_high
  gotcha in [[arch84-flash-xip-boots]]); the loader's SAFE gate should prevent it.
- `RELOC BAD <n>` -> relocation out of range; re-check mk_mpimage2 vbases.
- garbage/crash right after launch with pack present -> suspect the 4-arg r3 path
  (loader launch asm) or pack_find alignment; re-check against the emu contract.

================================================================================
2026-12-25  FIRST FLASH ATTEMPT — progress + the morning finish
================================================================================
DONE (survive RAM clear, they're in flash/archive):
  * mpim / mpix / mpip stored as archive vars (store_mpvars.py --store).
  * New pack-aware loader installed to slot evpp (install_loader.py --install).
  * Calc rebooted -> RAM Cleared -> dismissed to the TI-OS home grid (clean).

GOTCHA FOUND (important, was NOT documented): archive var stores + app installs
must be done from the TI-OS HOME screen, NOT the EVOKER grid. Storing while
EVOKER's grid was up gave "BZ (busy)" mid-transfer (failed at seq 4). Pressing
CLEAR to exit EVOKER to home, then storing, worked first try. So the order is:
exit EVOKER (CLEAR) -> home -> all USB writes -> reboot.

NOTE: the reboot after the writes did a full RAM Clear (expected for a reboot),
which wipes EVOKER's resident. So EVOKER must be re-staged before launching.

MORNING FINISH (left for the user — this is the irreversible launch I won't do
unattended, since a hard fault could need a physical ON press):
  1. Restore EVOKER: open the Python App, run EVOSETUP (README: "After a reboot,
     open the Python App and run EVOSETUP to restore EVOKER"). Beware the File
     Manager consuming the staging — rerun EVOSETUP if so. This brings the grid.
  2. On the EVOKER grid, select MPLOADER, ENTER = RUN.
  3. The loader's diagnostic screen should show mpim@/fl/ram/rel sizes, heap
     lo/hi, sp, and **`pack <addr>`** (mpip resolved) + `SAFE  ENTER = launch`.
     If it shows `no pack`, the mpip var didn't resolve.
  4. ENTER to launch -> expect the scripted shell (pwd, ls /, mkdir, echo) and
     `mp ret 4D50B007`. THIS is the make-or-break step.
  (If it hard-faults/re-enumerates, that's the known soft-reset path; reboot and
  reassess. A full power-off needs the physical ON key — hence doing it awake.)

================================================================================
2026-12-25  INCIDENT + HARDENED PROCEDURE (corruption, OS reflash recovery)
================================================================================
WHAT HAPPENED: stored vars from the EVOKER grid -> "BZ (busy)"; retried from home
(worked); installed loader; rebooted (RAM clear); ran EVOSETUP; tried to quit the
Python app with injected 2nd+mode (54,55) -> the sticky modifier mis-chorded into
"QUIT PYTHON APP?" then "Characters allowed: Name=" -> the user identified this as
the calc's CORRUPTION MODE. Recovered by reinstalling the OS (see
[[evo-os-corruption-recovery]] / docs: Chromium + connectevo.ti.com + Windows UA +
REINSTALL OS, driven by pc-control). Calc back to clean OS 7.1.0.4421. The OS
reinstall resets to stock, so the jailbreak (EVOKER) + mpim/mpix/mpip are wiped and
need reinstalling.

HARDENED RE-FLASH PROCEDURE (safer; use next time):
0. Calc IDLE on the plain TI-OS HOME grid for every USB write. NEVER write from the
   EVOKER grid (-> BZ). NEVER retry a BZ/BUSY-failed send (can corrupt). [[arch84-usb-send-safety]]
1. Reinstall EVOKER (OS reinstall wiped it). install.py is INTERACTIVE: it asks app
   selection, "I AGREE", and "Install EVOKER ...? [Y/n]". Either pipe answers
   (printf 'I AGREE\nY\n' | python3 installer/install.py) or let the user pick apps.
   This needs the calc idle on the home grid.
2. store_mpvars.py --store   (idle home only) -> mpim/mpix/mpip.
3. install_loader.py --install (slot evpp).
4. Reboot -> dismiss "RAM Cleared" (CLEAR=15) -> home.
5. Python App -> File Manager -> RUN (F1=53) EVOSETUP. Confirm "wrote=NNNNN ret=0".
6. **Open EVOKER from the HELP page of the home grid** (README/installer: this is the
   launch path). Do NOT try to quit Python with 2nd+mode scancodes (unreliable; this
   is what mis-fired into corruption). Find the HELP-page navigation first.
7. On the EVOKER grid: select MPLOADER, ENTER=RUN -> loader diagnostic (mpim@/heap/
   sp/pack) + SAFE ENTER=launch -> ENTER launches (make-or-break).

KEY SAFETY RULES CONFIRMED TONIGHT:
- USB writes only from idle TI-OS home; never from the EVOKER grid; never retry a BZ.
- Avoid injected 2nd+mode chord quits; reach states via reboot+CLEAR and the HELP page.
- I can now self-recover from corruption via the web OS flasher + pc-control, so a
  future attempt that corrupts is recoverable (but don't loop blindly).
- Interactive installer + app-selection choices + the make-or-break launch -> best done
  with the user reachable; held for that.

================================================================================
2026-12-26 (early AM)  FULL RE-SETUP DONE after OS reflash; LAUNCH blocked
================================================================================
Recovered from corruption via OS reflash, then re-did the whole jailbreak via the
INTERACTIVE installer driven by pc-control typing into the built-in terminal pane
(TUI path, read back with read_terminal tab 5). All of this SUCCEEDED, no BZ:
  - installer TUI: warning (Space accept, Enter), app select (Enter = all 10),
    confirm (Enter). Stored EVOKER + 5 archive apps.
  - At the installer's EVOSETUP pause (it blocks on input(), USB FREE): opened
    Python File Manager, ran EVOSETUP, quit, pressed Enter in terminal to finish.
  - EVOSETUP: ret=00000000 wrote=41416  -> EVOKER loaded into RAM.
  - store_mpvars.py --store (mpim/mpix/mpip) + install_loader.py --install (evpp):
    both clean, from the PLAIN CALCULATION SCREEN (NORMAL FLOAT...), NOT the grid.

RELIABLE calc navigation learned (TI scancodes via evo --key, with delays):
  - Open Python File Manager (from calc screen): PRGM=31, then 2=26 (Python App).
  - Run selected script: F1=53.  EVOSETUP is auto-selected on top.
  - QUIT Python -> home grid: 54 (2ND), 55 (MODE), 9 (ENTER on "Quit Python? YES").
    THIS WORKS with ~0.3-0.4s between keys + the confirming ENTER. (My Dec-25
    corruption was doing 2ND+MODE without the delays/confirm.)

BLOCKER (why the flash test did NOT launch tonight):
  - The 2ND modifier DROPS intermittently when sent as separate scancodes (likely
    low-battery power-saving). From the calc screen, 2ND+MODE sometimes opened the
    MODE menu (2ND lost) instead of QUIT. This left the UI mildly confused
    (persistent "DIAGNOSTICS ON:ENG:GRAPH-TABLE:SIMULTAN" header; PRGM menu showed
    a garbled "eBaseReg" tab). Calc still fully responsive (get-info/screens OK) --
    NOT the dead corruption mode.
  - UNKNOWN: how to navigate the TI-OS HOME GRID to the "HELP page" where EVOKER's
    tile lives. EVOKER registers a home-grid tile ("Evo Tools"/"EVOKER",
    FW_IDX_APP_DIR=26, ROW_SOURCE=23 in runtime_extra.S). Quitting Python lands on
    the CALCULATOR grid page; need to scroll pages (DOWN/RIGHT?) to the EVOKER tile.
    Figure out the page-scroll before the next attempt.
  - Battery: evo --get-info shows "battery: 5, charging: 0" (scale undocumented).
    User warns the calc has DIED before while plugged in. => do NOT reboot or do
    power-heavy ops unattended at low battery; wait for a known good charge.

REMAINING (one step, make-or-break, best with the user present + charged):
  EVOKER is loaded NOW (until RAM clear/sleep). Home grid -> HELP page -> EVOKER
  tile -> ENTER -> EVOKER grid -> MPLOADER -> ENTER = loader diagnostic -> ENTER =
  launch. If RAM was cleared since, first redo: PRGM 31 / 2 26 / select EVOSETUP /
  F1 53 / quit 54,55,9, then the grid steps.
