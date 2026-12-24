# Arch84 0.0.8 launcher. The system is split over small modules, so that each one compiles within the
# calculator's Python heap (or a few larger programs with several modules each, tools/bundle.py). This only draws
# "Arch84 booting" at once and loads A84BO, which loads the rest. Keep it small: it stays in memory
# until Arch84 ends.
import gc

# Collect after every 8 KB allocated. Otherwise nothing collects until the heap is full, and
# long-lived objects land scattered among the garbage: at the prompt the largest free block was
# 2.4 KB of 61 KB free, with this it is 26.9 KB (TI-84 Evo, 2026-12-22; no change in boot time).
try:
    gc.threshold(8192)
except (AttributeError, TypeError):
    pass        # desktop Python has other thresholds
try:
    import ti_graphics as _d        # not ti_draw, which takes 20 s to load (see A84FS)
    _d.setColor((0, 0, 0))
    _d.fillRect(0, 30, 320, 210)
    _d.setColor((225, 225, 225))
    _d.drawString("Arch84 booting", 0, 33)
except Exception:
    _d = None
try:
    from time import ticks_ms
    _t = ticks_ms()
except ImportError:
    _t = 0

_BUILD = ""         # and this: which build it is, "TIME.COMMIT"
_LEFT = ""          # the parts that are not installed and their modules, " bc BC BX vm VM " (tools/a84update.py)
_BUNDLES = ()       # deploy.py --bundle fills this in: (program, what it holds), see tools/bundle.py
# On a small heap no bundle is tried (the first asks for enough for all): single modules need less room.
gc.collect()        # what the home screen or the last run of this left would count as used
_ok = _BUNDLES != () and (not hasattr(gc, "mem_free") or gc.mem_free() >= _BUNDLES[0][2])
if _BUNDLES != ():
    # The programs are lists of small texts, _T (tools/bundle.py, chop): compiled one at a time, each freed at once.
    # A program that compiled itself would keep all of its text until its last line.
    import builtins
    _imp0 = __import__
    # the programs loaded so far, and the number of a name: they are counted up (A84SH.run, A84NM)
    builtins._seen = _seen = [""] + [id(n) >> 3 for n in (lambda **k: k)(**{"~": 0})]

    def _imp(n, *a):
        if _LEFT and " " + n[3:] + " " in _LEFT:
            raise ImportError(n)        # known: looking for a program that is not there takes 21 to 33 s
        try:
            m = _imp0(n, *a)
        except MemoryError:
            import sys
            if n[:3] == "A84" and not hasattr(sys.modules.get(n), "_T"):
                sys.modules.pop(n, None)        # half-loaded: without its later names
            raise
        if n[:3] == "A84":
            t = getattr(m, "_T", None)
            if t:
                m._T = None
                g = t.pop(0)
                try:
                    while t:
                        exec(t.pop(), g)
                except BaseException:
                    import sys
                    sys.modules.pop(n, None)
                    del t[:]            # a stale pointer to these would keep all of the failed program
                    g.clear()
                    raise
                if n[3:] not in _seen[0]:
                    _seen[0] += n[3:] + " "
        return m
    builtins.__import__ = _imp
if _ok:
    if _d is not None:
        _d.drawString("[*     ] " + _BUNDLES[0][1] + " (" + _BUNDLES[0][0] + ")", 0, 51)
    try:
        _imp(_BUNDLES[0][0])
    except (ImportError, MemoryError):
        import sys
        sys.modules.pop(_BUNDLES[0][0], None)
        _ok = False
        gc.collect()
from A84BO import load_all
_t = load_all(_d, _t, _BUNDLES, _ok, _BUILD, _LEFT)
del load_all
from A84KN import session
session(_t)
