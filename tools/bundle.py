#!/usr/bin/env python3
"""Merge the modules Arch84 needs at boot into a few calculator programs (A84B1 ...).

  python3 tools/bundle.py [OUTDIR]     write the bundles and the launcher that loads them

Why: on the TI-84 Evo an import costs 3.6-5.3 s almost whatever the module's size (2.9 KB: 3.6 s,
14 KB: 4.1 s), and boot needs a dozen. Few larger programs load faster than many small ones.

How: the modules of one bundle share one namespace (top-level names must not clash: checked here),
comments and docstrings are dropped, and the last lines register the bundle in sys.modules under
every module's name, so `from A84FS import x` anywhere finds it without a search. Measured 2026-12-22:
no bundles 86 s to the prompt; four 53 s.

In pieces: compiling needs about 4x the source in free heap, all at once, and what stays then lies
scattered over that room. So every program is a list of short texts, compiled one after
another (pieces(), chop()). Largest free block at the prompt, emulator: 46 KB instead of 10.
deploy.py --bundle sends them. The separate modules stay on the calculator: the launcher falls back
to them when a bundle is missing or does not fit, and the *BAK system uses only those.
"""
import ast
import io
import tokenize
import keyword
import os
import symtable
import sys
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
# (program, line shown while it loads, modules in dependency order)
# The layout decides how scattered the heap is afterwards, more than anything else: a bundle whose compile
# fills the heap leaves what survives all over it. Largest free block of 53 KB at the prompt, 153-160 KB heap:
# these 10-17 KB; (FS CZ KN BT / ST CD PE PW LE CE NF / UI EX SH / GX) 3-5 KB, and saving then failed after a
# few commands. Check with several heap sizes before changing it: some layouts are good at only one.
# Two since 2026-12-23: with the programs compiled in pieces the size of a bundle matters less, and finding each costs the
# calculator 5 s. Largest free block at a heap of 133, 139, 159 KB: four bundles 20.9, 26.6, 46.3; FS..PW / ST..SH (these)
# 19.7, 25.6, 45.1; FS..BO / UI..SH 10.8, 16.7, 36.3; all in one 7.2, 13.1, 32.7.
BUNDLES = (
    ("A84B1", "System, display", ("A84FS", "A84CZ", "A84KN", "A84BT", "A84BO", "A84UI", "A84GX", "A84PE", "A84PW")),
    ("A84B2", "Storage, shell", ("A84ST", "A84CD", "A84LE", "A84EN", "A84CE", "A84NF", "A84EX", "A84SH")),
)
# Loaded on demand, but always together: (modules in dependency order, program). A84KN.together tries
# these when there is room: compiling takes about 4 bytes of free heap per byte of source, so all of
# pacman in one 14 KB program needs 52 KB, more than there is after a few commands.
GROUPS = (
    (("A84PM", "A84PD", "A84PX"), ("A84PX",)),       # every pacman command: one program to find
    (("A84PM", "A84PD", "A84PG", "A84PH"), ("A84PH",)),       # pacman's second half, without the planner
    (("A84PM", "A84PD"), ("A84B7",)),       # makepkg (A84PK)
    (("A84TK", "A84PM", "A84PD", "A84YS", "A84IN"), ("A84IN",)),       # archinstall, pacstrap, with all they use
    (("A84YS", "A84PQ"), ("A84PQ",)),       # questions, pacman -Q, -Si, -Ss: the program of that name brings the table too
    (("A84PS", "A84PI", "A84TR"), ("A84B6",)),       # installing a package, with the undo log (A84PG)
    (("A84TR", "A84PR"), ("A84PR",)),       # removing one, the same
    (("A84NS", "A84NT"), ("A84BE",)),       # the network link (A84PX.net)
    (("A84BM", "A84PN", "A84PC"), ("A84BF",)),      # what pacman downloads with it (A84PX.net)
    (("A84SL", "A84SR"), ("A84B8",)),       # the first if, for, function ... (A84EX.execute)
    (("A84RM", "A84RE"), ("A84B9",)),       # search patterns (A84EX.helper)
    (("A84CS", "A84CA"), ("A84BA",)),       # sed (A84CD.load_command)
    (("A84A1", "A84A2", "A84A0"), ("A84A0",)),       # startx: the desktop with its launcher, and python: every app needs it
    (("A84CM", "A84CY", "A84CV", "A84SW"), ("A84B5",)),       # every save (A84KN.sync_run)
)
SHIPPED = 'SHIPPED = ""'
PACKS = 'PACKS = ""'
MARK = "_BUNDLES = ()"
STAMP = '_BUILD = ""'
FIRST = 80000      # free heap to try any bundle at all (the calculator starts with about 139,000)
# Used once, at login. It loads early, while the heap is empty, and unload() then drops its names from
# the shared namespace, which frees the code (popping it from sys.modules alone would free nothing).
ONCE = ("A84NF", "A84BT", "A84BO", "A84CE", "A84A2", "A84A1")


