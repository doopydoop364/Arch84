# CAS84

An algebra program for the TI-84 Evo's Python App. It does not need Arch84. The native Arch84 has the same algebra (`core.py`) as its command `cas`.

| Type | You get |
| --- | --- |
| `x^2-9` | simplified, factored, a decimal |
| `x^2-5x+6=0` | the solutions, exact when there is a way, decimals otherwise |
| `v=pi r^2 h, r` | solved for `r` |
| `x+y=3,x-y=1` | a system |
| `x^2<4` | an inequality |
| `d(x^3)`, `int(x e^x)`, `int(x^2,0,3)` | derivative, integral, area |
| `lim(sin(x)/x,x,0)`, `sum(k^2,k,1,10)`, `taylor(sin(x),0,5)` | limit, sum, series |
| `study(x^3-3x)`, `tangent(x^2,3)` | zeros, max, min, inflection; the tangent line |
| `[1,2;3,4]*[5;6]`, `det([..])`, `inv([..])`, `rref([..])` | matrices |
| `prime(360)`, `gcd(12,18)`, `lcm(12,18)` | whole numbers |

Keys: the five keys under the screen are the menus. `mode` turns the steps on and off. `2nd` + up / down scrolls, up / down brings
back earlier lines, `sto` types `=`, `2nd` + `1` `2` `3` type `[` `]` `;`. `clear` twice on an empty line ends it, `2nd` + `mode` at once.

- `core.py` the algebra (no screen), `ui.py` the screen, `sim.py` the screen as a picture on the PC.
- `python3 cas84/build.py OUTDIR` writes `CAS84.py` (the starter, for RAM: the Python App lists only that) and `CAS84D.py`
  (the program, for the Archive).
- Tests: `python3 test_cas84.py`, and `emu/castest.py` for the memory.
