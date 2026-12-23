#!/usr/bin/env python3
"""Merge the modules Arch84 needs at boot into a few calculator programs (A84B1 ...).

  python3 tools/bundle.py [OUTDIR]     write the bundles and the launcher that loads them

Why: on the TI-84 Evo an import costs 3.6-5.3 s almost whatever the module's size (2.9 KB: 3.6 s,
14 KB: 4.1 s), and boot needs a dozen. Few larger programs load faster than many small ones.

How: the modules of one bundle share one namespace (top-level names must not clash: checked here),
comments and docstrings are dropped, and the last lines register the bundle in sys.modules under
every module's name, so `from A84FS import x` anywhere finds it without a search. Measured 2026-12-22:
no bundles 86 s to the prompt; these four 53 s.

In pieces: compiling needs about 4x the source in free heap, all at once, and what stays then lies
scattered over that room. So every program is a list of short texts, compiled one after
another (pieces(), chop()). Largest free block at the prompt, emulator: 46 KB instead of 10.
deploy.py --bundle sends them. The separate modules stay on the calculator: the launcher falls back
to them when a bundle is missing or does not fit, and the *BAK system uses only those.
"""
import ast
import os
import symtable
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# (program, line shown while it loads, modules in dependency order)
# The layout decides how scattered the heap is afterwards, more than anything else: a bundle whose compile
# fills the heap leaves what survives all over it. Largest free block of 53 KB at the prompt, 153-160 KB heap:
# these 10-17 KB; (FS CZ KN BT / ST CD PE PW LE CE NF / UI EX SH / GX) 3-5 KB, and saving then failed after a
# few commands. Check with several heap sizes before changing it: some layouts are good at only one.
BUNDLES = (
    ("A84B1", "Base system", ("A84FS", "A84CZ", "A84KN", "A84BT", "A84BO")),
    ("A84B2", "Display, parser", ("A84UI", "A84GX", "A84PE", "A84PW")),
    ("A84B3", "Storage, cmds", ("A84ST", "A84CD", "A84LE", "A84EN", "A84CE", "A84NF")),
    ("A84B4", "Shell", ("A84EX", "A84SH")),
)
# Loaded on demand, but always together: (modules in dependency order, program). A84KN.together tries
# these when there is room: compiling takes about 4 bytes of free heap per byte of source, so all of
# pacman in one 14 KB program needs 52 KB, more than there is after a few commands.
GROUPS = (
    (("A84PM", "A84PD"), ("A84B7",)),       # every pacman command (A84PX)
    (("A84PS", "A84PI"), ("A84B6",)),       # installing, removing a package (A84PX)
    (("A84SL", "A84SR"), ("A84B8",)),       # the first if, for, function ... (A84EX.execute)
    (("A84RM", "A84RE"), ("A84B9",)),       # search patterns (A84EX.helper)
    (("A84CS", "A84CA"), ("A84BA",)),       # sed (A84CD.load_command)
    (("A84CM", "A84CY", "A84SW"), ("A84B5",)),       # every save (A84KN.sync_run)
)
MARK = "_BUNDLES = ()"
STAMP = '_BUILD = ""'
FIRST = 80000      # free heap to try any bundle at all (the calculator starts with about 139,000)
# Used once, at login. It loads early, while the heap is empty, and unload() then drops its names from
# the shared namespace, which frees the code (popping it from sys.modules alone would free nothing).
ONCE = ("A84NF", "A84BT", "A84BO", "A84CE")


def strip(tree):
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)):
            b = n.body
            if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                    and isinstance(b[0].value.value, str):
                n.body = b[1:] or [ast.Pass()]
    return tree


