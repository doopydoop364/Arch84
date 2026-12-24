# Driver executed BY MICROPYTHON:
#   micropython -X heapsize=N emu/run.py KEYSFILE LISTSFILE REPORTFILE
# KEYSFILE: key codes, one per line. LISTSFILE: json of stored lists
# (read at start if present, written at exit). REPORTFILE: json report.
import sys
import gc
import json
import micropython
from time import ticks_ms, ticks_diff

sys.path.insert(0, ".")
sys.path.insert(0, "emu")
import ti_system
import ti_sys
NODRAW = "nodraw" in sys.argv
if NODRAW:
    sys.path.remove("emu")      # ti_draw must not be importable: exercises the TiTerm path

    class ti_draw:
        CALLS = PIXELS = CHARS = 0
        LAST = {}
else:
    import ti_draw

kf, lf, rf = sys.argv[1], sys.argv[2], sys.argv[3]
ti_system.KFILE = open(kf)
ti_system.LISTDIR = lf
try:
    import os
    c = os.getenv("A84_SYS")
    if c:
        sys.path.insert(0, c)       # the bundled launcher and bundles, found before the separate modules
    ti_system.NETDIR = os.getenv("A84_NET")
    c = os.getenv("A84_CUT")
    if c:
        ti_system.CUT = int(c)
    c = os.getenv("A84_FAIL")
    if c:
        ti_system.FAIL = int(c)
except AttributeError:
    pass
rep = {"run_entries": []}      # free heap each time the shell starts (first boot, then every reboot)
gc.collect()
rep["heap_total"] = gc.mem_free() + gc.mem_alloc()
rep["free_start"] = gc.mem_free()
mn = [rep["free_start"], rep["free_start"]]   # [min free before gc, min after gc]
stack = [0]
samples = [0]


def hook(free):
    # The launcher must load everything itself (as on the device), so the shell can only be
    # watched from the first idle moment on: that reading stands for the first start.
    Shell = (sys.modules.get("A84SH") or sys.modules["A84SHBAK"]).Shell
    orig = Shell.run
    rep["run_entries"].append(free)

    def run(self):
        gc.collect()
        rep["run_entries"].append(gc.mem_free())
        return orig(self)
    Shell.run = run


def idle():
    samples[0] += 1
    a = gc.mem_free()
    if a < mn[0]:
        mn[0] = a
    gc.collect()
    b = gc.mem_free()
    if b < mn[1]:
        mn[1] = b
    s = micropython.stack_use()
    if s > stack[0]:
        stack[0] = s
    if "boot_free" not in rep:
        hook(b)
        rep["boot_free"] = b
        rep["boot_ms"] = ticks_diff(ticks_ms(), t_start)
        rep["boot_stores"] = ti_system.STORES
        rep["boot_recalls"] = ti_system.RECALLS
    rep["last_free"] = b
    if SHOT:
        rep.setdefault("free_log", []).append(b)
    if SHOT:
        rep.setdefault("screens", []).append(screen())
    rep["keys_used"] = ti_system.KPOS


SHOT = "shots" in sys.argv


def screen():
    if NODRAW:
        return [ti_system.ROWS[r] for r in sorted(ti_system.ROWS)]
    ys = sorted(ti_draw.LAST)
    return [ti_draw.LAST[y][1] for y in ys]


ti_system.ON_IDLE = idle
t_start = ticks_ms()
err = None
try:
    import ARCH84
except BaseException as e:
    err = repr(e)
    sys.print_exception(e, sys.stderr)
rep["error"] = err
if ti_system.NETDIR:
    try:
        os.remove(ti_system.NETDIR + "/screen")      # Arch84 has closed: its last frame is not on the screen any more
    except OSError:
        pass
rep["total_ms"] = ticks_diff(ticks_ms(), t_start)
gc.collect()
rep["end_free"] = gc.mem_free()
if "meminfo" in sys.argv:
    micropython.mem_info()
    micropython.qstr_info()          # the table of names: never gets smaller
rep["min_free_nogc"] = mn[0]
rep["min_free_gc"] = mn[1]
rep["stack_peak"] = stack[0]
rep["samples"] = samples[0]
rep["draw_calls"] = ti_draw.CALLS
rep["draw_pixels"] = ti_draw.PIXELS
rep["draw_chars"] = ti_draw.CHARS
rep["screen"] = screen()
rep["stores"] = ti_system.STORES
rep["recalls"] = ti_system.RECALLS
rep["keys_used"] = ti_system.KPOS
f = open(rf, "w")
json.dump(rep, f)
f.close()
