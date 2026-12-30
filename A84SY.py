# A84SY: systemctl (Arch84 module, lazily loaded). A unit is a file like on Arch:
# /etc/systemd/system/NAME.service. A service is its commands, run once, at boot when it is enabled. With Type=simple in
# it (flash build) it goes on running in the background as a job (A84PJ). What it prints goes to the journal (A84JR).
from A84FS import LINK, VFSError, ms_since, now_ms
from A84CD import COMMANDS, DAEMONS, JOBS, fail
from A84JR import note, show, stamp

DIRS = ("/etc/systemd/system/", "/usr/lib/systemd/system/")
WANTS = "/etc/systemd/system/multi-user.target.wants/"
# services that come with Arch84; a file of the same name in DIRS[0] replaces one
BUILT = {"autosave": "Save changed files after two minutes", "battery": "Warn when the battery is low, save before it is empty",
         "atd": "Run what at has in its list", "timesyncd": "Set the clock from the computer",
         "pacman-update": "Install updates; a new Arch84 starts with your next reboot"}
VERBS = ("status start stop restart enable disable is-active is-enabled is-failed cat list-units list-unit-files list-timers "
         "daemon-reload reset-failed reboot poweroff help")


def states(sh):
    # what the units did since the start of this session: {name: (state, status, when)}
    k = sh.k
    if not hasattr(k, "units"):
        k.units = {}
    return k.units


def unit(name):
    return name if name[-8:] == ".service" or name[-7:] == ".target" or name[-6:] == ".timer" else name + ".service"


def short(name):
    # as the journal and DAEMONS have it
    return name[:-8] if name[-8:] == ".service" else name


def find(sh, name):
    for d in DIRS:
        if sh.vfs.isfile(d + unit(name)):
            return d + unit(name)
    if short(name) in BUILT:
        return DIRS[1] + unit(name)
    return None


def lines(sh, path):
    # of the file, or of the built-in one
    if sh.vfs.isfile(path):
        return sh.vfs.lines(path)
    c = path[len(DIRS[1]):-8]
    d = BUILT[c]
    return ("[Unit]\nDescription=" + d + "\n[Service]\nType=simple\nExecStart=built-in " + c + "\n[Install]\nWantedBy=multi-user.target").split("\n")


def parsed(sh, path):
    # {key: [values]}
    out = {}
    for ln in lines(sh, path):
        ln = ln.strip()
        i = ln.find("=")
        if i > 0 and ln[0] not in "#;":
            out.setdefault(ln[:i].strip(), []).append(ln[i + 1:].strip())
    return out


def enabled(sh, name):
    return sh.vfs.get(WANTS + unit(name), False) is not None


def run(sh, name, key="ExecStart"):
    # -> did it work? a "-" before a command: its failure does not count
    if name[-6:] == ".timer":
        return key == "ExecStart" and timed(sh, name)
    path = find(sh, name)
    u = parsed(sh, path)
    if key == "ExecStart" and u.get("Type") == ["simple"] and key in u:
        return live(sh, unit(name), u)
    keep = sh._sink, sh._esink
    st = 0
    out = [""]
    try:
        for c in u.get(key, ()):
            sh._sink = sh._esink = out
            bad = sh.run_script([c.lstrip("-@+!")], [unit(name)])
            if bad and c[:1] != "-":
                st = bad
                break
    except KeyboardInterrupt:
        st = 130
    finally:
        sh._sink, sh._esink = keep
    ok = not st and key in u
    if not key in u and key == "ExecStart":
        out[0] += "no ExecStart= in it\n"
    note(sh, short(name), out[0])
    if key == "ExecStart":
        stay = u.get("RemainAfterExit", ("",))[0] in ("yes", "true", "1")
        states(sh)[unit(name)] = ("active (exited)" if ok and stay else "inactive (dead)" if ok else "failed", st, stamp(sh))
        note(sh, "systemd", ("Started " if ok else "Failed to start ") + u.get("Description", (unit(name),))[0] + ".")
    return ok


