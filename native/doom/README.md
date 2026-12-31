# Doom beside Arch84

EVOKER 2 comes with the original Doom engine as a program (by EVOKER's author, GPL 2 or later). Whole it takes 2.6 MB of the Archive and 390 KB of
memory: too much with Arch84 on the calculator. This makes it fit.

    bash build.sh --shareware OUT [LEVELS]   # downloads the shareware file (or: your own DOOM1.WAD in its place); levels 1,2,3 unless you say others (1 and one of 3, 5, 7 must be there: New Game, the demo)
    python3 send.py OUT                      # restarts the calculator and sends it
    doom                                     # at the prompt

- `trimwad.py` leaves only the chosen levels and what they use, and makes neighbouring columns of a picture equal when they look nearly alike (EVOKER's
  `mkwad.py` stores equal ones once). Levels 1 to 3: 1.44 MB in place of 2.38.
- `doom.patch`: smaller tables (what the levels need was measured with `apps/doom/test/host.c`), and after the last level that is there comes the ending.
  Loading a game first frees the things of the level (the original has all of them twice for a moment, 60 KB more in level 3).
  318 KB of memory (345 before 2026-12-31): Arch84 has 320 to 366 to lend, that depends on what the calculator did before. Level 6 needs more
  (`HEAP_MIN = 0x26800`). A saved game is put together in the picture's memory now. Compared on the PC with the larger tables: all 3836 pictures of
  the demo are the same, levels 1 to 3 can be saved, 1.4 % more work for the processor.
- The package `doom` has only the engine: `bash build.sh --engine OUT`, `python3 tools/mkevapp.py doom OUT/doom.evapp`, `python3 tools/mkrepo.py`. Its licence
  is GPL 2 or later (`repo/pkgs/doom-LICENSE.txt`, beside it on the mirror); its source is EVOKER 2 at the commit in `repo/src/doom/root/usr/share/licenses/doom`, and `doom.patch`.
- It still does not fit beside a running Arch84. So Arch84 saves, ends, gives it the whole memory, and starts again afterwards (`time.apps(i, 1)`,
  `mpflash/port/arch84_evapp.c`).
- Room: about 780 KB of the Archive stay free on an otherwise empty calculator. An update of Arch84 needs up to 630 KB of that: when
  the loader says that the Archive is nearly full, let it clean (ENTER). Tried on an emulated calculator (2026-12-30): 800 KB free before the update, 165 KB after it.

The shareware file may be passed on, but its licence forbids changing it, and ours is changed (smaller): so every computer makes its own.
Never put the game data, or pictures of it, into this repository.
