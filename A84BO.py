# A84BO: the start-up screen and loading all modules, for the launcher (Arch84 module). It leaves the memory when the
# prompt is there: as part of the launcher it would stay (a running program keeps the code of all its functions).
#
# Compiling some twenty modules takes a while, so there is a line for every one while it loads ("Filesystem (A84FS)":
# what it is, then its name), drawn with a few calls of the built-in ti_graphics (as TD in A84FS) (same look as A84GX: 18 px rows, 10 px characters, text at
# row top + 20); the real terminal then replays those lines.
import gc

_d = None
try:
    from time import ticks_ms as _ms, ticks_diff as _tdiff
except ImportError:
    _ms = None

_SPIN = ("*     ", "**    ", "***   ", " ***  ", "  *** ", "   ***", "    **", "     *")
_lines = []     # finished boot lines (replayed into the real terminal)
_pend = [""]    # the running step, drawn after them
_frame = [0]
_last = [0]    # time of the last frame change
_cur = [""]     # module being loaded


_sh = [[]]       # what each screen row shows now: only rows that changed are redrawn
_col = [None]    # the colour last set (skip redundant set_color calls)


def _setc(c):
    if _col[0] != c:
        _d.setColor(c)
        _col[0] = c


def _paint():
    if _d is None:
        return
    try:
        # 11 rows: "Arch84 booting", one line per module and the summary fit
        # exactly, so nothing scrolls and a step redraws just 2 rows
        rows = _lines[-11:]
        if _pend[0] != "":
            rows = _lines[-10:] + ["[" + _SPIN[_frame[0]] + "] " + _pend[0]]
        old = _sh[0]
        for i in range(len(rows)):
            t = rows[i]
            if i < len(old) and old[i] == t:
                continue
            y = i * 18
            _setc((0, 0, 0))
            _d.fillRect(0, y + 30, 320, 18)
            x = 0
            if t[:1] == "[" and t[7:8] == "]":
                inner = t[1:7]
                if "*" in inner or "FAIL" in inner:
                    c = (235, 60, 60)
                elif "OK" in inner:
                    c = (0, 200, 0)
                else:
                    c = (230, 200, 0)
                parts = (("[", (225, 225, 225)), (inner, c), ("]", (225, 225, 225)),
                         (t[8:], (225, 225, 225)))
            else:
                parts = ((t, (225, 225, 225)),)
            for p in parts:
                if p[0] != "":
                    _setc(p[1])
                    _d.drawString(p[0], x, y + 33)
                    x += 10 * len(p[0])
        for i in range(len(rows), len(old)):
            _setc((0, 0, 0))
            _d.fillRect(0, i * 18 + 30, 320, 18)
        _sh[0] = rows
    except Exception:
        pass        # never let the splash stop the boot


_all = [False]   # every module is in memory already: the steps below have nothing to load or to show


def _step(name):
    if _all[0]:
        gc.collect()
        return
    # Finish the previous module's line and start "[***   ] Loading name".
    # An import blocks (nothing can redraw while it compiles), so the frame
    # advances by the time that passed since the last one (one per 90 ms, the
    # same speed as the animation in the other boot steps), at least one.
    if _cur[0] != "":
        _lines.append("[  OK  ] " + _cur[0])
    _cur[0] = name
    _pend[0] = name
    gc.collect()        # room for the next compile (3-6 KB less heap needed)
    n = 1
    if _ms is not None:
        t = _ms()
        n = _tdiff(t, _last[0]) // 90
        if n < 1:
            n = 1
        _last[0] = t
    _frame[0] = (_frame[0] + n) % 8
    _paint()


def _done(line):
    _pend[0] = ""
    _lines.append(line)
    _paint()


def leave(cd, left):
    # commands of parts that are not installed: out of the table of commands, into A84CD.AWAY ("PART COMMANDS" lines)
    part = ""
    of = {}
    for w in left.split():
        if w[:1].isupper():
            of[w] = part
        else:
            part = w
    keep = away = ""
    for line in cd.MODS.split("\n"):
        if line[:2] in of:
            away += of[line[:2]] + line[2:] + "\n"
        elif line:
            keep += line + "\n"
    cd.MODS = keep
    cd.AWAY = away