def shared(sh, name, state, text):
    # one job for the services that come with Arch84 and the timers
    known = states(sh)
    n = short(name)
    run = not [j for j in JOBS if j.unit == "arch84" and j.status is None]
    DAEMONS[n] = 1
    if run and sh.helper("A84PJ").start(sh, lambda c: c.helper("A84D1").serve(c), "services", "arch84") is None:
        DAEMONS.clear()
        known[name] = ("failed", 1, stamp(sh))
        return False
    if n in DAEMONS:                    # (else its first step failed already)
        known[name] = (state, 0, stamp(sh))
    note(sh, "systemd", "Started " + text + ".")
    return n in DAEMONS


def timed(sh, name):
    try:
        sh.helper("A84TM").load(sh, name)       # (what is wrong with it is said now)
    except VFSError as e:
        note(sh, name, str(e))
        states(sh)[name] = ("failed", 1, stamp(sh))
        return False
    return shared(sh, name, "active (waiting)", name)


def live(sh, name, u):
    # a service that stays: a job. -> did it start?
    known = states(sh)
    pj = sh.helper("A84PJ")
    c = u["ExecStart"][0]
    if c == "built-in " + name[:-8]:
        return shared(sh, name, "active (running)", BUILT[name[:-8]])

    def once(c):
        st = 1
        try:
            for x in u["ExecStart"]:
                st = c.run_script([x.lstrip("-@+!")], [name])
                if st:
                    break
        except Exception as e:
            c.err(repr(e))
        finally:
            c.flush_out()
            note(c, name[:-8], "".join(c.term.text))
            c.term.text = []
        return st

    def body(c):
        st = 1
        again = u.get("Restart", ("no",))[-1]
        when = []
        try:
            while True:
                when = when[-4:] + [now_ms()]        # (as sleep counts; the clock chip stands still in the emulator)
                st = once(c)
                # (130: ended by hand)
                if known.get(name, ("",))[0] != "active (running)" or st == 130 or again != "always" and (again != "on-failure" or not st):
                    break
                if len(when) > 4 and (ms_since(when[0]) or 0) < 10000:
                    note(c, "systemd", name + ": Start request repeated too quickly.")
                    st = st or 1
                    break
                note(c, "systemd", name + ": Scheduled restart job.")
                c.run_script(["sleep " + u.get("RestartSec", ("0.1",))[-1].rstrip("s")], [])
        finally:
            if known.get(name, ("",))[0] == "active (running)":
                known[name] = ("failed" if st else "inactive (dead)", st, stamp(c))
    known[name] = ("active (running)", 0, stamp(sh))
    if pj.start(sh, body, u["ExecStart"][0], name) is None:
        known[name] = ("failed", 1, stamp(sh))
        note(sh, "systemd", "Failed to start " + name + ".")
        return False
    note(sh, "systemd", "Started " + u.get("Description", (name,))[0] + ".")
    return known[name][0] != "failed"


def boot(sh):
    # the enabled services, from A84BT.run_startup
    t = sh.term
    for n in sh.vfs.listdir(WANTS[:-1]):
        if find(sh, n) is None:
            t.post("[ WARN ] " + n + ": no such unit\n")
            continue
        sh.k.spin("Starting " + n)
        t.post(("[  OK  ] Started " if run(sh, n) else "[FAILED] Start ") + n + "\n")


def all_units(sh):
    out = []
    for d in DIRS:
        if sh.vfs.isdir(d[:-1]):
            out += [n for n in sh.vfs.listdir(d[:-1]) if (n[-8:] == ".service" or n[-6:] == ".timer") and n not in out]
    for n in BUILT:
        if unit(n) not in out:
            out.append(unit(n))
    out.sort()
    return out


def status(sh, n):
    path = find(sh, n)
    u = parsed(sh, path)
    state, st, at = states(sh).get(unit(n), ("inactive (dead)", 0, ""))
    sh.out("* " + unit(n) + (" - " + u["Description"][0] if "Description" in u else "") + "\n   Loaded: loaded (" + path + "; "
           + ("enabled" if enabled(sh, n) else "disabled") + ")\n   Active: " + state + (" since " + at if at not in ("", "-") else "")
           + (" (status " + str(st) + ")" if st else "") + "\n")
    show(sh, short(unit(n)), 5)
    return 0 if state[:6] == "active" else 3


