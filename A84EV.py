# A84EV: `edit FILE` - drives the A84ED editor on the calculator terminal.
# Registers itself into COMMANDS (loaded on first use of `edit`).

from A84FS import VFSError, dchunks, dlen
from A84CD import COMMANDS
from A84ED import Editor

MAXCHARS = 20000        # larger files do not fit the heap as a list of lines


def beside(rows, i, cols, a):
    # the answer for row i of the screen, at its right end; "" when there is no room
    return "" if not a or len(rows[i]) + len(a) + 2 > cols else " " * (cols - len(rows[i]) - len(a)) + a


def paint(ed, term, note=None):
    tag = ""
    if term.mod == "2nd":
        tag = "2ND"
    elif term.mod == "alpha":
        tag = "ALPHA"
    elif term.mod == "lock":
        tag = "A-LOCK"
    if term.up:
        tag = (tag + " UP").strip()
    rows = ed.window()
    cr, cc = ed.cursor()
    gfx = hasattr(term, "td")
    out = []
    ans = note.answers(ed.lines)[ed.top:ed.top + len(rows)] if note else []
    ans += [""] * (len(rows) - len(ans))
    for i in range(len(rows)):
        t = rows[i]
        a = beside(rows, i, term.cols - 1, ans[i])
        c = "r" if ans[i][:1] == "?" else "g"
        if gfx:
            if i == cr and ed.cmd is None:
                cur = t[cc:cc + 1] or " "
                out.append([(t[:cc], "w"), (cur, "c"), (t[cc + 1:], "w"), (a[1:] if cc >= len(t) else a, c)])
            else:
                out.append([(t, "d" if t == "~" else "w"), (a, c)])
        elif i == cr and ed.cmd is None:
            out.append((t[:cc] + "|" + t[cc:] + a)[:term.cols])
        else:
            out.append(t + a)
    st = ed.status(tag)
    bot = ed.bottom()
    if not bot and not beside(rows, cr, term.cols - 1, ans[cr]):
        bot = ans[cr]                   # no room beside the line: below; ".." where it is cut
        if len(bot) > term.cols:
            bot = bot[:term.cols - 2] + ".."
    if gfx:
        out.append([(st, "b")])
        if ed.cmd is not None:
            out.append([(bot, "y"), (" ", "c")])
        else:
            out.append([(bot, "y")])
    else:
        out.append(st)
        out.append(bot[:term.cols])
    while len(out) < term.rows:
        out.append([] if gfx else "")
    term.paint(out[:term.rows])


def load(sh, path):
    node = sh.vfs.get(path)
    if node is None:
        return [], False
    if node.is_dir:
        raise VFSError("Is a directory")
    if dlen(node.data) > MAXCHARS:
        raise VFSError("file too large to edit (limit " + str(MAXCHARS) + " chars)")
    lines = []
    for ln in sh.vfs.lines(path):
        lines.append(ln)
    return lines, True


def save(sh, ed, path):
    # the new data is built completely first and swapped in at the end, so a
    # failure (out of memory) leaves the old file untouched
    data = dchunks(ed.chunks())
    sh.vfs.put(path, data)


def cmd_edit(sh, args):
    calc = args[:1] == ["-c"]
    if calc:
        args = args[1:]
    if len(args) != 1:
        sh.err("usage: edit [-c] FILE")
        return 1
    term = sh.term
    if not (hasattr(term, "read_key") and hasattr(term, "translate")):
        sh.err("edit: needs the calculator terminal")
        return 1
    name = args[0]
    path = sh.resolve(name)
    try:
        lines, existed = load(sh, path)
    except VFSError as e:
        sh.err("edit: " + name + ": " + str(e))
        return 1
    except MemoryError:
        sh.err("edit: out of memory")
        return 1
    note = None
    if calc or name[-5:] == ".calc":
        try:
            note = sh.helper("A84QA").Note(sh.helper("CAS84C"))
        except ImportError:
            if calc:
                sh.err("edit: -c works only in the native build")
                return 1
    ed = Editor(name, lines, term.cols, term.rows - 2)
    ed.msg = ("" if existed else "new file. ") + "CLEAR, wq: save+quit"
    term.reset()
    status = 0
    while True:
        try:
            paint(ed, term, note)
            k = term.read_key()
            if k == 45 and term.power():        # 2nd + ON: only CLEARs from now on. The text stays, as with nano
                if ed.dirty:
                    try:
                        save(sh, ed, path + ".save" if existed else path)
                    except (VFSError, MemoryError):
                        pass
                break
            a = term.translate(k)
            if a is None:
                continue
            ed.key(a)
            act = ed.act
            if act is None:
                continue
            if act == "w" or act == "wq":
                target = path
                if ed.saveas:
                    target = sh.resolve(ed.saveas)
                save(sh, ed, target)
                if target == path:
                    ed.dirty = False
                ed.msg = "written " + str(len(ed.lines)) + " lines"
                if act == "wq":
                    break
            elif act == "q" or act == "q!":
                break
        except VFSError as e:
            ed.msg = str(e)[:30]
        except MemoryError:
            import gc
            gc.collect()
            ed.msg = "out of memory"
        except EOFError:
            status = 1
            break
    if note:
        import sys
        note = None
        sys.modules.pop("CAS84C", None)
    term.mod = ""
    term.up = False
    return status


COMMANDS["edit"] = cmd_edit
