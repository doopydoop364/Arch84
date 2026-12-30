# cc: C on the calculator

```
sudo pacman -S cc
cc hello.c            # makes a.out; cc -o hello hello.c names it
./a.out               # or: crun [-m KILOBYTES] a.out
```

Installing needs 150 KB of the Archive (`df`). `No space left on device`: `sudo pacman -Sc`, then `reboot`, and ENTER if it asks to free the space of old saves.

Compiling needs 140 KB of free memory (EVOKER 2). Up to now all of this ran on emulated calculators only. Running works with EVOKER 1 too, for programs that need little memory.

**What it knows:** `int`, `unsigned`, `char`, `short`, `long` (32 bits, as `int`), `float`, `bool`, pointers, arrays, `struct`, `union`, `enum`, `typedef`, function pointers, all statements (`goto` too), initializers with `.name =` and
`[i] =`, `#define` (with arguments), `#if`, and functions with any number of arguments.

**What differs from C elsewhere:** `double` is as small as `float`. These give an error: `long long`, bit-fields, functions that return a `struct`, compound literals, `#include "file"`.
Up to 26 brackets or calls inside each other work.

**Functions:** `printf`, `sprintf`, `snprintf`, `puts`, `putchar`, `getchar`, `fgets`, `scanf` (no files); `malloc`, `calloc`, `free`, `exit`, `abort`, `rand`, `srand`, `qsort`, `abs`, `atoi`, `atof`; `time`; most of `string.h`,
`ctype.h` and `math.h` (`sin` and `sinf` are the same here). One that is missing gives an error when compiling. Of the calculator, without any `#include`:

| Function | What it does |
| --- | --- |
| `cls()` | clears the screen (320 x 210) |
| `color(r, g, b)` | the colour of what comes next, 0 to 255 each |
| `rect(x, y, w, h)`, `line(x0, y0, x1, y1)`, `pixel(x, y)`, `text(x, y, s)` | draw |
| `key()` | the key that was pressed (the numbers of TI's `get_key`), or 0 |
| `msleep(ms)`, `millis()` | wait; a clock in thousandths of a second |

A picture stays until ENTER or CLEAR. Holding CLEAR stops a program. A wrong pointer ends it with `Segmentation fault`, `free()` of a wrong address and endless recursion have messages of their own.

**For changes:** edit `cc.py`, then `python3 repo/cc/split.py` and `python3 tools/mkrepo.py`. `python3 native/mpflash/tools/test_cc.py 400` compares it with gcc, `python3 test_compiler.py` tries it at the prompt. The machine:
`native/mpflash/port/arch84_cvm.c`.
