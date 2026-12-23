# Doom on the TI-84 Evo: the PC test

The real engine cannot run (no way to run compiled programs), so this draws Doom's real map in Python: flat colours, one per wall.
Nothing of Doom's data is here. With your own copy (the shareware one is enough):

    python3 convert.py DOOM1.WAD E1M1 mapd.py
    python3 walk.py             # walks through E1M1, prints the work per frame, writes walk.png

Measured on 2026-12-23. The calculator: 30,000 rounds of a small loop 412 ms (152 times slower than MicroPython on the PC);
one rectangle 5.2 ms (8x8), 7.3 (8x80), 10.6 (80x80), 11.8 (320x160). Memory: map 67 KB as tuples, engine 4 KB.

| columns | rectangles walking / turning | estimated frames a second |
|---|---|---|
| 40 | 25 / 95 | 2.7 / 1.2 |
| 27 | 24 / 73 | 2.8 / 1.5 |
| 20 | 16 / 54 | 3.5 / 1.9 |

So: 40 columns when walking or standing, 20 while turning. That is just at the limit of 2 frames a second set beforehand, without
monsters. Next: held keys on the calculator, the map packed into bytes, then a walkable program outside Arch84.
