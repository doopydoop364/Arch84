# Game Boy

A program for EVOKER 2 that plays Game Boy games, written for this project: no sound, no Game Boy Color. Arch84 starts it like any other program.

    bash build.sh OUT                                # gameboy.evapp, and demo.gb, a small program of our own to try it with
    python3 send.py OUT/gameboy.evapp OUT/demo.gb    # restarts the calculator and sends them
    gameboy                                          # at the prompt

Keys: the arrows; 2ND is A, ALPHA is B, MODE is START, the X key is SELECT. CLEAR ends the game and saves, if its cartridge has a battery.

- `gb_cpu.c` is the processor, `gb.c` the rest (picture, timer, interrupts, buttons, cartridges MBC1, 3 without its clock, and 5), `main.c` the program
  on the calculator. A line is drawn at once, so games that change the picture in the middle of a line look different.
- A game stays in the Archive, in one piece, and is read from there. A save is a file, too: `GB` and six digits, made from the game's header.
- Late pictures are left out (at most four of five), so a game keeps its speed. Measured on the emulated calculator: 100 pictures in 0.54 to 0.63 s, a Game Boy
  takes 1.67 s. The real calculator is slower, as the emulated one does not count waiting for memory; not measured yet.
- `test_gb.py`: random programs against a second processor in Python, random pictures against one worked out dot by dot, and the demo.

Only free games, or your own. Never put a game into this repository.
