# A84PJ: jobs in the background (Arch84 module, lazily loaded): COMMAND &, jobs, fg, bg, wait, kill. Only with the flash
# build: its time.job runs a function beside the prompt (native/mpflash/port/arch84_job.c). Arch84's own modules lose their
# turn only where they wait, so nothing here or in the file system needs a lock. Each job has a shell of its own.
from A84FS import ERR, VFSError
from A84CD import COMMANDS, DAEMONS, JOBS, NOTES

try:
    import time
except ImportError:
    time = None

KEPT = 3000             # characters of a job's output that are kept, the last ones
PID = 100               # job 1 is process 101 ($!); the shell is 84 ($$)
REGS = [[None, None, 0, None, None] for i in range(5)]        # what the kernel object holds for each (see switch)
ON = [0, None, None]    # whose values it has now; the kernel object; the terminal of the prompt
NEW = []                # the variables of a job that starts
_on = 0                 # 1: jobs run, A84CD.evict must leave this module alone


class NoKeys:
    def get_key(self, wait=1):
        raise VFSError("no keys in the background")


class Quiet:
    # the terminal of a job: keeps what it writes until `fg`
    job = True
    ti = NoKeys()

    def __init__(self):
        self.text = []
        self.n = 0
        self.lines = []

    def write(self, t):
        self.text.append(t)
        self.n += len(t)
        while self.n > KEPT and len(self.text) > 1:
            self.n -= len(self.text.pop(0))

    def post(self, t, pending=False):
        if not pending:
            self.write(t)

    def echo(self, t):
        pass

    def busy(self):
        pass

    def clear(self):
        pass

    def close(self):
        pass

    def readline(self, prompt, ed):
        raise EOFError()        # (nobody types for it)


class Job:
    status = None               # until it has ended
    told = False
    slot = 0
    unit = None                 # the service that it is (A84SY): not for jobs, fg, wait and kill
    out = (None, None)          # where its output and errors go, if not to its own terminal

    def __init__(self, n, text, term):
        self.n = n
        self.text = text
        self.term = term

    def rest(self):
        time.sleep(0)           # (a method: A84EX.poll needs no import)

    def show(self):
        s = self.status
        return "[" + str(self.n) + "] " + ("Running" if s is None else "Done" if s == 0 else "Terminated" if s == 143
                                           else "Exit " + str(s)) + "  " + self.text

    def output(self, sh):
        t = "".join(self.term.text)
        self.term.text = []
        self.term.n = 0
        if t:
            sh.term.write(t)


def switch(i):
    # C calls this after each switch. Variables, user and log are one for all in the kernel object: change them too
    k = ON[1]
    r = REGS[ON[0]]
    r[0] = k.env
    r[1] = k.who
    r[2] = k.vfs.uid
    r[3] = k.log
    r[4] = k.spin_msg
    r = REGS[i]
    ON[0] = i
    if NEW:
        r[0] = NEW.pop()        # its first turn: user as whoever started it, no progress on the screen
        r[1] = k.who
        r[2] = k.vfs.uid
        r[3] = r[4] = None
    k.env = r[0]
    k.who = r[1]
    k.vfs.uid = r[2]
    k.log = r[3]
    k.spin_msg = r[4]


def mark():
    # how many run, in the bar at the top. A message there stays until the next prompt (A84D1.show_notes)
    # (and while there are any, it does not switch off by itself)
    n = len([j for j in own() if j.status is None])
    try:
        import ti_system
        ti_system.power(-1 if n else -2)
        if not NOTES:
            ti_system.bar("ARCH84" + ("  " + str(n) + (" job" if n == 1 else " jobs") if n else ""))
    except (ImportError, AttributeError):
        pass


def live(own=False):
    # how many run (own: without the services)
    global _on
    n = m = 0
    for j in JOBS:
        if j.status is None:
            n += 1
            m += j.unit is None
    _on = 1 if n else 0
    mark()
    return m if own else n


def own():
    return [j for j in JOBS if j.unit is None]


