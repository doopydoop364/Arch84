# MicroPython in flash: build and install

Status, rules and what to read: `ARCH84_HANDOFF.md` (in the main checkout). Tasks: `docs/BIG_PLAN.md`, Phase 6.
**Read the rules there before sending anything to the calculator.**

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
