# A84C5: date reboot poweroff (Arch84 module, split from A84C2 so each lazily loaded piece
# has a small compile-time memory peak). Registers itself into COMMANDS.

from A84FS import VFSError, mono_s
from A84CD import COMMANDS, pad


def days_from_civil(y, m, d):
    if m <= 2:
        y -= 1
    era = y // 400
    yoe = y - era * 400
    if m > 2:
        mm = m - 3
    else:
        mm = m + 9
    doy = (153 * mm + 2) // 5 + d - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def civil_from_days(z):
    z += 719468
    era = z // 146097
    doe = z - era * 146097
    yoe = (doe - doe // 1460 + doe // 36524 - doe // 146096) // 365
    y = yoe + era * 400
    doy = doe - (365 * yoe + yoe // 4 - yoe // 100)
    mp = (5 * doy + 2) // 153
    d = doy - (153 * mp + 2) // 5 + 1
    if mp < 10:
        m = mp + 3
    else:
        m = mp - 9
    if m <= 2:
        y += 1
    return y, m, d


DAYS = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep",
          "Oct", "Nov", "Dec")
CLOCK_FILE = "/etc/clock"


def clock_now(sh):
    # (days_since_1970, seconds_of_day, None) or (None, None, reason)
    try:
        parts = sh.vfs.read(CLOCK_FILE).split()
        days = int(parts[0])
        secs = int(parts[1])
        mono = int(parts[2])
    except (VFSError, ValueError, IndexError):
        return None, None, "clock not set (date -s 'YYYY-MM-DD HH:MM:SS')"
    now = mono_s()
    if now is None:
        return None, None, "no clock available"
    el = now - mono
    if el < 0:
        return None, None, "clock lost, calculator restarted (date -s ...)"
    t = secs + el
    return days + t // 86400, t % 86400, None


def parse_stamp(parts):
    # ["2026-10-07", "17:20[:30]"] -> (days, secs) or None
    if len(parts) != 2:
        return None
    try:
        d = parts[0].split("-")
        t = parts[1].split(":")
        if len(d) != 3 or len(t) < 2 or len(t) > 3:
            return None
        y = int(d[0])
        mo = int(d[1])
        da = int(d[2])
        h = int(t[0])
        mi = int(t[1])
        se = 0
        if len(t) == 3:
            se = int(t[2])
    except ValueError:
        return None
    if y < 1970 or y > 2099 or not 1 <= mo <= 12 or not 1 <= da <= 31:
        return None
    if not (0 <= h < 24 and 0 <= mi < 60 and 0 <= se < 60):
        return None
    days = days_from_civil(y, mo, da)
    if civil_from_days(days) != (y, mo, da):      # e.g. Feb 30
        return None
    return days, h * 3600 + mi * 60 + se


def two(n):
    return ("0" + str(n))[-2:]


LONG = {"Tue": "sday", "Wed": "nesday", "Thu": "rsday", "Sat": "urday", "Jan": "uary", "Feb": "ruary", "Mar": "ch", "Apr": "il",
        "May": "", "Jun": "e", "Jul": "y", "Aug": "ust", "Sep": "tember", "Oct": "ober"}


def form(f, days, secs):
    # date +FORMAT. There is no time zone: the time is what was set, called UTC
    y, m, d = civil_from_days(days)
    w = (days + 4) % 7
    h = secs // 3600
    out = ""
    i = 0
    while i < len(f):
        c = f[i]
        i += 1
        if c != "%" or i == len(f):
            out += c
            continue
        c = f[i]
        i += 1
        bare = c == "-" and i < len(f)      # %-d: without the zero
        if bare:
            c = f[i]
            i += 1
        if c in "FTRDcrx":
            x = form({"F": "%Y-%m-%d", "T": "%H:%M:%S", "R": "%H:%M", "D": "%m/%d/%y", "x": "%m/%d/%y",
                      "c": "%a %b %e %T %Y", "r": "%I:%M:%S %p"}[c], days, secs)
        elif c in "aA":
            x = DAYS[w] + ("" if c == "a" else LONG.get(DAYS[w], "day"))
        elif c in "bhB":
            x = MONTHS[m - 1] + ("" if c != "B" else LONG.get(MONTHS[m - 1], "ember"))
        elif c == "j":
            x = ("00" + str(days - days_from_civil(y, 1, 1) + 1))[-3:]
        elif c in "ekl":
            x = pad({"e": d, "k": h, "l": (h + 11) % 12 + 1}[c], 2)
        else:
            x = {"Y": str(y), "y": two(y % 100), "C": two(y // 100), "m": two(m), "d": two(d), "H": two(h), "I": two((h + 11) % 12 + 1),
                 "M": two(secs // 60 % 60), "S": two(secs % 60), "p": "AM" if h < 12 else "PM", "P": "am" if h < 12 else "pm",
                 "s": str(days * 86400 + secs), "u": str(w or 7), "w": str(w), "n": "\n", "t": "\t", "%": "%", "Z": "UTC",
                 "z": "+0000"}.get(c, "%" + c)
        if bare:
            x = x.lstrip("0 ") or "0"
        out += x
    return out


UNITS = {"sec": 1, "second": 1, "min": 60, "minute": 60, "hour": 3600, "day": 86400, "week": 604800, "fortnight": 1209600}


def when(sh, s):
    # date -d: "2026-12-24 18:00", "@SECONDS", "tomorrow", "2 days ago", "2026-01-31 +1 month" -> (days, secs), None: no such date,
    # or a text: why the time now is not known
    words = s.lower().split()
    if s[:1] == "@":
        try:
            n = int(s[1:])
        except ValueError:
            return None
        return n // 86400, n % 86400
    at = None
    if words and len(words[0]) > 7 and words[0][4:5] == "-":
        w = words.pop(0).split("t")
        if len(w) > 1:
            words.insert(0, w[1])
        t = words.pop(0) if words and ":" in words[0] else "00:00"
        at = parse_stamp([w[0], t])
        if at is None:
            return None
    else:
        days, secs, why = clock_now(sh)
        if why:
            return why
        if words and ":" in words[0]:
            at = parse_stamp(["2000-01-01", words.pop(0)])
            if at is None:
                return None
            secs = at[1]
        at = days, secs
    days, secs = at
    if words and words[-1] == "ago":
        words.pop()
        sign = -1
    else:
        sign = 1
    while words:
        w = words.pop(0)
        if w in ("now", "today"):
            continue
        if w in ("tomorrow", "yesterday"):
            days += 1 if w == "tomorrow" else -1
            continue
        n = {"next": 1, "last": -1}.get(w)
        try:
            if n is None:
                n = int(w)
            u = words.pop(0)
        except (ValueError, IndexError):
            return None
        u = u[:-1] if u[-1:] == "s" else u
        n *= sign
        if u in ("month", "year"):
            y, m, d = civil_from_days(days)
            m += n * (12 if u == "year" else 1) - 1
            days = days_from_civil(y + m // 12, m % 12 + 1, d)
        elif u in UNITS:
            secs += n * UNITS[u]
        else:
            return None
    return days + secs // 86400, secs % 86400


def cmd_date(sh, args):
    # No wall clock exists in this Python, so the time is set by hand and
    # kept as (moment, monotonic counter) in /etc/clock. It survives
    # relaunching Arch84 but not a calculator restart, and may drift if
    # the counter pauses while the calculator sleeps.
    fmt = "%a %b %e %T %Y"
    at = None
    args = list(args)
    while args:
        a = args.pop(0)
        if a == "-s":
            if len(args) == 1:
                args = args[0].split(" ")
            st = parse_stamp(args)
            now = mono_s()
            if st is None:
                sh.err("date: invalid date, use -s 'YYYY-MM-DD HH:MM[:SS]'")
                return 1
            if now is None:
                sh.err("date: no clock available")
                return 1
            try:
                sh.vfs.write(CLOCK_FILE, str(st[0]) + " " + str(st[1]) + " " + str(now) + "\n")
                sh.vfs.clk = (st[0] - 18262) * 86400 + st[1] - now
            except VFSError as e:
                sh.err("date: cannot save clock: " + str(e))
                return 1
            args = []
        elif a[:1] == "+":
            fmt = a[1:]
        elif a == "-u":
            pass
        elif a[:2] == "-I":
            if a[2:] not in ("", "date", "hours", "minutes", "seconds"):
                sh.err("date: invalid argument '" + a[2:] + "' for '-I'")
                return 1
            fmt = "%F" + {"h": "T%H+00:00", "m": "T%R+00:00", "s": "T%T+00:00"}.get(a[2:3], "")
        elif a[:2] in ("-d", "-r") and (a[2:] or args) or a[:7] == "--date=":
            v = a[7:] if a[1] == "-" else a[2:] or args.pop(0)
            if a[1] == "r":
                node = sh.vfs.get(sh.resolve(v))
                if node is None or not node.t:
                    sh.err("date: " + v + ": " + ("No such file or directory" if node is None else "no date, there was no clock then"))
                    return 1
                v = node.t
                at = v // 1440 + 18262, v % 1440 * 60      # (kept in minutes, from 2020 on)
            else:
                at = when(sh, v)
                if at is None:
                    sh.err("date: invalid date '" + v + "'")
                    return 1
        else:
            sh.err("usage: date [-s 'YYYY-MM-DD HH:MM[:SS]'] [-d DATE | -r FILE] [-I] [+FORMAT]")
            return 1
    if at is None:
        days, secs, why = clock_now(sh)
        at = why or (days, secs)
    if isinstance(at, str):
        sh.err("date: " + at)
        return 1
    sh.out(form(fmt, at[0], at[1]) + "\n")


def down(sh, args, kind):
    if args:
        if args[0] == "--help":
            sh.out("usage: " + kind + "\n")
            return 0
        sh.err(kind + ": unknown argument: " + args[0])
        return 1
    if not sh.shutdown(kind):
        return 1


def cmd_reboot(sh, args):
    return down(sh, args, "reboot")


def cmd_poweroff(sh, args):
    return down(sh, args, "poweroff")


COMMANDS.update({
    "date": cmd_date, "reboot": cmd_reboot, "poweroff": cmd_poweroff,
})
