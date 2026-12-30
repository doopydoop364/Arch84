# A84EX: runs commands (Arch84 module, mixed into Shell; split from A84SH to keep each module's
# compile-time memory peak low): output and redirections, lists, pipelines, scripts, variables.
from A84FS import ERR, HOME, VFSError, dappend
from A84PE import Compound, More, ParseError, split_commands
from A84PW import parse
from A84CD import COMMANDS, JOBS, LAZY, evict, load_command, program, room, unknown


class Runner:
    def out(self, text):
        # output is flushed in ~512 B batches (for the screen: whole lines), so a command
        # that prints a big file never builds one big string
        self._out.append(text)
        self._outn += len(text)
        if self._outn >= 512:
            i = len(text) if self._sink is not None else text.rfind("\n") + 1
            if i:
                self._out[-1] = text[:i]
                self.flush_out()
                if i < len(text):
                    self._out.append(text[i:])
                    self._outn = len(text) - i

    def flush_out(self):
        out = self._out
        self._out = []              # (first: kept after a failed join, it would fail again before each command)
        self._outn = 0
        text = "".join(out)
        out = None
        if text != "":
            self.put(self._sink, text)

    def put(self, sink, text):
        if sink is None:
            self.term.write(text)
        elif not isinstance(sink, str):
            sink[0] = dappend(sink[0], text)       # kept in pieces, never one big string
        elif sink != "":
            try:
                self.vfs.append(sink, text)
            except VFSError as e:
                if self._sink == sink:
                    self._sink = ""
                if self._esink == sink:
                    self._esink = None
                self._wfail = True
                self.err("ash: " + sink + ": " + str(e))

    def err(self, text):
        if text.startswith("usage") or text.endswith("missing operand"):
            self._nothing = True
        if self._out:
            self.flush_out()                       # what was printed before the error comes first
        if self._esink is None:
            self.term.write(ERR + text + "\n")
        else:
            self.put(self._esink, text + "\n")

    def expand_alias(self, line):
        seen = []
        while True:
            s = line.lstrip()
            i = 0
            while i < len(s) and s[i] != " " and s[i] != "\t":
                i += 1
            first = s[:i]
            if first in self.k.aliases and first not in seen:
                seen.append(first)
                line = self.k.aliases[first] + s[i:]
            else:
                return line

    def helper(self, name):
        # a part of the shell that is loaded the first time it is needed
        import sys
        if name == "A84RE":
            from A84KN import together
            together("A84B9", 22000, "A84RM", "A84RE")
        try:
            return __import__(name)
        except MemoryError:
            sys.modules.pop(name, None)             # a failed import leaves a broken module behind
            evict()
            try:
                return __import__(name)
            except MemoryError:
                sys.modules.pop(name, None)
                raise

    def execute(self, line, more=None, alias=True):
        # commands joined by ; && || or new lines. more() gives the next line of an unfinished
        # command (None: there is none)
        while True:
            try:
                segs = split_commands(line)
                break
            except Compound:
                try:
                    from A84KN import together          # (here: the boot loads this module before the kernel)
                    together("A84B8", 31000, "A84SL", "A84SR")
                    return self.helper("A84SR").run(self, line, more)
                except ImportError:
                    msg = "module A84SL or A84SR is not installed"
            except More as e:
                nxt = more() if more is not None else None
                if nxt is not None:
                    line += "\n" + nxt
                    continue
                msg = str(e)
            except ParseError as e:
                msg = str(e)
            self.err("ash: " + msg)
            self.status = 2
            return
        k = 0
        for text, conn in segs:
            k += 1
            if self._jump:
                return
            if (conn == "&&" and self.status) or (conn == "||" and not self.status):
                continue
            calm = self._calm
            last = k == len(segs) or segs[k][1] == ";"
            if not last:
                self._calm = True       # && or || looks at it
            try:
                if alias:
                    self.simple(text)
                else:
                    self.execute_one(text)
            finally:
                self._calm = calm
            if last and self.status and not self._jump:
                self.failed()

    def failed(self):
        # a command failed: the ERR trap (only where it was set: ( ), $( ) and pipes don't get it), then set -e
        if self._calm:
            return                      # something looks at the status, here or further out
        if "ERR" in self.traps and self.traps["@"] == self._apart:
            self.helper("A84SE").fire(self, "ERR")
        if "e" in self.opts:
            self._jump = self._jump or "exit"

    def simple(self, text):
        # one pipeline as typed: an alias in front may turn it into more than one command
        if text[:1] == "\x06":           # ... &
            text = text[1:].strip()
            self.helper("A84PJ").start(self, lambda c: c.execute(text), text)
            return
        t = self.expand_alias(text) if self.k.aliases else text
        if t is not text and (";" in t or "&" in t or "||" in t):
            self.execute(t, None, False)
        else:
            self.execute_one(t)

    def feed(self, lines):
        # run a script's lines; a command may go over several. Returns how many failed.
        # (not while the system starts: what is loaded then is used next, and came with the others. Its second copy cost 3.8 KB)
        if not self._starting:
            room(16000 if self._depth > 1 else 26000)
        it = iter(lines)

        def more():
            for x in it:
                self.lineno += 1
                return x
            return None

        bad = 0
        for line in it:
            self.lineno += 1
            s = line.strip()
            if s == "" or s[0] == "#":
                continue
            self.k.tick()
            try:
                self.execute(line, more)
            except KeyboardInterrupt:
                if not self._depth or "INT" not in self.traps:
                    raise
                self.helper("A84SE").fire(self, "INT")      # (then the script goes on)
            except (RuntimeError, MemoryError) as e:
                self.trouble(e)
                self._jump = "exit"     # going on could run the rest of an `if` without its condition
            if self.status:
                bad += 1
            if self._jump:
                break
        return bad

    def trouble(self, e):
        # out of memory, or of stack
        self._out = []
        self._outn = 0
        self.err("ash: " + ("out of memory" if isinstance(e, MemoryError) else
                            "nested too deeply" if "recursion" in str(e) else repr(e)))
        self.status = 1
        if isinstance(e, MemoryError):
            self.tight = 1

    def vars(self):
        # everything a $NAME can mean for the command being read
        env = dict(self.k.env)
        env["PWD"] = self.cwd
        env["?"] = str(self.status)
        a = self.args
        env["@"] = a[1:]
        env["#"] = str(len(a) - 1)
        for i in range(len(a)):
            env[str(i)] = a[i]
        env["$()"] = self.subst
        env["[]"] = self.items
        env["_"] = self.last
        env["-"] = self.opts.replace("p", "")
        env["PPID"] = "1"
        env["!"] = self.bg
        env["LINENO"] = str(self.lineno or 1)
        env["*"] = self.globs
        if self.k.aliases:
            env["|"] = self.expand_alias
        if "u" in self.opts:
            env["-u"] = ""
        return env

    def subst(self, text, env=None):
        if text[1:3] == "((" and text[-2:] == "))":
            t = str(self.helper("A84SM").arith(self, text[3:-2]))
        else:
            t = self.helper("A84SX").subst(self, text, env.get('"', 0) if env else 0)
        if env:
            env["?"] = str(self.status)     # the command in $(...) sets it at once, for the rest of the line
        return t

    def items(self, text):
        return self.helper("A84SD").values(self, text, 4)

    def globs(self, word):
        return self.helper("A84SG").globs(self, word)

    def poll(self, now=False):
        # inside loops and scripts: holding CLEAR stops everything, like Ctrl-C. And the others' turn, if there are any
        if JOBS:
            JOBS[0].rest()
        if now or self._loop or self._depth or self._starting:
            f = getattr(self.term, "cancelled", None)
            if f is not None and f():
                raise KeyboardInterrupt()

    def execute_one(self, line):
        # one pipeline of plain commands
        self.poll()
        self.flush_out()
        self._sub = None
        env = self._env
        self._env = self.vars()
        try:
            stages = parse(line, self._env, self.k.env.get("HOME", HOME))
        except (ParseError, ImportError, MemoryError) as e:
            self.err("ash: " + (str(e) if not isinstance(e, MemoryError) else "out of memory"))
            self.status = 2 if isinstance(e, ParseError) else 127
            if self._depth and "u" in self.opts:
                self._jump = "exit"
            return
        finally:
            self._env = env
        s = stages[0]
        if len(stages) == 1 and s[1] is None and s[2] is None and s[3] is None:
            # nothing to redirect: fewer calls inside each other (a small stack), and faster
            stages = None
            self.run_words((s[0], s[4]))
            self.flush_out()
            return
        if len(stages) == 1:
            self.run_stage(s)
        else:
            self.pipeline([(self.run_stage, s) for s in stages])

    def pipeline(self, stages):
        # [(function, argument), ...]: each one's output is the next one's input
        stdin = first = self.stdin
        sink = self._sink
        n = len(stages) - 1
        st = []
        before = self.status
        traps = self.traps
        opts = self.opts
        self.traps = dict(traps)
        self._apart += 1
        try:
            for i in range(n + 1):
                self.status = before        # ($? in a part is the one from before the pipe)
                self.stdin = stdin
                self._sink = box = sink if i == n else [""]
                if i < n:                   # only the last one can change this shell's variables
                    old = dict(self.k.env)
                    cwd = self.cwd
                stages[i][0](stages[i][1])
                st.append(self.status)
                self._jump = ""             # exit, return and break end only their part of the pipe
                if i < n:
                    self.flush_out()
                    if JOBS:
                        self.helper("A84PJ").drain(self, box)
                    self.cwd = cwd
                    if self.k.env != old:
                        self.k.env.clear()
                        self.k.env.update(old)
                    stdin = box             # [data]: `read` takes lines off it
        finally:
            self._apart -= 1
            if "EXIT" in self.traps:
                traps["EXIT"] = self.traps["EXIT"]
            self.traps = traps
            self.opts = opts
            self.stdin = first
            self._sink = sink
        self.pipes = st
        if "p" in self.opts:                # pipefail: the last one that failed counts
            self.status = ([x for x in st if x] or [0])[-1]

    def opened(self, redir):
        # like a real shell: the target is opened (and a ">" target emptied) before the command runs
        path = self.resolve(redir[1])
        old = None
        if redir[0] == ">>":
            self.vfs.append(path, "")
        else:
            node = self.vfs.get(path)
            if node is not None and not node.is_dir:
                old = node.data
            self.vfs.write(path, "")
        return path, old

    def setvar(self, name, value):
        if "[" in name or value[:1] == "\x1c" or "\x01" in self.k.env or self.k.env.get(name, "")[:1] == "\x1c":
            name, value = self.helper("A84SD").setting(self, name, value)       # arrays, readonly, declare -i
        if name not in self.k.env:
            self.hidden.add(name)
        self.k.env[name] = value
        if self._env is not None:
            self._env[name] = value         # the rest of the line being read sees it

    def assign(self, a, put):
        # NAME=value or NAME+=value
        i = a.find("=")
        if "[" in a[:i]:
            i = a.find("=", a.find("]"))
        n = a[:i]
        v = a[i + 1:]
        if n[-1] == "+":
            n = n[:-1]
            env = self.k.env
            if "[" in n or v[:1] == "\x1c" or "\x01" in env or env.get(n, "")[:1] == "\x1c":
                n, v = self.helper("A84SD").setting(self, n, v, True)
                if n not in env:
                    self.hidden.add(n)
                env[n] = v
                if self._env is not None:
                    self._env[n] = v
                return n
            v = env.get(n, "") + v
        put(n, v)
        return n

    def call(self, words):
        # run a command from inside another one (time, xargs, ...)
        self.flush_out()
        self.run_words((words, ()))
        return self.status

    def script_path(self, name):
        # the file a command name means: on PATH, or named with a "/"
        sp = None
        if "/" in name:
            sp = self.resolve(name)
        else:
            for d in self.k.env.get("PATH", "").split(":"):
                if d != "" and self.vfs.isfile(d.rstrip("/") + "/" + name):
                    sp = d.rstrip("/") + "/" + name
                    break
        return sp if sp is not None and self.vfs.isfile(sp) else None

    def script(self, name):
        sp = self.script_path(name)
        if sp is None:
            return None
        for line in self.vfs.lines(sp):
            if line[:2] == "#!" and ("python" in line or "crun" in line):
                def program(sh, args):
                    args = [sp] + args
                    if "python" not in line:            # what cc made: crun runs it
                        args.insert(0, sh.script_path("crun"))
                        if not args[0]:
                            sh.err("ash: " + name + ": needs the package crun (pacman -S crun)")
                            return 126
                    fn = sh.find_command("python")
                    return sh.status if fn is None else fn(sh, args)        # (None: too little memory, it said so)
                return program
            break
        return lambda sh, a: sh.run_script(sh.vfs.lines(sp), [name] + a)

    def run_script(self, lines, argv, opts=""):
        # its variables, folder and options are its own; `exit` ends only the script
        if self._depth >= 4:
            self.err("ash: " + argv[0] + ": scripts nested too deeply")
            return 126
        env = self.k.env
        keep = (self.args, self.cwd, self.opts, self._loop, self.hidden, self.funcs, self.locals, self.traps, self.lineno,
                self.stdin, self._sink, self._esink, self._calm)
        old = dict(env)
        for n in self.hidden:
            env.pop(n, None)
        self.args = argv
        self.opts = opts
        self.traps = {}
        self._calm = False
        self.lineno = 0
        self.locals = None
        self.hidden = set()
        self.funcs = dict(self.funcs)
        self._loop = 0
        self._depth += 1
        self.status = 0
        try:
            self.feed(lines)
            if "EXIT" in self.traps:
                self.helper("A84SE").fire(self, "EXIT")
            self.flush_out()
            return self.status
        finally:
            self._depth -= 1
            self._jump = ""
            (self.args, self.cwd, self.opts, self._loop, self.hidden, self.funcs, self.locals, self.traps, self.lineno,
             self.stdin, self._sink, self._esink, self._calm) = keep
            env.clear()
            env.update(old)

    def find_command(self, name):
        # the function that runs NAME; None (and the status) when there is none
        if name in self.funcs:
            return self.helper("A84SR").caller(self, name)
        fn = COMMANDS.get(name)
        if fn is None and name in LAZY:
            try:
                try:
                    fn = load_command(name)
                except MemoryError:
                    fn = None
                if fn is None:              # once more from here: what the failed try held is off the stack now
                    evict()
                    self.k.release_spare()
                    try:
                        fn = load_command(name)
                    finally:
                        self.k.hold_spare()
            except MemoryError:
                self.err("ash: " + name + ": out of memory loading " + LAZY[name])
                self.status = 1
                self.tight = 2
                return None
            except ImportError:
                self.err("ash: " + name + ": module " + LAZY[name] + " is not installed")
                self.status = 127
                return None
        if fn is None:
            fn = self.script(name) or program(name)
        if fn is None:
            self.err(unknown(name))
            self.status = 127
        return fn

    def run_stage(self, stage):
        words, redir, infile, err, asg = stage
        self.redirected(redir, infile, err, self.run_words, (words, asg))

    def redirected(self, redir, infile, err, fn, arg):
        # call fn(arg) with its input, output and errors sent where they should go
        keep = (self.stdin, self._sink, self._esink)
        old = None
        name = infile
        try:
            try:
                if infile is not None:
                    if infile[0:1] == "\x1e":       # <<< TEXT, or a here-document (marked \x1f)
                        self.stdin = [infile[2:] if infile[1:2] == "\x1f" else infile[1:] + "\n"]
                    else:
                        node = self.vfs._file(self.resolve(infile))
                        self.stdin = [node.data, node]      # shared, not copied; the file itself: for cat
                if err is not None and err is not redir:
                    name = err[1]
                    self._esink = keep[1] if err[0] == ">&" else self.opened(err)[0]
                if redir is not None:
                    name = redir[1]
                    if redir[0] == ">&":
                        self._sink = keep[int(name)]
                    else:
                        self._sink, old = self.opened(redir)
                    if err is redir:
                        self._esink = self._sink
            except VFSError as e:
                self._esink = keep[2]
                self.err("ash: " + name + ": " + str(e))
                self.status = 1
                return
            self._nothing = self._wfail = False
            fn(arg)
            self.flush_out()
            if self._nothing and old and self._sink and self.vfs.size(self._sink) == 0:
                self.vfs.put(self._sink, old)       # a mistyped command must not empty the file
                self.err("ash: nothing to read: " + name + " kept")
                self.status = 1
            if self._wfail:
                self.status = 1
        finally:
            if self._keep:
                self._keep = False          # exec > FILE
                if redir is not None and name in ("/dev/tty", "/dev/stdout"):
                    self._sink = None
            else:
                self.stdin, self._sink, self._esink = keep

    def run_words(self, arg):
        words, asg = arg
        if not words:
            try:
                for a in asg:
                    self.assign(a, self.setvar)
                self.status = self._sub or 0
            except ParseError as e:
                self.err("ash: " + str(e))
                self.status = 1
            return
        self.last = words[-1]
        if "x" in self.opts:
            self.err("+ " + " ".join(asg + words))
        if words[1:] == ["--help"]:
            words = self.helper("A84C2").asked(self, words)
        elif words[0] == "help" and words[1:] and "help" not in self.funcs:
            words = ["man"] + words[1:]     # not by way of its own part: that is one more program to load
        fn = self.find_command(words[0])
        if fn is None:
            return
        env = self.k.env
        old = None
        if asg:                         # NAME=value command: only for this command
            old = dict(env)
            asg = [self.assign(a, env.__setitem__) for a in asg]
        self._out = []
        self._outn = 0
        try:
            try:
                self.status = fn(self, words[1:]) or 0
            except (VFSError, ParseError) as e:     # (no permission, for example, or readonly)
                self.err(words[0] + ": " + str(e))
                self.status = 1
        finally:
            self._was = None
            if old is not None:
                for n in asg:
                    if n in old:
                        env[n] = old[n]
                    else:
                        env.pop(n, None)
