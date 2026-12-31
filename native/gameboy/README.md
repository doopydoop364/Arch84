# Game Boy

A program for EVOKER 2 that plays Game Boy games, written for this project: no sound, no Game Boy Color. Arch84 starts it like any other program.

    bash build.sh OUT                                # gameboy.evapp, and demo.gb, a small program of our own to try it with
    python3 send.py OUT/gameboy.evapp OUT/demo.gb    # restarts the calculator and sends them
    gameboy                                          # at the prompt

On a calculator with the network: `sudo pacman -Sy gameboy`. A new version for that package: its number in `repo/src/gameboy/PKGINFO`, then
`python3 tools/mkevapp.py gameboy OUT/gameboy.evapp` and `python3 tools/mkrepo.py`.

Keys: the arrows; 2ND is A, ALPHA is B, MODE is START, the X key is SELECT. CLEAR ends the game and saves, if its cartridge has a battery.
GRAPH shows how fast it runs: pictures a second, how many of them were drawn, how much of the time the processor worked.

- `gb_cpu.c` is the processor, `gb.c` the rest (picture, timer, interrupts, buttons, cartridges MBC1, 2, 3 without its clock, and 5), `main.c` the program
  on the calculator. A line is drawn at once, so games that change the picture in the middle of a line look different.
- A game stays in the Archive, in one piece, and is read from there. A save is a file, too: `GB` and six digits, made from the game's header.
- Late pictures are left out (at most four of five), so a game keeps its speed. On the emulated calculator nothing is left out: 59 pictures a second, 5 to 29 %
  of the time (2026-12-31, six games). The real calculator is slower, as the emulated one does not count waiting for memory; not measured yet.
- Tried on the PC (2026-12-31) with 40 free games of gbdev/database, a minute each with random keys: 38 run. Not: one that looks for emulators and stops,
  one that is only for the Game Boy Color. Of 118 of the usual test programs (c-sp/game-boy-test-roms 7.0: mooneye, blargg, acid2 and others) 80 pass. Most of the others
  are about cycles that this one leaves out on purpose: the copying of the sprites (at once here), how much longer a line with sprites takes, sound.
- `test_gb.py`: random programs against a second processor in Python, random pictures against one worked out dot by dot, the timer, the cable, the window, the banks, and the demo.

Only free games, or your own. Never put a game into this repository.