def start(sh, fn, text, unit=None, term=None, size=20):
    # fn(shell) in the background -> its Job, or None. term, size: a prompt of its own (A84E2), KB for its stack
    global _on
    sh.status = 1
    if not hasattr(time, "job"):
        sh.err("ash: & needs the flash build of Arch84")
        return
    n = 1
    for j in own():
        n = max(n, j.n + 1)
    c = type(sh)(sh.k, term or Quiet())
    term = c.term
    c.cwd = sh.cwd
    c.args = sh.args
    c.funcs = dict(sh.funcs)
    c.hidden = set(sh.hidden)
    c.opts = sh.opts
    c._depth = int(unit != "session")       # (`exit` ends the job, not Arch84)
    j = Job(n, text, term)
    j.unit = unit
    if unit is None:            # into a file, or into a pipe or $( ), which then waits for it (drain), as in bash
        c._sink, c._esink = j.out = sh._sink, sh._esink

    def run():
        try:
            fn(c)
            if "EXIT" in c.traps:
                c.helper("A84SE").fire(c, "EXIT")
            c.flush_out()
            j.status = c.status
        except KeyboardInterrupt:
            j.status = 143
        except MemoryError:
            j.status = 1
            term.write(ERR + "ash: out of memory\n")
        except Exception as e:
            j.status = 1
            term.write(ERR + "ash: " + repr(e) + "\n")
        mark()

    if not live():
        ON[1] = sh.k
        ON[2] = sh.term
        time.job(switch, None)
    NEW.append(dict(sh.k.env))
    JOBS.append(j)
    try:
        _on = 1
        j.slot = time.job(run) if size == 20 else time.job(run, size)
    except MemoryError:
        pass
    if not j.slot:
        NEW.clear()
        JOBS.remove(j)
        live()
        sh.err("ash: " + ("out of memory" if len(JOBS) < 4 else "too many jobs"))
        return
    sh.status = 0
    mark()
    if unit is None:
        sh.bg = str(PID + n)
        if not sh._depth and not isinstance(sh._sink, list):     # (not in a pipe or $( ): bash runs those apart)
            sh.term.write("[" + str(n) + "] " + sh.bg + "\n")
    return j


def report(sh):
    # before a prompt: what has ended meanwhile
    for j in list(JOBS):
        if j.unit is not None:
            if j.status is not None:
                JOBS.remove(j)
            continue
        if j.status is not None and not j.told:
            j.told = True
            sh.term.write(j.show() + (" (output: fg " + str(j.n) + ")" if j.term.text else "") + "\n")
        if j.told and (not j.term.text or len(JOBS) > 6):
            JOBS.remove(j)
    live()


def drain(sh, box):
    # a part of a pipe or a $( ) ends: wait for the jobs started in it that write into it. They were its own: forget them
    for j in own():
        if j.out[0] is box or j.out[1] is box:
            while j.status is None:
                sh.poll(True)
                time.sleep(0.05)
            JOBS.remove(j)
    live()


def stop(jobs):
    # end them, and wait until they have (3 s at most: one may be in the middle of a long step)
    if jobs is JOBS:
        DAEMONS.clear()
    for j in jobs:
        if j.status is None:
            time.job(j.slot)
    for i in range(60):
        if not [j for j in jobs if j.status is None]:
            break
        time.sleep(0.05)
    return live()


def settle():
    # 2nd + ON: the other prompts end by the CLEARs that everybody gets now, an editor can keep its text (5 s at most)
    for i in range(100):
        if not [j for j in JOBS if j.unit == "session" and j.status is None]:
            break
        time.sleep(0.05)


def pick(sh, cmd, a):
    # the job that %2, 2, 102, %%, %name or nothing means
    s = a[1:] if a[:1] == "%" else a
    got = None
    if s in ("", "%", "+"):
        for j in own():
            if got is None or j.status is None or got.status is not None:
                got = j
    else:
        for j in own():
            if s == str(j.n) and (cmd != "kill" and cmd != "wait" or a[:1] == "%") or a == str(PID + j.n) \
                    or a[:1] == "%" and not s.isdigit() and j.text.startswith(s):
                got = j
    if got is None:
        sh.err(cmd + ": " + (a or "current") + ": no such job")
    return got


