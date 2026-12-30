# A84D1: the services that come with Arch84 (Arch84 module, lazily loaded; their units: A84SY.BUILT): autosave, battery, atd, timesyncd, pacman-update.
# They share one job, a step of each every second, so that they do not use up the jobs and 20 KB of memory each. A step must be short: what `at` runs gets a job.
from A84FS import CLR, StorageError, VFSError, mono_s, ms_since, now_ms
from A84CD import COMMANDS, DAEMONS, JOBS, NOTES

QUIET = 5               # seconds without a key before it saves: a save stops everything for a moment
SPOOL = "/var/spool/at/"
LEVELS = (100, 80, 60, 40, 20, 10, 5, 0)        # percent, roughly: the system tells eight steps apart


def bar(text=None):
    # the bar at the top (without a text: the battery); None where Arch84 has no hold of it
    try:
        import ti_system
        return ti_system.bar(text) if text is not None else ti_system.bar()
    except (ImportError, AttributeError):
        return None


def notify(sh, text):
    # at once in the bar, and as a line before the next prompt (A84SH.run)
    text = " ".join(text.split())
    if len(NOTES) > 9:
        NOTES.pop(0)
    NOTES.append(text)
    bar(text)


def show_notes(sh):
    while NOTES:
        sh.term.write(CLR + "y* " + NOTES.pop(0) + "\n")
    bar("ARCH84")
    if JOBS:
        sh.helper("A84PJ").mark()


def autosave(sh, wait=120):
    # WAIT seconds after something changed, save. Nothing is said about a save that worked: the journal is a file too, so
    # each save would be the reason for the next one
    wait *= 1000
    since = None
    said = ""
    while True:
        yield
        if not sh.vfs.dirty:
            since = None
            continue
        if since is None:
            since = now_ms()
        d = ms_since(since)
        if d is None or d < wait:
            continue
        q = getattr(sh.helper("A84PJ").ON[2], "at", None)
        q = None if q is None else ms_since(q)
        if q is not None and q < QUIET * 1000 and d < wait * 5:
            continue
        try:
            sh.k.sync()
            said = ""
        except StorageError as e:
            if not sh.k.sync_ok:
                raise                   # (what is stored did not load: only a person may write over it)
            if str(e) != said:
                said = str(e)
                sh.helper("A84JR").note(sh, "autosave", "not saved: " + said)
            since = now_ms()


def battery(sh):
    # warns once at each step down from 20 %, and saves before it is empty
    told = 0
    while True:
        b = bar()
        if b is None:
            raise VFSError("no way to read the battery here")
        if b > 7 or b < 4:
            told = 0
        elif b > told:
            told = b
            t = "Battery low: about " + str(LEVELS[b]) + "%"
            if b > 5 and sh.vfs.dirty and sh.k.sync_ok:
                try:
                    sh.k.sync()
                    t = "Battery empty, files saved"
                except StorageError:
                    t = "Battery empty, NOT saved"
            notify(sh, t)
        for i in range(20):
            yield


def queue(sh):
    # [(when, number)] of what `at` has to do, the next one first
    v = sh.vfs
    out = []
    if v.isdir(SPOOL[:-1]):
        for n in v.listdir(SPOOL[:-1]):
            t = ""
            for t in v.lines(SPOOL + n):
                break                   # (its first line)
            if n.isdigit() and t[:2] == "# " and t[2:].isdigit():
                out.append((int(t[2:]), int(n)))
    out.sort()
    return out


def clock(sh):
    c = sh.vfs.clk
    return None if c is None else c + mono_s()


def atd(sh):
    # what was due while Arch84 was closed comes at once
    while True:
        t = clock(sh)
        if t is not None:
            for when, n in queue(sh):
                if when > t:
                    break
                p = SPOOL + str(n)
                lines = list(sh.vfs.lines(p))[1:]
                j = sh.helper("A84PJ").start(sh, lambda c: at_run(c, n, lines), "at", "at")
                if j is None:
                    break               # (no job free, no memory: at the next step)
                sh.vfs.remove(p)
        yield


def at_run(c, n, lines):
    c.cwd = c.k.env.get("HOME", "/")
    st = c.run_script(lines, ["at"])
    c.flush_out()
    t = "".join(c.term.text)
    c.term.text = []
    if t:
        c.helper("A84JR").note(c, "at", t)
        t = t.strip().split("\n")[0]
    if t or st:                 # (nothing to say: it may have sent its own message, and this would be over it)
        notify(c, t or "at: job " + str(n) + " failed")


def every(sh, name, work, hours):
    # work(shell of a job) -> did it work? Again after HOURS, or after a quarter of an hour. A job of its own: the network takes its time
    while True:
        b = bar()
        j = None
        if b is None or b > 7 or b < 4:         # (not with a battery that is low)
            j = sh.helper("A84PJ").start(sh, lambda c: work(c), name, name)
        while j and j.status is None:
            yield
        t = now_ms()
        n = (hours * 60 if j and j.status == 0 else 15) * 60000
        while ms_since(t) < n:
            yield


def quiet(c, args):
    # a command of a service -> its status; what it said goes to the journal when it failed
    st = c.call(args)
    c.flush_out()
    t = "".join(c.term.text)
    c.term.text = []
    if st:
        c.helper("A84JR").note(c, " ".join(args[:2]), t)
    return st, t


