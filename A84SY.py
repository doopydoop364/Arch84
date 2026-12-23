# A84SY: systemctl, journalctl, logger (Arch84 module, lazily loaded). A unit is a file like on Arch:
# /etc/systemd/system/NAME.service. One thing runs at a time here: a service is its commands, run once, at boot when it
# is enabled. What it prints goes to the journal.
from A84FS import LINK, VFSError
from A84CD import COMMANDS, fail

DIRS = ("/etc/systemd/system/", "/usr/lib/systemd/system/")
WANTS = "/etc/systemd/system/multi-user.target.wants/"
JOURNAL = "/var/log/journal"
KEEP = 4000             # characters of the journal that stay
VERBS = ("status start stop restart enable disable is-active is-enabled is-failed cat list-units list-unit-files "
         "daemon-reload reset-failed reboot poweroff help")


def states(sh):
    # what the units did since the start of this session: {name: (state, status, when)}
    k = sh.k
    if not hasattr(k, "units"):
        k.units = {}
    return k.units


def stamp(sh):
    from A84MD import when, two, MONTHS
    v = sh.vfs
    if v.clk is None:
        return "-"
    from A84FS import mono_s
    y, m, d, h = when((v.clk + mono_s()) // 60)
    return m + " " + two(d) + " " + h


def note(sh, who, text):
    # lines for the journal; its oldest ones go. Everybody may write there
    v = sh.vfs
    uid = v.uid
    v.uid = 0
    try:
        add(sh, v, who, text)
    finally:
        v.uid = uid


def add(sh, v, who, text):
    old = v.read(JOURNAL) if v.isfile(JOURNAL) else ""
    at = stamp(sh) + " " + who + ": "
    for ln in text.split("\n"):
        if ln:
            old += at + ln + "\n"
    if len(old) > KEEP:
        old = old[old.find("\n", len(old) - KEEP * 3 // 4) + 1:]
    v.write(JOURNAL, old)


def unit(name):
    return name if name[-8:] == ".service" or name[-7:] == ".target" else name + ".service"


def find(sh, name):
    for d in DIRS:
        if sh.vfs.isfile(d + unit(name)):
            return d + unit(name)
    return None


def parsed(sh, path):
    # {key: [values]}
    out = {}
    for ln in sh.vfs.lines(path):
        ln = ln.strip()
        i = ln.find("=")
        if i > 0 and ln[0] not in "#;":
            out.setdefault(ln[:i].strip(), []).append(ln[i + 1:].strip())
    return out


def enabled(sh, name):
    return sh.vfs.get(WANTS + unit(name), False) is not None


def run(sh, name, key="ExecStart"):
    # -> did it work? a "-" before a command: its failure does not count
    path = find(sh, name)
    u = parsed(sh, path)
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
    note(sh, unit(name)[:-8], out[0])
    if key == "ExecStart":
        stay = u.get("RemainAfterExit", ("",))[0] in ("yes", "true", "1")
        states(sh)[unit(name)] = ("active (exited)" if ok and stay else "inactive (dead)" if ok else "failed", st, stamp(sh))
        note(sh, "systemd", ("Started " if ok else "Failed to start ") + u.get("Description", (unit(name),))[0] + ".")
    return ok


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
            out += [n for n in sh.vfs.listdir(d[:-1]) if n[-8:] == ".service" and n not in out]
    out.sort()
    return out


def status(sh, n):
    path = find(sh, n)
    u = parsed(sh, path)
    state, st, at = states(sh).get(unit(n), ("inactive (dead)", 0, ""))
    sh.out("* " + unit(n) + (" - " + u["Description"][0] if "Description" in u else "") + "\n   Loaded: loaded (" + path + "; "
           + ("enabled" if enabled(sh, n) else "disabled") + ")\n   Active: " + state + (" since " + at if at not in ("", "-") else "")
           + (" (status " + str(st) + ")" if st else "") + "\n")
    show(sh, unit(n)[:-8], 5)
    return 0 if state[:6] == "active" else 3


def show(sh, who, last, back=False):
    lines = []
    if sh.vfs.isfile(JOURNAL):
        for ln in sh.vfs.lines(JOURNAL):
            if not who or " " + who + ": " in ln:
                lines.append(ln)
                if last and len(lines) > last:
                    lines.pop(0)
    if back:
        lines.reverse()
    for ln in lines:
        sh.out(ln + "\n")
    return len(lines)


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
        link = WANTS + unit(n)
        if find(sh, n) is None and not (verb == "disable" and enabled(sh, n)):
            sh.err("Unit " + unit(n) + (" could not be found." if verb == "status" else " not found."))
            st = 4 if verb == "status" else 5
            continue
        state = known.get(unit(n), ("inactive (dead)",))[0]
        try:
            if verb == "status":
                st = status(sh, n) or st
            elif verb == "cat":
                sh.out("# " + find(sh, n) + "\n")
                for ln in sh.vfs.lines(find(sh, n)):
                    sh.out(ln + "\n")
            elif verb == "is-enabled":
                sh.out(("enabled" if enabled(sh, n) else "disabled") + "\n")
                st = st or (0 if enabled(sh, n) else 1)
            elif verb == "is-active" or verb == "is-failed":
                sh.out(state.split(" ")[0] + "\n")
                st = st or (0 if state[:6] == verb[3:] else 3 if verb == "is-active" else 1)
            elif verb == "enable":
                if not enabled(sh, n):
                    if "WantedBy" not in parsed(sh, find(sh, n)):
                        sh.err(unit(n) + " has no [Install] WantedBy=, so it cannot be enabled")
                        st = 1
                        continue
                    p = ""
                    for d in WANTS[1:-1].split("/"):
                        p += "/" + d
                        if not sh.vfs.isdir(p):
                            sh.vfs.mkdir(p)
                    sh.vfs.write(link, find(sh, n))
                    sh.vfs.get(link).m = LINK
                    sh.out("Created symlink " + link + " -> " + find(sh, n) + ".\n")
            elif verb == "disable":
                if enabled(sh, n):
                    sh.vfs.remove(link)
                    sh.out("Removed " + link + ".\n")
            if verb in ("stop", "restart") or verb == "disable" and now:
                if state[:6] == "active":
                    run(sh, n, "ExecStop")
                    note(sh, "systemd", "Stopped " + unit(n) + ".")
                known[unit(n)] = ("inactive (dead)", 0, stamp(sh))
            if (verb in ("start", "restart") or verb == "enable" and now) and (state[:6] != "active" or verb == "restart"):
                if not run(sh, n):
                    sh.err("Job for " + unit(n) + " failed. See 'systemctl status " + n + "'.")
                    st = 1
        except VFSError as e:
            st = fail(sh, "systemctl", n, e)
    return st


def cmd_journalctl(sh, args):
    who = ""
    last = 0
    back = boot_only = False
    i = 0
    while i < len(args):
        a = args[i]
        i += 1
        if a in ("-u", "-n", "-t") and i < len(args):
            v = args[i]
            i += 1
            if a == "-n":
                if not v.isdigit():
                    sh.err("journalctl: Failed to parse lines '" + v + "'")
                    return 1
                last = int(v)
            else:
                who = v[:-8] if v[-8:] == ".service" else v
        elif a == "-r":
            back = True
        elif a == "-b":
            boot_only = True
        elif a == "-e" or a == "-x" or a == "-xe" or a == "--no-pager":
            last = last or 20
        elif a == "--rotate" or a[:9] == "--vacuum-":
            if sh.vfs.isfile(JOURNAL):
                sh.vfs.remove(JOURNAL)
            return 0
        else:
            sh.err("usage: journalctl [-b] [-r] [-n N] [-u UNIT] [--vacuum-size=0]")
            return 1
    if boot_only:
        for m in sh.k.boot_msgs:
            sh.out(m + "\n")
        return 0
    if not show(sh, who, last, back):
        sh.out("-- No entries --\n")
    return 0


def cmd_logger(sh, args):
    who = sh.k.env.get("USER", "evo")
    if args[:1] == ["-t"] and len(args) > 1:
        who = args[1]
        args = args[2:]
    try:
        note(sh, who, " ".join(args) if args else "\n".join(sh.lines("-")))
    except VFSError as e:
        return fail(sh, "logger", JOURNAL, e)
    return 0


COMMANDS.update({"systemctl": cmd_systemctl, "journalctl": cmd_journalctl, "logger": cmd_logger})