def iso(sh, first=["Plug in the cable and type\narchinstall\n"]):
    # the prompt of the starter (tools/a84release.py, starter_of), which has little more than archinstall. (No names of this
    # module in here: they are dropped after the start)
    if first:
        sh.out(first.pop())
        sh.flush_out()
    return "root@archiso " + ("~" if sh.cwd == sh.k.env.get("HOME") else sh.cwd) + " # "


def load_all(d, t0, bundles, first, build, left=""):
    # loads everything -> (terminal, its first line). first: did the launcher get the first bundle?
    global _d
    _d = d
    _lines.append("Arch84 booting")
    _sh[0] = ["Arch84 booting"]             # (drawn by the launcher)
    _col[0] = (225, 225, 225)
    _last[0] = t0
    miss = not first
    if first:
        _sh[0].append("")
        _cur[0] = bundles[0][1] + " (" + bundles[0][0] + ")"
        for b, l, n in bundles[1:]:
            # one program holding several modules: each import costs seconds just to find the
            # file. If it is missing or does not fit, the imports below load its modules one by one.
            # Without the memory to compile it, do not even try: a failed try leaves its names behind.
            gc.collect()
            if hasattr(gc, "mem_free") and gc.mem_free() < n:
                miss = True
                break
            _step(l + " (" + b + ")")
            try:
                __import__(b)
            except (ImportError, MemoryError):
                import sys
                sys.modules.pop(b, None)
                _cur[0] += " skipped"
                miss = True
                gc.collect()
    _all[0] = not miss          # drawing a line for each module that is there already took 8 s
    try:
        _step("Filesystem (A84FS)")
        import A84FS
        _lines[0] = "Arch84 " + A84FS.VERSION + " booting"
        A84FS.BUILD = build
        # This order matters on a small heap: the big compiles first, the shell (which needs most of
        # them) late. Any other order tried needed 3-18 KB more.
        _step("Text terminal (A84UI)")
        import A84UI
        _step("Color display (A84GX)")
        import A84GX
        _step("Core commands (A84CD)")
        import A84PW
        gc.collect()
        import A84CD
        if left:
            A84FS.LEFT = left
            leave(A84CD, left)
        _step("Command runner (A84EX)")
        import A84EX
        _step("FS compression (A84CZ)")
        import A84CZ
        _step("Kernel (A84KN)")
        import A84KN
        _step("Shell, startup (A84SH)")
        import A84SH
        gc.collect()
        import A84BT        # used by Kernel() and the login only, but it needs room to compile: load it early
        _step("List storage (A84ST)")
        import A84ST
    except Exception as e:
        _pend[0] = ""
        _done("[FAILED] " + _cur[0])
        _done(str(e)[:32])
        raise
    try:
        # `import random` looks through all programs first (15 s); the built-in module is there under this name at once
        import sys
        import urandom
        sys.modules["random"] = urandom
        if _ms is not None:
            urandom.seed(_ms())         # (or it begins with the same numbers each time)
    except ImportError:
        pass
    note = ""
    if _ms is not None:
        n = _tdiff(_ms(), t0)
        note = " (" + str(n // 1000) + "." + str(n // 100 % 10) + "s)"
    if _cur[0] != "":
        _lines.append("[  OK  ] " + _cur[0])
    _cur[0] = ""
    _done("[  OK  ] Loaded modules" + note)
    line = "Arch84 " + A84FS.VERSION + " booting\n"
    if " archiso " in left:
        A84SH.Shell.prompt = iso
    # with the start-up lines on screen already: carry them into the terminal
    term = A84GX.pick_term(A84FS.TI, A84FS.TD, line if _d is None else "".join([x + "\n" for x in _lines]))
    if hasattr(term, "td") and hasattr(gc, "mem_free"):
        # the drawing of the text terminal is not needed beside the colour one
        for n in ("draw", "paint", "post", "reset", "close"):
            delattr(A84UI.TiTerm, n)
        del A84GX.pick_term
    return term, line
