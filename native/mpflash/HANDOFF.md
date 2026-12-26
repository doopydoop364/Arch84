# Arch84 on MicroPython in flash: handoff (2026-12-26)

This replaces the older status notes (`ARCH84_HANDOFF.md`, `docs/NATIVE_PLAN.md`, `docs/DEVICE_FLASH_CHECKLIST.md`)
wherever they disagree.

**Works on the calculator (OS 7.1.0.4421):** Arch84 0.0.9 boots from flash with a 104 KB heap, in colour, with TI's
font. Tried there: neofetch at login, `ls /`, `uname -a`, `echo hi | wc`, typed through USB key injection.
**Not tried there:** physical keys, other commands, long sessions. `exit` was tried with the previous build only.

## Work from this worktree
- `port/` our MicroPython 1.13 port; `micropython-1.13-py.patch` our changes to its core (already applied in the checkout)
- `../mploader/` the EVOKER app that starts it (build: `sh native/build.sh native/mploader/loader.c native/mploader/mploader.ev2i`)
- `~/arch84-mpflash/` only the MicroPython checkout, prebuilt libm objects, the emulator's venv and the output (`image/`)

    KEY_INPUT=1 bash native/mpflash/tools/build_flash.sh --no-emu   # from this worktree's A84*.py
    bash native/mpflash/tools/install_device.sh                     # reboots (CLEARS RAM), stores everything
    bash native/mpflash/tools/open_loader.sh                        # EVOSETUP, EVOKER, down to MPLOADER; then look at r5.png
    # ENTER: check screen (SAFE, heap lo < hi, pack 7). ENTER again: Arch84.

Set `SHOTDIR` for the screenshots. Emulator: `tools/emu2_heap.py`, with `ARCH84_KEYS="$(tools/typekeys.py 'ls /\nexit\n')"`,
`SHOTS=prefix` (raw RGB565 screens at each key) and `DEPTH=1` (stack use; slow).

## Rules learned the hard way
1. Every USB read times out: run `tools/usb_reset.py`. It is probably not asleep (that guess cost 7 hours).
2. Send files only after a fresh reboot and before EVOSETUP. Sending with EVOKER in RAM scrambled the menu texts (twice).
3. If you open the Python app, run EVOSETUP. Otherwise a reboot loses it; `native/mpflash/tools/restore_evosetup.py --store`
   on the calculator screen puts it back.
4. Never `evo_usb.py --list-files`. Do not run the old XIP2, XIPROB, FPRB2 apps.

## Next, in this order
1. **Saving.** Files are lost on exit ("Disk unsaved"): `arch84_gfx.c`'s ti_system has no store_list/recall_list, so
   A84ST uses memory only. Design: docs/NATIVE_PLAN.md, updates 1 to 3; off-device proofs: `tools/test_tisystem_shim.py`,
   `tools/test_archive_persist.py`. Mind rule 2: writing the archive from inside EVOKER is not proven safe.
2. **Memory.** neofetch shows 9 KB free of 104: imported .mpy code is copied to the heap. Freezing the start-up modules
   into flash would free much of it, but `mpim` has only 3064 bytes left under its 64 KB limit.
3. **Stack.** The peak in the emulator was 5512 bytes with a limit of 6144 (`APP_STACK_LIMIT`); measure the real stack.
4. `time` module (EVOKER has `ticks`), so no boot time or clock yet.
5. Start without the check screen; remove the old test apps.
