# A84SH: shell (Arch84 module 9/10)

from A84FS import ERR, HOME, StorageError, VFSError, dappend, dlen, iter_lines, normalize
from A84LE import LineEditor
from A84UI import PlainTerm
from A84CD import evict, unload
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
        self.status = 0
        self._out = []
        self._outn = 0
        self.stdin = None       # [canonical file data] of the pipe/`<` feeding this command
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
        self._sub = None        # status of the last $(...) of the command being read
        self.args = ["ash"]     # $0 $1 ...
        self.locals = None      # in a function: the old values of its local variables
        self._levels = 0        # how many loops break/continue still has to leave
        self.funcs = {}         # functions: name -> parsed body (A84SL)
        self.hidden = set()     # variables that were not exported
        self.opts = ""          # set -e -u -x

    # -- helpers used by commands
    def typed(self):
        # a command that reads what is typed: lines until CLEAR on an empty one
        out = [""]
        while True:
            line = self.ask("")
            if line is None:
                return out
            out[0] = dappend(out[0], line + "\n")

    def lines(self, arg):
        # lines of FILE, or of standard input for "-"
        if arg == "-":
            if self.stdin is None and hasattr(self.term, "cancelled"):
                self.stdin = self.typed()
            if self.stdin is None:
                self._nothing = True
                return iter_lines("")
            return iter_lines(self.stdin[0])
        return self.vfs.lines(self.resolve(arg))

    def fsize(self, arg):
        if arg == "-":
            if self.stdin is None:
                self._nothing = True
                return 0
            return dlen(self.stdin[0])
        return self.vfs.size(self.resolve(arg))

    def resolve(self, path):
        return normalize(path, self.cwd, self.k.env.get("HOME", HOME))

    def prompt(self):
        home = self.k.env.get("HOME", HOME)
        p = self.cwd
        if p == home:
            p = "~"
        elif p.startswith(home + "/"):
            p = "~" + p[len(home):]
        return "[" + self.k.env.get("USER", "evo") + "@" + self.k.hostname() + " " + p + "]$ "

    def new_editor(self):
        return LineEditor(self.k.history, self.complete)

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

    def startup(self):
        self._starting = True
        try:
            import A84BT
            A84BT.run_startup(self)
        finally:
            self._starting = False

    def shutdown(self, kind):
        # kind: "exit", "poweroff" or "reboot". Shows each real task like
        # the boot does. Returns False if a reboot was aborted, or from a startup
        # file or script: a bad file must not lock the user out of the shell.
        t = self.term
        if self._starting or self._depth:
            self.err("ash: '" + kind + "' not allowed in " + ("startup files" if self._starting else "scripts"))
            return False
        ok = "[  OK  ] "
        errs = 0
        self.k.spin("Saving command history")
        try:
            self.k.save_history()
            t.post(ok + "Saved command history\n")
        except VFSError as e:
            errs += 1
            t.post("[FAILED] History: " + str(e) + "\n")
        if self.vfs.dirty:
            if self.k.sync_ok:
                self.k.spin("Syncing filesystem")
                try:
                    self.k.sync()
                    t.post(ok + "Synced filesystem\n")
                except StorageError as e:
                    t.post("[FAILED] Sync: " + str(e) + "\n")
                    if kind == "reboot":
                        t.post("[ WARN ] Reboot aborted\n")
                        return False
                    errs += 1
            else:
                errs += 1
                t.post("[ WARN ] Unsaved changes NOT synced\n")
        else:
            t.post(ok + "Filesystem already synced\n")
        if errs:
            t.post("[ WARN ] Shutdown finished with errors\n")
        elif kind == "reboot":
            t.post(ok + "Reached target Reboot\n")
        elif kind == "poweroff":
            t.post(ok + "Reached target Power-Off\n")
        else:
            t.post(ok + "Reached target Shutdown\n")
        self.running = False
        if kind == "reboot":
            self.reboot = True
        return True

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
        self._outn = self._loop = self._depth = 0
        self.locals = None
        self.args = ["ash"]
        self.warn("^C\n")
        self.status = 130

    def run(self):
        t = self.term
        import A84BT
        A84BT.login(self)
        A84BT = None
        unload("", "A84BT")         # the boot's code is not needed any more
        memerr = 0
        eofs = 0
        while self.running:
            self.vfs = self.k.vfs
            prompt = ""
            try:
                prompt = self.prompt()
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
                import gc
                gc.collect()
                memerr += 1
                if memerr < 4:
                    continue
                memerr = 0
                self.warn(ERR + "ash: low memory\n")
                continue
            except Exception as e:
                # key/display API mismatch: degrade to input() instead of dying
                print("terminal error:", repr(e))
                if isinstance(t, PlainTerm):
                    self.running = False   # nothing left to fall back to
                    continue
                print("falling back to plain input() shell")
                self.term = t = PlainTerm()
                self.k.log = t.post
                continue
            memerr = 0
            try:
                t.echo(prompt + line)
                t.busy()
                self.k.add_history(line)
            except MemoryError:
                # cosmetic steps only: carry on and run the command
                import gc
                gc.collect()
            try:
                self._jump = ""
                self.execute(line, self.more)
            except KeyboardInterrupt:
                self.stopped()
            except MemoryError:
                import gc
                gc.collect()
                self.warn(ERR + "ash: out of memory\n")
                self.status = 1
            except RuntimeError as e:
                self.trouble(e)
            except Exception as e:
                self.warn("ash: internal error: " + repr(e) + "\n")
        if not self.reboot:
            t.close()


