# MicroPython in flash: build and install

Status, rules and what to read: `ARCH84_HANDOFF.md` (in the main checkout). Tasks: `docs/BIG_PLAN.md`, Phase 6.
**Read the rules there before sending anything to the calculator.**

## Work from this worktree
- `port/` our MicroPython 1.13 port; `micropython-1.13-py.patch` our changes to its core (already applied in the checkout)
- `../mploader/` the EVOKER app that starts it. For EVOKER 2 (ARCH84 in its list): `install_evoker2.py` builds it with `native/build2.sh` and sends it. For EVOKER 1.2.1
  (`MPLOADER`): `sh native/build.sh native/mploader/loader.c native/mploader/mploader.ev2i`
- `~/arch84-mpflash/` only the MicroPython checkout, the emulator's venv and the output (`image/`); on a new machine also the compiler

    bash native/mpflash/tools/setup_build.sh                        # once, on a new machine: fetches and builds what the build needs (20 s)
    KEY_INPUT=1 bash native/mpflash/tools/build_flash.sh --no-emu   # from this worktree's A84*.py
    bash native/mpflash/tools/install_device.sh                     # reboots (CLEARS RAM), stores everything
    bash native/mpflash/tools/open_loader.sh                        # EVOSETUP, EVOKER, down to ARCH84; then look at r5.png
    # ENTER: Arch84. (DEL held: the check screen; SAFE, heap lo < hi, pack 7; ENTER again starts it)

Set `SHOTDIR` for the screenshots. Emulator: `tools/emu2_heap.py`, with `ARCH84_KEYS="$(tools/typekeys.py 'ls /\nexit\n')"`,
`SHOTS=prefix` (raw RGB565 screens at each key) and `DEPTH=1` (stack use; slow).

Saving: `python3 native/mpflash/tools/test_persist_fw.py` (needs the firmware dump, `FWDUMP`). On a calculator with a new OS or
loader, first pack `tools/STOREPRB.py` alone (compiled as `ARCH84.mpy`, then `tools/mk_xip.py`) and run it before and after a reboot; it touches only the list ZTST.
Emulator options for the Archive: `ARCHIVE=file`, `ARCHIVE_KB`, `CUT=n` (power cut at write n), `OSBUILD`.

After a change to the patch, rebuild the compiler too, or modules are built with the old one:
`make -C ~/arch84-mpflash/micropython/mpy-cross CWARN="-Wall" CFLAGS_EXTRA="-Wno-error"`.

If a send fails with DR, look at the screen: the calculator may be defragmenting the Archive. Wait until it is done (about a
minute), reboot, and send only the packs that did not arrive. All must be of one build; `Send them all again` means they are not.

Tests after a build: `tools/test_xip.py` (half a minute) and `tools/test_persist_fw.py`, `tools/test_lz.py`. After a change to
`native/mploader/clean.h`: `~/arch84-mpflash/.venv-emu/bin/python3 native/mpflash/tools/test_clean.py`.

A send of all packs uses 400 KB of the Archive, so after a few the loader asks whether to clean it. LOOK at the screen before typing.

Stuck? Hold 2ND and CLEAR for a second: Arch84 ends without saving.

## The whole calculator on the PC (since 2026-12-27: test here first)

`tools/evoemu.sh` runs TI's OS, EVOKER and Arch84 in an emulator (`native/evoemu`, on https://github.com/connerglover/ti84evo-emu, MIT)
behind a serial port, so every USB tool works with it. About twice as fast as the calculator, and several run at once.

    (cd native/evoemu && cargo build --release)
    evo-cli provision TI84Evo_Bundle_7.1.0.4421.84b2 --flash-file fresh.flash   # once; evo-cli: cargo build in a checkout of that project
    tools/evoemu.sh DIR install fresh.flash                                     # EVOKER, the loader, the current build
    tools/evoemu.sh DIR install2 fresh.flash                                    # the same with EVOKER 2, installed twice
    tools/evoemu.sh DIR2 start DIR/new.flash DIR/new.state                      # a copy at the prompt, in a second
    tools/evoemu.sh DIR2 run bash native/mpflash/tools/type.sh out 'ls /\n'     # DIR2/out.png
    tools/evoemu.sh DIR2 run python3 tools/a84bridge.py                         # its own network bridge
    python3 emu/devtest.py FLASH STATE OUT                                      # every app by key presses (a snapshot with all packages)

`install` waits until the calculator answers and shows the screen it needs, for each one LIMIT seconds at most (180): a slow PC only takes
longer (try it with SPEED=0.25). `cargo test` in `native/evoemu` tests the serial port.

Not in it: held keys through USB (use `ctl key NAME 1`), the real speed of the flash chip, a battery that runs down. The real
calculator stays the last proof of a release.