def act(sh, verb, n, now, known):
    # one unit -> status
    link = WANTS + unit(n)
    path = find(sh, n)
    if path is None and not (verb == "disable" and enabled(sh, n)):
        sh.err("Unit " + unit(n) + (" could not be found." if verb == "status" else " not found."))
        return 4 if verb == "status" else 5
    state = known.get(unit(n), ("inactive (dead)",))[0]
    if verb == "status":
        return status(sh, n)
    if verb == "cat":
        sh.out("# " + path + "\n")
        for ln in lines(sh, path):
            sh.out(ln + "\n")
    elif verb == "is-enabled":
        sh.out(("enabled" if enabled(sh, n) else "disabled") + "\n")
        return 0 if enabled(sh, n) else 1
    elif verb == "is-active" or verb == "is-failed":
        sh.out(state.split(" ")[0] + "\n")
        return 0 if state[:6] == verb[3:] else 3 if verb == "is-active" else 1
    elif verb == "enable":
        if not enabled(sh, n) and not enable(sh, n, path, link):
            return 1
    elif verb == "disable" and enabled(sh, n):
        sh.vfs.remove(link)
        sh.out("Removed " + link + ".\n")
    if verb in ("stop", "restart") or verb == "disable" and now:
        if state[:6] == "active":
            was = state in ("active (running)", "active (waiting)")
            known[unit(n)] = ("inactive (dead)", 0, stamp(sh))
            if was and DAEMONS.pop(short(unit(n)), None) is None:
                jobs = [j for j in JOBS if j.unit == unit(n)]
                if sh.helper("A84PJ").stop(jobs) and [j for j in jobs if j.status is None]:
                    known[unit(n)] = (state, 0, stamp(sh))
                    sh.err("Unit " + unit(n) + " does not stop")
                    return 1
            if not was or "ExecStop" in parsed(sh, path):
                run(sh, n, "ExecStop")
            note(sh, "systemd", "Stopped " + unit(n) + ".")
        known[unit(n)] = ("inactive (dead)", 0, stamp(sh))
    if (verb in ("start", "restart") or verb == "enable" and now) and (state[:6] != "active" or verb == "restart"):
        if not run(sh, n):
            sh.err("Job for " + unit(n) + " failed. See 'systemctl status " + n + "'.")
            return 1
    return 0


def enable(sh, n, path, link):
    if "WantedBy" not in parsed(sh, path):
        sh.err(unit(n) + " has no [Install] WantedBy=, so it cannot be enabled")
        return False
    p = ""
    for d in WANTS[1:-1].split("/"):
        p += "/" + d
        if not sh.vfs.isdir(p):
            sh.vfs.mkdir(p)
    sh.vfs.write(link, path)
    sh.vfs.get(link).m = LINK
    sh.out("Created symlink " + link + " -> " + path + ".\n")
    return True


def cmd_systemctl(sh, args):
    now = "--now" in args
    failed = "--failed" in args
    args = [a for a in args if a[:2] != "--"]
    verb = args[0] if args else "list-units"
    names = args[1:]
    known = states(sh)
    if verb == "reboot" or verb == "poweroff":
        return sh.call([verb])
    if verb in ("daemon-reload", "reset-failed"):
        if verb[0] == "r":
            known.clear()
        return 0
    if verb == "list-timers":
        sh.helper("A84TM").table(sh)
        return 0
    if verb == "list-units" or verb == "list-unit-files" or verb == "status" and not names:
        n = 0
        for u in all_units(sh):
            state = known.get(u, ("inactive (dead)",))[0]
            if verb == "list-unit-files":
                sh.out(u + "  " + ("enabled" if enabled(sh, u) else "disabled") + "\n")
            elif failed and state != "failed":
                continue
            else:
                sh.out(("* " if state == "failed" else "  ") + u + "  " + state + "\n")
            n += 1
        sh.out(str(n) + (" unit files" if verb == "list-unit-files" else " units") + " listed.\n")
        return 0
    if verb not in VERBS.split(" ") or not names:
        sh.err("systemctl: " + ("which unit?" if verb in VERBS.split(" ") else "Unknown command verb '" + verb + "'"))
        return 1
    st = 0
    for n in names:
        try:
            st = act(sh, verb, n, now, known) or st
        except VFSError as e:
            st = fail(sh, "systemctl", n, e)
    return st


COMMANDS.update({"systemctl": cmd_systemctl})
