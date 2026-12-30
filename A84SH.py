# A84SH: shell (Arch84 module 9/10)

from A84FS import ERR, HOME, TI, VFSError, dappend, dlen, iter_lines, normalize
from A84LE import LineEditor
from A84CD import JOBS, NOTES, Rest, evict, unload
from A84EN import shutdown
from A84EX import Runner
import A84CE    # registers its commands into COMMANDS


# ----------------------------------------------------- shell + commands

class Shell(Runner):
    def complete(self, text):
        from A84CP import Completer         # loaded at the first Tab (LineEditor.do_tab)
        return Completer.complete(self, text)

    def __init__(self, kernel, term):
        self.k = kernel
        if kernel.log is None:
            kernel.log = term.post       # progress/pending lines go to this terminal
        self.vfs = kernel.vfs
        kernel.reclaim = evict
        self.term = term
        self.cwd = HOME
        self.running = True
        self.reboot = False
        self.first = True       # not one of several prompts (A84E2)
        self.then = ""          # a program: run this line next, when the program and the desktop have left the memory
        self.tight = 0          # 1: something ran out of memory, 2: a command could not be loaded (make_room)
        self.status = 0
        self._out = []
        self._outn = 0
        self.stdin = None       # [canonical file data] of the pipe/`<` feeding this command (`<`: then the file's node)
        self._was = None        # what lines("-") took last, for unread()
        # where output (and errors) go: None = the terminal, a list = kept in memory as
        # [canonical data] (a pipe, $(...)), a str = that file ("" = nowhere)
        self._sink = None
        self._esink = None
        self._wfail = False     # writing to a file failed
        self._depth = 0         # nesting of scripts
        self._loop = 0          # nesting of loops and functions (CLEAR is looked at while > 0)
        self._starting = False  # running the startup files: nothing there may shut down
        self._jump = ""         # "exit", "return", "break", "continue": skip commands until it is dealt with
        self._nothing = False   # a usage error, or nothing to read: see run_stage
        self._env = None        # the variables of the line being read (self.vars())
        self._apart = 0         # inside ( ), $( ) or a pipe: `exit` ends only that
        self._calm = False      # an if, a while, && or || looks at the status: no set -e, no ERR trap
        self._sub = None        # status of the last $(...) of the command being read
        self.args = ["ash"]     # $0 $1 ...
        self.locals = None      # in a function: the old values of its local variables
        self._levels = 0        # how many loops break/continue still has to leave
        self.funcs = {}         # functions: name -> parsed body (A84SL)
        self.hidden = set()     # variables that were not exported
        self.opts = ""          # set -e -u -x, p: -o pipefail
        self.traps = {}         # trap: EXIT, INT, ERR -> what to run (A84SE)
        self._trap = False      # one of them is running
        self._keep = False      # `exec > FILE`: the redirection stays
        self.pipes = None       # PIPESTATUS of the last pipeline
        self.last = ""          # $_
        self.lineno = 0
        self.bg = ""            # $!
        self.seen = None        # the jobs that `exit` has told about

    # -- helpers used by commands
    def typed(self):
        # a command that reads what is typed: lines until CLEAR on an empty one
        out = ["", None]
        while True:
            line = self.ask("")
            if line is None:
                return out
            out[0] = dappend(out[0], line + "\n")

    def given(self):
        # standard input, or None; at the prompt that is what is typed now
        if self.stdin is None:
            if hasattr(self.term, "cancelled"):
                self.stdin = self.typed()
            else:
                self._nothing = True
        return self.stdin

    def lines(self, arg):
        # lines of FILE, or of standard input for "-": those are gone then, for the next command too (unread: not all)
        if arg == "-":
            box = self.given()
            if box is None:
                return iter_lines("")
            d = box[0]
            box[0] = ""
            self._was = box, d
            if box[1:] == [None]:
                self.stdin = None       # typed: the next one asks again
            return iter_lines(d)
        if arg[-1:] == "/" and self.vfs.isfile(self.resolve(arg)):
            raise VFSError("Not a directory")
        return self.vfs.lines(self.resolve(arg))

    def fsize(self, arg):
        if arg == "-":
            box = self.given()          # (ask before lines() takes it)
            return 0 if box is None else dlen(box[0])
        return self.vfs.size(self.resolve(arg))

    def unread(self, n, exact=False):
        # a command that needed only N characters of its input leaves the rest to the next one (head, sed q, grep -m),
        # as the real ones do for a file. From a pipe they have read more, and that is gone (exact: they have not)
        box, d = self._was or ((), "")
        if n < dlen(d) and (len(box) > 1 or exact or n == 0):
            box[0] = d if n == 0 else Rest(d, n)
            self.stdin = box

    def resolve(self, path):
        return normalize(path, self.cwd, self.k.env.get("HOME", HOME))

    def prompt(self):
        if "PS1" in self.k.env:
            return __import__("A84P1").ps1(self)
        home = self.k.env.get("HOME", HOME)
        p = self.cwd
        if p == home:
            p = "~"
        elif p.startswith(home + "/"):
            p = "~" + p[len(home):]
        return "[" + (self.k.who or self.k.env.get("USER", "evo")) + "@" + self.k.hostname() + " " + p + ("]# " if (self.k.who or self.k.env.get("USER")) == "root" else "]$ ")

    def new_editor(self):
        ed = LineEditor(self.k.history, self.complete)
        if hasattr(TI, "part") and hasattr(self.term, "td") and self.k.env.get("SUGGEST") != "0":
            ed.finder = self.meant
        return ed

    def meant(self, ed):
        # old commands and files that fit what is typed so far (the native build, in colour)
        import gc
        if hasattr(gc, "mem_free") and gc.mem_free() < 24000:
            return []
        from A84FZ import look
        return look(self, ed)

    def warn(self, text):
        # a message while memory is short: free the scrollback first and never raise,
        # or the shell (and any unsaved work) would die inside its own error handler
        import gc
        gc.collect()
        try:
            self.term.write(text)
        except MemoryError:
            lines = getattr(self.term, "lines", None)
            if lines:
                self.term.lines = lines[-3:]
            gc.collect()
            try:
                self.term.write(text)
            except MemoryError:
                pass

    def startup(self, hello=None):
        self._starting = True
        try:
            import A84BT
            A84BT.run_startup(self, hello)
        finally:
            self._starting = False

    def shutdown(self, kind):
        return shutdown(self, kind)

    def more(self):
        # the prompt's next line of an unfinished command; CLEAR on an empty one gives up
        ed = self.new_editor()
        ed.more = True
        try:
            line = self.term.readline("> ", ed)
        except EOFError:
            return None
        if ed.cancel:
            raise KeyboardInterrupt()
        self.term.echo("> " + line)
        self.term.busy()
        self.k.add_history(line)
        return line

    def ask(self, prompt):
        # one line typed by the user (`read`); None: the input ended (CLEAR on an empty line)
        self.flush_out()
        ed = LineEditor([], None)
        ed.more = True
        try:
            line = self.term.readline(prompt, ed)
        except EOFError:
            return None
        if ed.cancel:
            return None
        self.term.echo(prompt + line)
        self.term.busy()
        return line

    def stopped(self):
        # CLEAR was held: back to the prompt
        self._out = []
        self._outn = self._loop = self._depth = self._apart = 0
        self.locals = None
        self.args = ["ash"]
        self.warn("^C\n")
        self.status = 130

    def cards(self):
        # 2nd + mode, wherever a key is waited for: what goes wrong here must not end the program that waits
        # (KeyboardInterrupt goes through: that is how another prompt is ended)
        try:
            self.helper("A84E2").cards(self)
        except Exception:               # (no memory; or a system without that part, as the one that installs)
            pass

    def run(self, login=True):
        t = self.term
        redo = ""
        if login:
            import A84BT
            redo = A84BT.login(self)
            A84BT = None
            import time
            if hasattr(time, "cards"):          # (2nd + mode)
                self.login = self.k.who, self.vfs.uid, dict(self.k.env)
                time.cards(self.cards)
        else:
            self.first = False
        unload("", "A84BT", "A84CE")        # not needed any more; A84CE loads again for `alias`, `export` ...
        self.k.release_spare()              # allocated while they were there: move it down into their place
        self.k.hold_spare()
        memerr = 0
        eofs = 0
        # (what archinstall left to do installs packages: the table of names grows first, or it may find no room after that)
        names = 0 if redo else 42       # length of the list of loaded programs (ARCH84), 3 for each: those of the boot and 8 (pacman adds more)
        try:
            seen = _seen
        except NameError:
            seen = [""]         # (not started by ARCH84, or not as bundles)
        while self.running:
            self.vfs = self.k.vfs
            prompt = ""
            try:
                if len(seen[0]) >= names:
                    names = len(seen[0]) + 6        # (does not even that program fit: later again)
                    evict()
                    from A84NM import grow
                    names = grow(self.k, redo)
                    grow = None
                    unload("", "A84NM")
                if JOBS:
                    self.helper("A84PJ").report(self)
                if NOTES:
                    self.helper("A84D1").show_notes(self)
                prompt = self.prompt() if memerr < 3 else "$ "
                line = redo or self.then
                quiet = line and not redo
                if redo:
                    redo = ""
                elif line:
                    self.then = ""
                else:
                    self.line = ""      # (what the cards of A84E2 show)
                    line = t.readline(prompt, self.new_editor())
            except EOFError:
                # input ended; `exit` can fail (memory), so do not insist forever
                eofs += 1
                if eofs > 5:
                    break
                line = "exit"
            except MemoryError:
                # a transient shortage while typing/drawing is not an API
                # mismatch: free garbage and retry before giving up the terminal
                evict()         # (without it this went on forever: reading the host name for the prompt can need A84UA)
                memerr += 1
                if memerr == 4:
                    self.warn(ERR + "ash: low memory\n")
                if memerr < 8:
                    continue
                eofs += 1               # not even a line can be read: save and leave, not for ever
                if eofs > 5:
                    break
                line = "exit"
            except Exception as e:
                # key/display API mismatch: degrade to input() instead of dying
                print("terminal error:", repr(e))
                if hasattr(t, "plain"):
                    self.running = False   # nothing left to fall back to
                    continue
                print("falling back to plain input() shell")
                try:
                    from A84PT import PlainTerm
                except (ImportError, MemoryError):
                    evict()
                    eofs += 1
                    if eofs > 5:
                        break
                    continue
                self.term = t = PlainTerm()
                self.k.log = t.post
                continue
            memerr = 0
            try:
                if line[:1] != " " or not quiet:     # (what a program wants to go on with is not shown)
                    t.echo(prompt + line)
                    self.k.add_history(line)
                t.busy()
            except MemoryError:
                # cosmetic steps only: carry on and run the command
                import gc
                gc.collect()
            try:
                self._jump = ""
                self.line = line
                self.execute(line, self.more)
            except KeyboardInterrupt:
                self.stopped()
                if "INT" in self.traps:
                    self.helper("A84SE").fire(self, "INT")
            except MemoryError:
                evict()                 # the next try gets the room of all loaded commands
                self.warn(ERR + "ash: out of memory\n")
                self.status = self.tight = 1
            except RuntimeError as e:
                self.trouble(e)
            except Exception as e:
                self.warn("ash: internal error: " + repr(e) + "\n")
            if self.tight:              # (something did not fit)
                try:
                    evict()
                    from A84NM import make_room
                    redo = make_room(self, line)
                except MemoryError:
                    pass
                make_room = None
                self.tight = 0
                unload("", "A84NM")
        if not self.reboot and self.first:
            t.close()