def stopped(sh):
    # what 2nd + mode left standing in another prompt: what Ctrl-Z does elsewhere
    if getattr(sh.term, "job", False) or not [j for j in JOBS if j.unit == "session"]:
        return []
    return sh.helper("A84E2").stopped()


def ended(sh, j):
    # wait for it, showing what it prints (fg); holding CLEAR ends it
    try:
        while j.status is None:
            j.output(sh)
            sh.poll(True)
            time.sleep(0.05)
    except KeyboardInterrupt:
        stop([j])
    j.output(sh)
    if j in JOBS:
        JOBS.remove(j)
    live()
    return j.status


def cmd_jobs(sh, args):
    if args and args[0] not in ("-l", "-p", "-r"):
        sh.err("usage: jobs [-lpr]")
        return 2
    for j in own():
        if "-p" in args:
            sh.out(str(PID + j.n) + "\n")
        elif "-r" not in args or j.status is None:
            s = j.show()
            sh.out((s if "-l" not in args else s.replace("] ", "] " + str(PID + j.n) + " ", 1)) + "\n")
            if j.status is not None:
                j.told = True
                if not j.term.text:
                    JOBS.remove(j)
    if not args or args[0] == "-l":
        for n, t in stopped(sh):
            sh.out("[p" + str(n) + "] Stopped  " + t + "\n")


def cmd_fg(sh, args):
    a = args[0].lstrip("%") if args else ""
    for n, t in stopped(sh):
        if a == "p" + str(n) or not args:
            return sh.call(["chvt", str(n)])
    j = pick(sh, "fg", args[0] if args else "")
    if j is None:
        return 1
    sh.flush_out()
    sh.term.write(j.text + "\n")
    return ended(sh, j)


def cmd_bg(sh, args):
    if args and args[0].lstrip("%")[:1] == "p":
        sh.err("bg: it goes on only in front: fg " + args[0])
        return 1
    j = pick(sh, "bg", args[0] if args else "")
    if j is None:
        return 1
    sh.err("bg: job " + str(j.n) + (" already in background" if j.status is None else " has ended"))


def cmd_wait(sh, args):
    # like ended(), but what they print stays there for `fg`, and CLEAR ends only the waiting
    st = 0
    want = []
    sh.flush_out()
    f = getattr(sh.term, "busy", None)
    if f is not None:
        f()                         # what was printed before it shows now
    for a in args:
        j = pick(sh, "wait", a)
        if j is None:
            st = 127
        else:
            want.append(j)
    for j in want if args else own():
        while j.status is None:
            sh.poll(True)
            time.sleep(0.05)
        if args:
            st = j.status
    return st


def cmd_kill(sh, args):
    sig = "TERM"
    if args and args[0] == "-l":
        sh.out("HUP INT KILL TERM\n")
        return
    if args and args[0] == "-s":
        args = ["-" + "".join(args[1:2])] + args[2:]
    if args and args[0][:1] == "-":
        sig = args[0][1:].upper()
        sig = sig[3:] if sig[:3] == "SIG" else sig
        args = args[1:]
        if sig not in ("0", "1", "2", "9", "15", "HUP", "INT", "KILL", "TERM"):
            sh.err("kill: " + sig + ": not possible here (HUP INT KILL TERM)")
            return 1
    if not args:
        sh.err("usage: kill [-SIGNAL] %JOB|PID...")
        return 2
    st = 0
    for a in args:
        if a == "84" and sig == "0":
            continue
        if a == "84":
            sh.err("kill: 84 is this shell: use exit")
            st = 1
            continue
        j = pick(sh, "kill", a)
        if j is None or j.status is not None:
            if j is not None:
                sh.err("kill: " + a + ": no such process")
            st = 1
        elif sig != "0":
            time.job(j.slot)
            time.sleep(0)       # (it ends now, if it can)
    return st


COMMANDS.update({"jobs": cmd_jobs, "fg": cmd_fg, "bg": cmd_bg, "wait": cmd_wait, "kill": cmd_kill})