def compact(code):
    # one space per level; ast.unparse writes each statement on one line, so this is safe
    out = []
    for ln in code.split("\n"):
        n = len(ln) - len(ln.lstrip(" "))
        if n % 4:
            raise ValueError("unexpected indentation: " + ln)
        out.append(" " * (n // 4) + ln[n:])
    return "\n".join(out)


def defined(src, name):
    t = symtable.symtable(src, name, "exec")
    return {s.get_name() for s in t.get_symbols() if s.is_assigned() and not s.get_name().startswith("__")}


def imported(node):
    if isinstance(node, ast.ImportFrom):
        return [node.module]
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    return []


def merge(name, mods, read):
    parts, owner, done = [], {}, []
    for m in mods:
        src = read(m)
        for n in defined(src, m):
            if n in owner:
                raise ValueError("%s: %s is defined by %s and %s" % (name, n, owner[n], m))
            owner[n] = m
        tree = strip(ast.parse(src))
        body = []
        for node in tree.body:
            inside = [i for i in imported(node) if i in mods]
            if inside:
                if inside[0] not in done:
                    raise ValueError("%s: %s needs %s first" % (name, m, inside[0]))
                if isinstance(node, ast.ImportFrom):
                    if any(a.asname or a.name == "*" for a in node.names):
                        raise ValueError(m + ": 'as' and * imports cannot be merged")
                    continue        # the names are already in this namespace
                if len(node.names) > 1 or node.names[0].asname:
                    raise ValueError(m + ": import one module per line")
                if any(isinstance(x, ast.Name) and x.id == inside[0] for x in ast.walk(tree)):
                    raise ValueError(m + ": uses " + inside[0] + " as an object")
                continue
            body.append(node)
        tree.body = body
        parts.append(compact(ast.unparse(tree)))
        done.append(m)
    parts.append("import sys\nfor _m in %r:\n sys.modules[_m] = sys.modules[__name__]\n" % (tuple(mods),))
    gone = {m: tuple(n for n in sorted(owner) if owner[n] == m) for m in mods if m in ONCE}
    if gone:
        parts.append("_once = %r\n" % gone)
    text = "\n".join(parts)
    compile(text, name, "exec")
    return text


# Characters compiled at once. The shell snippets (emu/shtest.py) that ran out of memory in one long session with a
# heap of 142, 146, 150.5, 153 KB: whole programs 162, 83, 7, 2; pieces of 2000: -, 69, 2, 1; 600: 33, 1, 1, 2; 400: 3, 4, 0, 0
PIECE = 400


def split_class(node):
    # class X with all methods -> class X with the first ones, then the others put in one at a time
    names = {f.name for f in node.body if isinstance(f, ast.FunctionDef)}
    first, rest, size = [], [], 0
    for n in node.body:
        uses = {x.id for x in ast.walk(n) if isinstance(x, ast.Name)} & names
        if isinstance(n, ast.FunctionDef):
            if any(isinstance(x, ast.Name) and x.id == "super" for x in ast.walk(n)) or n.decorator_list:
                raise ValueError(node.name + "." + n.name + ": super() and decorators cannot be split")
            size += len(ast.unparse(n))
            if size < PIECE // 2 or n.name.startswith("__"):
                first.append(n)
                continue
            f = ast.parse(ast.unparse(n)).body[0]
            f.name = "_f"
            rest.append(ast.unparse(f) + "\n%s.%s = _f" % (node.name, n.name))
        elif uses:
            raise ValueError(node.name + ": a class variable uses the method " + min(uses))
        else:
            first.append(n)
    node.body = first or [ast.Pass()]
    return [ast.unparse(node)] + rest


def pieces(text):
    """the program in parts that are compiled one after another. Compiling takes about 4 bytes of free heap per byte
    of source, all at once: a 14 KB program needed 50 KB and left what stays scattered all over them."""
    units = []
    for n in ast.parse(text).body:
        s = ast.unparse(n)
        units += split_class(n) if isinstance(n, ast.ClassDef) and len(s) > PIECE else [s]
    out = [""]
    for u in units:
        u = compact(u) + "\n"
        if out[-1] and len(out[-1]) + len(u) > PIECE:
            out.append("")
        out[-1] += u
    for p in out:
        compile(p, "piece", "exec")
    return out


def chop(text):
    # a program that compiles itself piece by piece when it is imported
    if len(text) < 1500:
        return text
    return "for _s in (" + ",\n".join(repr(p) for p in pieces(text)) + "):\n exec(_s)\n_s = _f = None\n"


def slim(name, read):
    # a module sent on its own: only the comments and docstrings go
    text = compact(ast.unparse(strip(ast.parse(read(name))))) + "\n"
    compile(text, name, "exec")
    return text


def read_root(name):
    with open(os.path.join(ROOT, name + ".py")) as f:
        return f.read()


def build_id():
    # "TIME.COMMIT": the commit this tree is; "+" when it has changes on top. An exported tree (git archive)
    # has it in tools/BUILD, which git fills in
    import subprocess
    with open(os.path.join(ROOT, "tools", "BUILD")) as f:
        s = f.read().strip()
    if not s.startswith("$"):
        return s
    try:
        git = lambda *a: subprocess.run(["git", "-C", ROOT] + list(a), capture_output=True, text=True, check=True).stdout.strip()
        return git("log", "-1", "--format=%ct.%h") + ("+" if git("status", "--porcelain", "-uno") else "")
    except (OSError, subprocess.CalledProcessError):
        return ""


def build(read=read_root, stamp=None):
    """[(program, source)]: the modules (merged or on their own), the boot bundles, then the launcher."""
    import deploy
    group = {p: mods for mods, progs in GROUPS for p in progs}
    out = [(m, chop(merge(m, group[m], read) if m in group else slim(m, read))) for m in deploy.MODULES]
    out += [(p, chop(merge(p, mods, read))) for mods, progs in GROUPS for p in progs if p not in deploy.MODULES]
    # the boot bundles only hand over their pieces: the loader frees each one as soon as it is compiled
    out += [(b, "T = [" + ",\n".join(repr(p) for p in reversed(pieces(merge(b, mods, read)))) + "]\nG = globals()\n")
            for b, label, mods in BUNDLES]
    src = read("ARCH84")
    if src.count(MARK) != 1:
        raise ValueError("ARCH84.py: expected one line " + MARK)
    if src.count(STAMP) != 1:
        raise ValueError("ARCH84.py: expected one line " + STAMP)
    src = src.replace(STAMP, '_BUILD = "%s"' % (build_id() if stamp is None else stamp))
    out.append(("ARCH84", src.replace(MARK, "_BUNDLES = %r" % (tuple((b, l, FIRST if b == BUNDLES[0][0] else len(dict(out)[b]) + 16000) for b, l, m in BUNDLES),))))
    return out


if __name__ == "__main__":
    for prog, text in build():
        print("%s %6d B" % (prog, len(text)))
        if len(sys.argv) > 1:
            os.makedirs(sys.argv[1], exist_ok=True)
            with open(os.path.join(sys.argv[1], prog + ".py"), "w") as f:
                f.write(text)
