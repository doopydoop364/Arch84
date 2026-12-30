#!/usr/bin/env python3
"""cc.py -> the package repo/src/cc: without remarks and with one space for four, in parts of less than 20,000 characters (more is not allowed
in one file of a package). /usr/bin/cc puts them together. python3 repo/cc/split.py, then python3 tools/mkrepo.py"""
import io
import re
import tokenize
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / "src/cc/root"
MOST = 19000
START = '''#!/usr/bin/python
# cc: a C compiler. Its parts are in /usr/lib/cc; to read it: repo/cc/cc.py in the repository of Arch84
import gc
try:
    import array
except ImportError:
    sh.err("cc: this Arch84 is too old for it, or not the native one (sudo pacman -Syu)")
    raise SystemExit(1)

from A84A1 import parts
from A84CD import evict
evict()
if hasattr(gc, "mem_free") and gc.mem_free() < 140000:
    sh.err("cc: needs 140 KB of free memory, here are " + str(gc.mem_free() // 1000) + " (with EVOKER 2 there is enough)")
    raise SystemExit(1)

for _f in "%s":
    for _p in parts(sh.lines("/usr/lib/cc/" + _f)):
        exec(_p, globals())
    gc.collect()
        gc_()
raise SystemExit(cc(sh, argv[1:]))
'''


def small(text):
    lines = text.split("\n")
    inside = set()                                  # lines that begin inside of a text
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        if t.type == tokenize.COMMENT:
            i, k = t.start
            lines[i - 1] = lines[i - 1][:k].rstrip() or None
        elif t.type == tokenize.STRING:
            inside.update(range(t.start[0] + 1, t.end[0] + 1))
    out = []
    for i, ln in enumerate(lines, 1):
        if ln is None or not ln and out and not out[-1]:
            continue
        m = re.match(" *", ln).end()
        out.append(" " * (m if i in inside else (m + 3) // 4) + ln[m:])
    return "\n".join(out).strip("\n") + "\n"


def split(text):
    """-> parts, cut at empty lines before something at the left edge"""
    parts = [""]
    for piece in re.split(r"\n\n(?=\S)", text.rstrip("\n")):
        if len(parts[-1]) + len(piece) + 2 > MOST:
            parts.append("")
        parts[-1] += piece + "\n\n"
    return parts


def files():
    text = small((HERE / "cc.py").read_text())
    text = text[:text.index('if __name__ == "__main__":')]
    parts = split(text)
    names = "123456789"[:len(parts)]
    out = {"usr/lib/cc/" + n: p for n, p in zip(names, parts)}
    out["usr/bin/cc"] = START.replace("%s", names).replace("        gc_()\n", "")
    return out


if __name__ == "__main__":
    for n, s in files().items():
        (ROOT / n).parent.mkdir(parents=True, exist_ok=True)
        (ROOT / n).write_text(s)
        print(n, len(s))