def strip(tree):
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)):
            b = n.body
            if b and isinstance(b[0], ast.Expr) and isinstance(b[0].value, ast.Constant) \
                    and isinstance(b[0].value.value, str):
                n.body = b[1:] or [ast.Pass()]
    return tree


BLOCK = ("if ", "if(", "for ", "while ", "def ", "class ", "try:", "except", "else:", "elif ", "finally:", "with ", "@")


def tight(text):
    # without the spaces that only separate operators: a space stays between two words, and in front of a line
    word = lambda c: c.isalnum() or c == "_" or ord(c) > 127
    rows = text.split("\n")
    cut = {}
    last = None
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        if last and t.start[0] == last.end[0] and t.start[1] > last.end[1] and t.string.strip() and last.string.strip() \
                and not (word(last.string[-1]) and (word(t.string[0]))):
            cut.setdefault(t.start[0], []).append((last.end[1], t.start[1]))
        last = t
    for r in cut:
        for a, b in reversed(cut[r]):
            rows[r - 1] = rows[r - 1][:a] + rows[r - 1][b:]
    new = "\n".join(rows)
    if ast.dump(ast.parse(new)) != ast.dump(ast.parse(text)):
        raise ValueError("tight changed the program: " + text[:80])
    return new


def compact(code, wide=1 << 30):
    # one space per level, and as many statements on a line as fit there: MicroPython keeps a table of the lines of
    # every function. ast.unparse writes each statement on one line, so this is safe (and checked)
    # wide: no line is made longer than this
    lines = []
    for ln in code.split("\n"):
        if ln:
            n = len(ln) - len(ln.lstrip(" "))
            lines.append((n // 4, ln[n:]))
    out = []
    i = 0
    while i < len(lines):
        n, t = lines[i]
        i += 1
        if t.startswith(BLOCK) and t[0] != "@":
            # a block of plain statements only goes behind its header
            j = i
            while j < len(lines) and lines[j][0] == n + 1 and not lines[j][1].startswith(BLOCK):
                j += 1
            if j > i and (j == len(lines) or lines[j][0] <= n) and n + len(t) + sum(len(x) + 1 for _, x in lines[i:j]) <= wide:
                t += ";".join(x for _, x in lines[i:j])
                i = j
        elif t[0] != "@":
            while i < len(lines) and lines[i][0] == n and not lines[i][1].startswith(BLOCK) and n + len(t) + len(lines[i][1]) < wide:
                t += ";" + lines[i][1]
                i += 1
        out.append(" " * n + t)
    text = "\n".join(out)
    if ast.dump(ast.parse(text)) != ast.dump(ast.parse(code)):
        raise ValueError("compact changed the program: " + text[:80])
    return text


def keywords():
    # names used as keyword arguments anywhere: such a parameter keeps its name
    out = set()
    files = [os.path.join(ROOT, n) for n in os.listdir(ROOT) if n[:3] in ("A84", "ARC", "tes") and n[-3:] == ".py"]
    for d, _, names in os.walk(os.path.join(ROOT, "repo", "src")):
        files += [os.path.join(d, n) for n in names]
    for p in files:
        try:
            with open(p) as f:
                tree = ast.parse(f.read())
        except (SyntaxError, ValueError):
            continue                    # (not Python)
        out |= {k.arg for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords}
    return out


KEEP = []


def shorten(text):
    """local variables get names of one letter: MicroPython keeps every name it ever met, for good"""
    if not KEEP:
        KEEP.append(keywords())
    tree = ast.parse(text)
    tops = {}

    def scopes(t, top):
        for c in t.get_children():
            if c.get_type() == "function":
                tops.setdefault(top or (c.get_name(), c.get_lineno()), []).append(c)
                scopes(c, top or (c.get_name(), c.get_lineno()))
            else:
                scopes(c, top)
    scopes(symtable.symtable(text, "prog", "exec"), None)

    def visit(body):
        for f in body:
            if isinstance(f, ast.ClassDef):
                visit(f.body)
            elif isinstance(f, ast.FunctionDef):
                local(f, tops[(f.name, f.lineno)])
    visit(tree.body)
    return ast.unparse(tree)


def local(f, tables):
    nodes = [n for n in ast.walk(f) if n is not f]
    if any(isinstance(n, (ast.ClassDef, ast.Global)) for n in nodes):
        return
    keep = set(KEEP[0])
    used = {n.id for n in nodes if isinstance(n, ast.Name)}
    for n in nodes + [f]:
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            keep |= {a.asname or a.name for a in n.names}
        elif isinstance(n, ast.arguments):
            a = n.posonlyargs + n.args
            keep |= {x.arg for x in a[len(a) - len(n.defaults):] + n.kwonlyargs}
        if isinstance(n, ast.arg):
            used.add(n.arg)
    names = {}
    for t in tables:
        for s in t.get_symbols():
            if s.is_global():
                keep.add(s.get_name())
            else:
                names[s.get_name()] = 1
    short = [n for n in names if n in used or any(isinstance(x, ast.FunctionDef) and x.name == n for x in nodes)
             or any(isinstance(x, ast.ExceptHandler) and x.name == n for x in nodes)]
    short = [n for n in short if n not in keep and n[:1] != "."]
    taken = (used | keep | set(names)) - set(short)
    free = (c for c in list("abcdefghijklmnopqrstuvwxyz") + ["a" + c for c in "abcdefghijklmnopqrstuvwxyz"]
            + ["b" + c for c in "abcdefghijklmnopqrstuvwxyz"] if c not in taken and not keyword.iskeyword(c))
    new = {n: next(free) for n in sorted(short, key=lambda n: (len(n) > 1, n))}
    for n in nodes:
        if isinstance(n, ast.Name):
            n.id = new.get(n.id, n.id)
        elif isinstance(n, ast.arg):
            n.arg = new.get(n.arg, n.arg)
        elif isinstance(n, (ast.FunctionDef, ast.ExceptHandler)) and n.name:
            n.name = new.get(n.name, n.name)
        elif isinstance(n, ast.Nonlocal):
            n.names = [new.get(x, x) for x in n.names]


WORDS = {}


def words():
    """names that must stay: "all" anywhere, "import" and "attr" by what mentions them, per module"""
    if WORDS:
        return WORDS
    import builtins
    import gc
    import math
    import random
    import re
    import time
    import deploy
    ident = lambda s: set(re.findall(r"[A-Za-z_][A-Za-z_0-9]*", s))
    keep = set(dir(builtins)) | keywords() | {"ti", "td", "OWN"}
    for o in (str, bytes, bytearray, list, dict, set, tuple, int, float, (0 for _ in ()), BaseException, OSError, print,
              StopIteration, type, ast, sys, gc, math, random, time):
        keep |= set(dir(o))
    keep |= ident(read_root("ARCH84"))
    # other programs know these: packages, the documented toolkit, the emulator
    files = [os.path.join(ROOT, "emu", n) for n in os.listdir(os.path.join(ROOT, "emu")) if n.endswith(".py")]
    for d, _, names in os.walk(os.path.join(ROOT, "repo", "src")):
        files += [os.path.join(d, n) for n in names]
    files += [os.path.join(ROOT, "docs", n) for n in os.listdir(os.path.join(ROOT, "docs")) if n == "APPS.md"]
    for p in files:
        with open(p, errors="ignore") as f:
            keep |= ident(f.read())
    # (both at once: the tests build in two threads, and the other one must not see half of it)
    WORDS.update({"all": keep, "mentions": {m: mentions(ast.parse(read_root(m))) for m in deploy.MODULES}})
    return WORDS


NAMES = os.path.join(ROOT, "tools", "names.txt")
SHARED = {}


def identifiers(tree):
    """every (node, field) of a program that holds a name, and the names"""
    for n in ast.walk(tree):
        for field in {ast.Name: ("id",), ast.Attribute: ("attr",), ast.arg: ("arg",), ast.keyword: ("arg",), ast.FunctionDef: ("name",),
                      ast.ClassDef: ("name",), ast.ExceptHandler: ("name",), ast.alias: ("name", "asname"), ast.Global: ("names",),
                      ast.Nonlocal: ("names",)}.get(type(n), ()):
            v = getattr(n, field)
            if v:
                yield n, field, v


def may_change():
    """(names that several programs share and nothing outside of them knows, all names in use)"""
    import collections
    import re
    import deploy
    keep, parts = set(words()["all"]), set()
    seen, set_ = collections.Counter(), set()
    ident = lambda s: re.findall(r"[A-Za-z_][A-Za-z_0-9]*", s)
    tools = [os.path.join(ROOT, "tools", n) for n in os.listdir(os.path.join(ROOT, "tools")) if n.endswith(".py")]
    for p in tools + [os.path.join(ROOT, "deploy.py")]:         # (they look for some lines in the programs)
        with open(p) as f:
            for n in ast.walk(ast.parse(f.read())):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    keep.update(ident(n.value))
                elif isinstance(n, ast.Attribute):              # (the bridge uses A84NT.KEYS and more)
                    keep.add(n.attr)
                elif isinstance(n, ast.ImportFrom):
                    keep.update(a.name for a in n.names)
    for m in deploy.MODULES:
        tree = strip(ast.parse(read_root(m)))
        here = set()
        for n, field, v in identifiers(tree):
            v = v if isinstance(v, list) else v.split(".")
            here.update(v)
            if isinstance(n, (ast.FunctionDef, ast.ClassDef, ast.arg)) or isinstance(getattr(n, "ctx", None), ast.Store):
                set_.update(v)
        seen.update(here)
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str):
                found = ident(n.value)
                keep.update(found)
                parts.update(x for x in found if x[-1] == "_" and len(x) > 1)
    return {n for n in seen if seen[n] > 1 and n in set_ and n not in keep and len(n) > 3 and n[:2] != "__" and n[:3] != "A84"
            and not any(n.startswith(x) for x in parts)}, set(seen) | keep


def shared():
    """names.txt: {name: short one}. The short ones stay the same from build to build, a backup copy of one program can
    then still work with newer ones. `python3 tools/bundle.py --names` adds what is new"""
    if not SHARED and os.path.exists(NAMES):
        with open(NAMES) as f:
            SHARED.update(ln.split() for ln in f if ln.strip())
    return SHARED


def add_names():
    ok, used = may_change()
    old = dict(shared())
    new = {n: x for n, x in old.items() if n in ok}         # (one that must not change any more goes)
    up = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    free = (a + b for a in up for b in up if a + b not in used and a + b not in old.values() and not keyword.iskeyword(a + b))
    for n in sorted(ok - set(new)):
        x = next(free, None)
        if x is None:
            break
        new[n] = x
    with open(NAMES, "w") as f:
        f.write("".join("%s %s\n" % x for x in sorted(new.items())))
    SHARED.clear()
    return len(new), len(set(new) - set(old)), len(set(old) - set(new))


def common(text, known=()):
    """the names that programs share, short: the same change everywhere, to a name nothing else has, changes nothing else"""
    new = {n: x for n, x in shared().items() if n not in known}
    tree = ast.parse(text)
    for n, field, v in list(identifiers(tree)):
        setattr(n, field, [new.get(x, x) for x in v] if isinstance(v, list) else new.get(v, v))
    return ast.unparse(tree)


def mentions(tree):
    """(names a program gets from others, the attributes it uses, the classes it derives from)"""
    names, attrs, bases = set(), set(), set()
    for n in ast.walk(tree):
        if isinstance(n, ast.ImportFrom):
            names |= {a.name for a in n.names}
        elif isinstance(n, ast.Attribute):
            attrs.add(n.attr)
        elif isinstance(n, ast.FunctionDef):
            attrs.add(n.name)           # (sh.helper("A84SX").match: a method called match somewhere else keeps its name)
        elif isinstance(n, ast.ClassDef):
            bases |= {b.id for b in n.bases if isinstance(b, ast.Name)}
            attrs |= members(n)
    return names, attrs, bases


def members(cls):
    out = {x.name for x in cls.body if isinstance(x, (ast.FunctionDef, ast.ClassDef))}
    for x in cls.body:
        if isinstance(x, ast.Assign):
            out |= {y.id for t in x.targets for y in ast.walk(t) if isinstance(y, ast.Name)}
    return out


def pool(first, taken):
    for a in [""] + list(first):
        for b in first:
            if a + b not in taken and not keyword.iskeyword(a + b):
                yield a + b


def private(text, mods, known=()):
    """What only these modules know gets a name of a letter or two, the same ones in every program.

    MicroPython keeps every name it ever met, and its table of names doubles: at about 1,260 names the next one
    needs 5,136 bytes in one piece. Without them no program with a new name loads any more, until a restart.
    -> (text, {old global name: new})"""
    import re
    w = words()
    tree = ast.parse(text)
    nodes = list(ast.walk(tree))
    keep = set(w["all"]) | set(known)
    parts = set()
    for n in nodes:
        if isinstance(n, ast.Constant) and isinstance(n.value, str):
            found = re.findall(r"[A-Za-z_][A-Za-z_0-9]*", n.value)
            keep.update(found)
            parts.update(x for x in found if x[-1] == "_" and len(x) > 1)       # getattr(self, "t_" + name)
    got, attrs, bases = set(), set(), set()
    for m, (a, b, c) in w["mentions"].items():
        if m not in mods or len(mods) > 1 and m in ONCE:      # (those come back later, on their own)
            got |= a
            attrs |= b
            bases |= c
    fixed = lambda x: x in keep or len(x) < 3 or x[:2] == "__" or any(x.startswith(p) for p in parts)
    # global names: defined here, imported or reached through the module by nobody else, never a local name
    local_ = set()

    def scopes(t):
        for c in t.get_children():
            if c.get_type() == "function":
                local_.update(s.get_name() for s in c.get_symbols() if s.is_local() or s.is_parameter() or s.is_free())
            scopes(c)
    table = symtable.symtable(text, "prog", "exec")
    scopes(table)
    tops = {s.get_name() for s in table.get_symbols() if s.is_assigned() and not s.is_imported()}
    glob = {x for x in tops if not fixed(x) and x not in local_ and x not in got and x not in attrs}
    # attributes: of classes that have nothing to do with a class elsewhere, never set from outside
    own, foreign, cls = set(), set(), set()
    classes = [n for n in nodes if isinstance(n, ast.ClassDef)]
    here = {c.name for c in classes}
    for c in classes:
        names = members(c)
        for f in c.body:
            if isinstance(f, ast.FunctionDef) and f.args.args:
                me = f.args.args[0].arg
                for n in ast.walk(f):
                    if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and isinstance(n.value, ast.Name) \
                            and n.value.id == me:
                        names.add(n.attr)
                        n.mine = True
        alone = c.name not in bases and all(isinstance(b, ast.Name) and (b.id in here or b.id == "Exception") for b in c.bases)
        (own if alone else foreign).update(names)
        cls.update(members(c))
    for n in nodes:
        if isinstance(n, ast.Attribute) and not isinstance(n.ctx, ast.Load) and not getattr(n, "mine", False):
            foreign.add(n.attr)
    if any(c.name in bases for c in classes):
        own = set()         # (a class here is the base of one elsewhere: its bases here are, too)
    own = {x for x in own if not fixed(x) and x not in foreign and x not in attrs}
    glob -= cls             # a name in a class body looks like a global one
    used = {n.id for n in nodes if isinstance(n, ast.Name)} | {n.arg for n in nodes if isinstance(n, ast.arg)} | tops | local_ | got
    used_attrs = {n.attr for n in nodes if isinstance(n, ast.Attribute)} | cls | attrs
    low = "abcdefghijklmnopqrstuvwxyz"
    names = dict(zip(sorted(glob), pool(low.upper(), used | set(dir(__builtins__)))))
    at = dict(zip(sorted(own), pool(low, used_attrs)))
    inside = {id(x) for c in classes for x in c.body}
    inside |= {id(y) for c in classes for x in c.body if isinstance(x, ast.Assign) for y in ast.walk(x)}
    for n in nodes:
        if isinstance(n, ast.Name):
            n.id = at[n.id] if id(n) in inside and n.id in at else names.get(n.id, n.id)
        elif isinstance(n, (ast.FunctionDef, ast.ClassDef)):
            n.name = (at if id(n) in inside else names).get(n.name, n.name)
        elif isinstance(n, ast.Global):
            n.names = [names.get(x, x) for x in n.names]
        elif isinstance(n, ast.Attribute):
            n.attr = at.get(n.attr, n.attr)
    return ast.unparse(tree), names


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
        src = common(read(m))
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
            c = node.value if isinstance(node, ast.Expr) else None
            if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "whole" and c.args[0].value in done:
                continue            # whole("A84CM", ...): is here, but not in sys.modules yet, so it would load again
            if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "together" and {x.value for x in c.args[2:]} <= set(done):
                continue            # the same: they are in this program
            body.append(node)
        tree.body = body
        parts.append(ast.unparse(tree))
        done.append(m)
    parts.append("import sys\nfor _m in %r:\n sys.modules[_m] = sys.modules[__name__]\n" % (tuple(mods),))
    text, new = private(shorten("\n".join(parts)), mods)
    gone = {m: tuple(new.get(n, n) for n in sorted(owner) if owner[n] == m) for m in mods if m in ONCE}
    if gone:
        text += "\n_once = %r\n" % gone
    text = compact(text)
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
    return [tight(p) for p in out]          # (here: what goes into which piece stays as it was measured)


def chop(text):
    # a program as a list of its pieces, last one first; the launcher's import compiles them one after another
    if len(text) < 1500:
        return tight(text)
    return "_T = [globals(),\n" + ",\n".join(repr(p) for p in reversed(pieces(text))) + "]\n"


def hook():
    """the launcher's import on its own, for tests that load the programs without it"""
    src = read_root("ARCH84")
    end = "    builtins.__import__ = _imp\n"
    return "_LEFT = ''\n" + textwrap.dedent(src[src.index("    import builtins\n"):src.index(end) + len(end)])


def slim(name, read, known=()):
    # a module sent on its own: only the comments and docstrings go
    text = compact(private(shorten(ast.unparse(strip(ast.parse(common(read(name), known))))), (name,), known)[0]) + "\n"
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


NATIVE = ("cc", "git", "git-http")       # packages that only the native build has the memory for: not sent along with the older one
SLOTS = "0123456789ABCDEFGHIJKLM"        # A84K0... (A84KN is a module)


def shipped(folder=None, limit=8000):
    """the packages as programs, so that pacman does not have to download them (30 characters a second by key presses):
    [(program, text)] and which file is where, for A84PM. The same few names for every build: a program that is not
    needed any more cannot be deleted, and every program on the calculator makes all imports slower."""
    folder = folder or os.path.join(ROOT, "repo", "pkgs")
    slots = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
        if not name.endswith(".ar84") and name != "index2" or name[:name.rfind("-")] in NATIVE:
            continue
        with open(os.path.join(folder, name), encoding="utf-8", newline="") as f:
            text = f.read()
        for s in slots if name != "index2" else ():     # (the index is read at the first use of pacman: a program of its own)
            if s[0][0] != "index2" and sum(len(t) for n, t in s) + len(text) <= limit:
                s.append((name, text))
                break
        else:
            slots.append([(name, text)])
    progs, where, rows = [], "", {}
    for name, text in (x for s in slots for x in s if x[0] == "index2"):
        for r in text.splitlines()[1:]:
            f = r.split("\t")
            rows[f[2]] = " " + " ".join([f[3]] + f[5].split())
    for ch, s in zip(SLOTS, slots):
        out = "P={}\n"
        for name, text in s:
            where += name + " " + ch + rows.get(name, "") + "\n"
            for a in range(0, len(text), 1000):         # (a statement is compiled at once)
                out += "P[%r]%s=(\n" % (name, "+" if a else "") + "".join(
                    "%r,\n" % text[i:i + 200] for i in range(a, min(a + 1000, len(text)), 200)) + ")\n"
        progs.append(("A84K" + ch, out))
    if len(slots) > len(SLOTS):
        raise ValueError("too many packages for the A84K programs")
    return progs, where


def packs_of(where):
    """the same by program, for the programs that run from the Archive (A84A1.pieces): "SLOT PACKAGE PACKAGE..." lines"""
    got = {}
    for line in where.splitlines():
        name, slot = line.split(" ")[:2]
        got.setdefault(slot, []).append(name[:name.rfind("-")])     # (index2: "index", for the Store)
    return "\n".join(" ".join([k] + got[k]) for k in sorted(got))


def build(read=read_root, stamp=None, packs=True):
    """[(program, source)]: the modules (merged or on their own), the boot bundles, then the launcher."""
    import deploy
    slots, where = shipped() if packs else ([], "")
    plain = read

    def read(name):
        text = plain(name)
        if name == "A84PM":
            if text.count(SHIPPED) != 1:
                raise ValueError("A84PM.py: expected one line " + SHIPPED)
            text = text.replace(SHIPPED, "SHIPPED = %r" % where)
        if name == "A84A1":
            if text.count(PACKS) != 1:
                raise ValueError("A84A1.py: expected one line " + PACKS)
            text = text.replace(PACKS, "PACKS = %r" % packs_of(where))
        return text
    group = {p: mods for mods, progs in GROUPS for p in progs}
    out = [(m, chop(merge(m, group[m], read) if m in group else slim(m, read))) for m in deploy.MODULES]
    out += [(p, chop(merge(p, mods, read))) for mods, progs in GROUPS for p in progs if p not in deploy.MODULES]
    out += [(b, chop(merge(b, mods, read))) for b, label, mods in BUNDLES]
    out += slots
    src = read("ARCH84")
    if src.count(MARK) != 1:
        raise ValueError("ARCH84.py: expected one line " + MARK)
    if src.count(STAMP) != 1:
        raise ValueError("ARCH84.py: expected one line " + STAMP)
    src = src.replace(STAMP, '_BUILD = "%s"' % (build_id() if stamp is None else stamp))
    out.append(("ARCH84", src.replace(MARK, "_BUNDLES = %r" % (tuple((b, l, FIRST if b == BUNDLES[0][0] else len(dict(out)[b]) + 16000) for b, l, m in BUNDLES),))))
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["--names"]:
        print("%d names in tools/names.txt, %d new, %d gone" % add_names())
        sys.exit()
    for prog, text in build():
        print("%s %6d B" % (prog, len(text)))
        if len(sys.argv) > 1:
            os.makedirs(sys.argv[1], exist_ok=True)
            with open(os.path.join(sys.argv[1], prog + ".py"), "w") as f:
                f.write(text)
