# A84TM: timers (Arch84 module, lazily loaded). NAME.timer beside NAME.service, as systemd has them: OnCalendar= (daily,
# Mon..Fri 07:30, *-*-01, *:0/15), OnBootSec=, OnUnitActiveSec=, Persistent=true, Unit=. Each is a step a second in the
# job of the services (A84D1.serve); what it starts gets a job of its own. Times are seconds since 2020, as vfs.clk.
from A84FS import VFSError, ms_since, now_ms

NAMES = {"minutely": "*:*", "hourly": "*:00", "daily": "00:00", "weekly": "Mon 00:00", "monthly": "*-*-01", "yearly": "*-01-01"}
WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
UNITS = {"": 1, "sec": 1, "second": 1, "m": 60, "min": 60, "minute": 60, "h": 3600, "hr": 3600, "hour": 3600,
         "d": 86400, "day": 86400, "w": 604800, "week": 604800}
STAMPS = "/var/lib/systemd/timers"


def field(s, lo, hi, day=False):
    # "*", "5", "1,3", "1..5", "0/15" -> the numbers it means
    out = []
    for p in s.split(","):
        w = p.split("/")
        r = w[0].split("..")
        if day:
            r = [str(WEEK.index(x[:3].lower()) + 1) for x in r]
        if r == ["*"]:
            a, b = lo, hi
        else:
            a, b = int(r[0]), int(r[-1])
            if len(w) > 1 and len(r) < 2:
                b = hi
        n = int(w[1]) if len(w) > 1 else 1
        if not lo <= a <= b <= hi or n < 1 or len(w) > 2 or len(r) > 2:
            raise ValueError()
        out += [x for x in range(a, b + 1, n) if x not in out]
    out.sort()
    return out


def calendar(s):
    # OnCalendar= -> (weekdays, years, months, days, hours, minutes, seconds)
    week, date, at = "mon..sun", "*-*-*", "00:00:00"
    try:
        for w in NAMES.get(s.lower(), s).split():
            if ":" in w:
                at = w if w.count(":") == 2 else w + ":00"
            elif "-" in w:
                date = w if w.count("-") == 2 else "*-" + w
            else:
                week = w
        y, m, d = date.split("-")
        h, mi, sec = at.split(":")
        if not s:
            raise ValueError()
        return (field(week, 1, 7, True), field(y, 2020, 2099), field(m, 1, 12), field(d, 1, 31), field(h, 0, 23), field(mi, 0, 59),
                field(sec, 0, 59))
    except ValueError:
        raise VFSError("OnCalendar=" + s + ": not a time I know")


def after(sh, c, t):
    # the first moment of c later than t, or None
    from A84C5 import civil_from_days
    t += 1
    day = i = t // 86400
    while i < day + 3000:
        y, m, d = civil_from_days(i + 18262)
        if y not in c[1] or m not in c[2]:
            i += max(1, 29 - d)         # (not past the first of the next month)
            continue
        if d in c[3] and (i + 2) % 7 + 1 in c[0]:       # (2020 began on a Wednesday)
            now = t % 86400 if i == day else 0
            for h in c[4]:
                if h * 3600 + 3599 < now:
                    continue
                for mi in c[5]:
                    x = h * 3600 + mi * 60
                    if x + 59 >= now:
                        for s in c[6]:
                            if x + s >= now:
                                return i * 86400 + x + s
        i += 1


def span(s):
    # "90", "5min", "1h 30min" -> seconds
    n = u = ""
    out = 0
    try:
        for ch in s + "0":
            if ch.isdigit() or ch == ".":
                if u:
                    out += float(n) * UNITS[u.lower().rstrip("s")]
                    n = u = ""
                n += ch
            elif ch.isalpha():
                u += ch
        if u or len(n) > 1:
            out += float(n[:-1])        # (without a unit)
        if u or "ms" in s or not s:
            raise ValueError()
        return out
    except (ValueError, KeyError):
        raise VFSError(s + ": not a time span")