def set_clock(c):
    c.status = quiet(c, ["ntpdate"])[0]


def update(c):
    # what can be updated is; a new version of Arch84 itself waits for a restart, which stays the user's choice
    st, t = quiet(c, ["pacman", "-Syu", "--noconfirm"])
    c.status = st
    n = t.count("\nupgraded ") + (t[:9] == "upgraded ")
    if n:
        notify(c, str(n) + (" package" if n == 1 else " packages") + " updated")
        c.helper("A84JR").note(c, "pacman-update", t)
    if "Arch84 is updated:" in t:
        notify(c, "Arch84 updated: type reboot")


SERVICES = {"autosave": autosave, "battery": battery, "atd": atd, "timesyncd": lambda sh: every(sh, "timesyncd", set_clock, 6),
            "pacman-update": lambda sh: every(sh, "pacman-update", update, 12)}


def serve(sh):
    # the job: until no service is left
    import time
    gens = {}
    while DAEMONS:
        for n in list(DAEMONS):
            if DAEMONS[n]:              # (just started)
                DAEMONS[n] = 0
                gens[n] = SERVICES[n](sh) if n in SERVICES else sh.helper("A84TM").timer(sh, n)
            try:
                next(gens[n])
            except Exception as e:
                DAEMONS.pop(n)
                gens.pop(n)
                y = sh.helper("A84SY")
                y.states(sh)[y.unit(n)] = ("failed", 1, sh.helper("A84JR").stamp(sh))
                sh.helper("A84JR").note(sh, n, str(e) or repr(e))
        time.sleep(1)


def cmd_autosave(sh, args):
    import time
    if len(args) > 1 or args and not (args[0].isdigit() and int(args[0])):
        sh.err("usage: autosave [SECONDS]")
        return 2
    try:
        for x in autosave(sh, int(args[0]) if args else 120):
            sh.poll(True)
            time.sleep(1)
    except StorageError as e:
        sh.err("autosave: " + str(e))
        return 1


def cmd_notify(sh, args):
    if args and args[0] == "-u":
        args = args[2:]
    if not args:
        sh.err("usage: notify-send TITLE [TEXT]")
        return 2
    notify(sh, ": ".join(args))


def cmd_acpi(sh, args):
    b = bar()
    if b is None:
        sh.err("No support for device type: power_supply")
        return 1
    p = LEVELS[b & 7]
    sh.out("Battery 0: " + ("Charging" if b > 7 else "Discharging") + ("" if b > 7 else ", about " + str(p) + "%") + "\n")


def cmd_at(sh, args):
    if args and args[0] in ("-l", "-r", "-d"):
        return (cmd_atq if args[0] == "-l" else cmd_atrm)(sh, args[1:])
    # the time ends where the command begins: the longest part that is one
    c5 = sh.helper("A84C5")
    k = len(args)
    t = None
    while k and t is None:
        s = " ".join(args[:k])
        for a in ("now", "+"):          # now + 5 minutes
            s = s[len(a):].strip() if s[:len(a)] == a else s
        t = c5.when(sh, s) if s else None
        if t is None:
            k -= 1
    if t is None:
        sh.err("usage: at TIME [COMMAND] (15:30, tomorrow, now + 5 minutes; without COMMAND it is read), at -l, at -r NUMBER")
        return 2
    now = clock(sh)
    if isinstance(t, str) or now is None:
        sh.err("at: the clock is not set (ntpdate, date -s)")
        return 1
    t = (t[0] - 18262) * 86400 + t[1]
    if t <= now and args[k - 1:k] and ":" in args[k - 1]:
        t += 86400                      # (that time is over today)
    if t < now:
        sh.err("at: that is in the past")
        return 1
    cmd = [" ".join(args[k:])] if k < len(args) else list(sh.lines("-"))
    if not "".join(cmd).strip():
        sh.err("at: nothing to do")
        return 1
    v = sh.vfs
    for i in range(1, 4):
        d = "/".join(SPOOL.split("/")[:i + 1])
        if not v.isdir(d):
            v.mkdir(d)
    n = 1
    for x in queue(sh):
        n = max(n, x[1] + 1)
    v.write(SPOOL + str(n), "# " + str(t) + "\n" + "\n".join(cmd) + "\n")
    sh.out("job " + str(n) + " at " + shown(sh, t) + "\n")
    if "atd" not in DAEMONS:
        return sh.call(["systemctl", "enable", "--now", "atd"])


def shown(sh, t):
    return sh.helper("A84JR").stamp(sh, t)


def cmd_atq(sh, args):
    for t, n in queue(sh):
        sh.out(str(n) + "\t" + shown(sh, t) + "  " + list(sh.vfs.lines(SPOOL + str(n)))[1] + "\n")


def cmd_atrm(sh, args):
    st = 0 if args else 2
    if st:
        sh.err("usage: atrm NUMBER...")
    for a in args:
        if a.isdigit() and sh.vfs.isfile(SPOOL + a):
            sh.vfs.remove(SPOOL + a)
        else:
            sh.err("Cannot find jobid " + a)
            st = 1
    return st


COMMANDS.update({"autosave": cmd_autosave, "notify-send": cmd_notify, "acpi": cmd_acpi, "at": cmd_at, "atq": cmd_atq, "atrm": cmd_atrm})