def load(sh, name):
    # -> (service, calendars, the first after, again after, catch up?)
    y = sh.helper("A84SY")
    u = y.parsed(sh, y.find(sh, name))
    svc = y.unit(u.get("Unit", (name[:-6],))[-1])
    if y.find(sh, svc) is None:
        raise VFSError("Unit " + svc + " not found")
    cal = [calendar(s) for s in u.get("OnCalendar", ())]
    boot = [span(s) for k in ("OnBootSec", "OnStartupSec", "OnActiveSec") for s in u.get(k, ())]
    again = [span(s) for k in ("OnUnitActiveSec", "OnUnitInactiveSec") for s in u.get(k, ())]
    if not cal and not boot and not again:
        raise VFSError("no OnCalendar=, OnBootSec= or OnUnitActiveSec= in it")
    again = max(1, min(again)) if again else None
    return svc, cal, min(boot) if boot else again, again, u.get("Persistent", ("",))[-1] in ("true", "yes", "1")


def soonest(sh, cal, t):
    x = [n for n in [after(sh, c, t) for c in cal] if n is not None]
    return min(x) if x else None


def keep(sh, name, t):
    p = ""
    for d in STAMPS[1:].split("/"):
        p += "/" + d
        if not sh.vfs.isdir(p):
            sh.vfs.mkdir(p)
    sh.vfs.write(p + "/stamp-" + name, str(t) + "\n")


def timer(sh, name):
    from A84CD import JOBS
    svc, cal, mono, again, catch = load(sh, name)
    k = sh.k
    if not hasattr(k, "timers"):
        k.timers = {}
    v = sh.vfs
    was = now_ms()
    up = 0                              # ms since it started (added up: the counter itself begins again after some days)
    mono = None if mono is None else mono * 1000
    base = nxt = last = None

    def body(c):
        c.cwd = "/"
        c.status = 0 if c.helper("A84SY").run(c, svc) else 1
    while True:
        d = ms_since(was) or 0
        was = now_ms()
        up += d
        t = sh.helper("A84D1").clock(sh)
        if cal and t is not None and v.clk != base:     # (the clock was set)
            n = t
            if base is None and catch:
                p = STAMPS + "/stamp-" + name
                if v.isfile(p):
                    n = min(t, int(v.read(p)))
                else:
                    keep(sh, name, t)
            base = v.clk
            nxt = soonest(sh, cal, n)
        if nxt is not None and t >= nxt or mono is not None and up >= mono:
            if not [j for j in JOBS if j.unit == svc and j.status is None]:     # (else: it still runs, this time is left out)
                if sh.helper("A84PJ").start(sh, body, svc, svc) is None:
                    yield               # (no job free, no memory: at the next step)
                    continue
            last = t
            if cal and t is not None:
                nxt = soonest(sh, cal, t)
                if catch:
                    keep(sh, name, t)
            mono = None if again is None else up + again * 1000
        left = [x for x in (None if nxt is None else nxt - t, None if mono is None else (mono - up) // 1000) if x is not None]
        k.timers[name] = (min(left) if left else None, last, svc)
        yield


def long(n):
    n = int(n)
    if n >= 86400:
        return str(n // 86400) + "d " + str(n % 86400 // 3600) + "h"
    if n >= 3600:
        return str(n // 3600) + "h " + str(n % 3600 // 60) + "min"
    return str(n // 60) + "min" if n >= 60 else str(n) + "s"


def table(sh):
    # systemctl list-timers: the next one first
    from A84CD import DAEMONS
    from A84JR import stamp
    t = sh.helper("A84D1").clock(sh)
    r = []
    for n, x in getattr(sh.k, "timers", {}).items():
        if n in DAEMONS:
            r.append((1 << 40 if x[0] is None else x[0], n, x))
    r.sort(key=lambda x: x[:2])
    for a, n, x in r:
        sh.out(n + "  " + ("never" if x[0] is None else "in " + long(x[0]) + ("" if t is None else " (" + stamp(sh, int(t + x[0])) + ")"))
               + ("" if x[1] is None else ", last " + stamp(sh, x[1])) + "\n")
    sh.out(str(len(r)) + " timers listed.\n")
