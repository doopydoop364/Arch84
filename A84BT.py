# A84BT: what only a boot needs (Arch84 module): loading the filesystem, repairing system files, the
# startup files, login. Shell.run drops it afterwards; `fsck -r` loads it again.
from A84FS import DEFAULT_DIRS, HOME, StorageError, VERSION, VFS, VFSError, Node, same_start
from A84CZ import decode_stream

# the factory /etc/profile exports the defaults that /etc/environment now owns
LEGACY = ("export PATH=/usr/local/bin:/usr/bin:/bin", "export SHELL=/bin/ash")

PROFILE = ("# /etc/profile\n"
           "export PATH=/usr/local/bin:/usr/bin:/bin\n"
           "export SHELL=/bin/ash\n")
USER_PROFILE = "# ~/.profile\n"
ASHRC = "# ~/.ashrc\nalias ll='ls -a'\n"


def reset_default(self):
    self.root = Node(True)
    for d in DEFAULT_DIRS:
        self.mkdir(d)
    self.write("/etc/hostname", "arch84\n")
    self.write("/etc/version", VERSION + "\n")
    self.write("/etc/profile", PROFILE)
    self.write(HOME + "/.profile", USER_PROFILE)
    self.write(HOME + "/.ashrc", ASHRC)
    self.dirty = True


def need_bytes(msg):
    # " (needed N B)" from "...allocating N bytes", or ""
    i = msg.find("allocating ")
    if i < 0:
        return ""
    j = msg.find(" bytes", i)
    if j < 0:
        return ""
    return " (needed " + msg[i + 11:j] + " B)"


def boot(self):
    ok = "[  OK  ] "
    bad = "[FAILED] "
    got = None
    migrated = False
    self.pend("Loading filesystem")
    got, err = load_fs(self)
    if err is not None and "out of memory" in err:
        # a load can fail only because of garbage / fragmentation at this
        # moment: collect and try once more before turning saving off
        import gc
        self.vfs = None
        gc.collect()
        got, err = load_fs(self)
    if err is not None:
        self.sync_ok = False
        self.say(bad + err)
        self.say("[ WARN ] Saving off (sync -f)")
    elif got is None:
        self.say(ok + "Created new filesystem")
    else:
        self.say(ok + "Restored fs (" + str(self.vfs.count()) + " nodes)")
        if self.vfs.bad is not None:
            self.say("[ WARN ] Damaged: " + self.vfs.bad)
        migrated = got == 1
    if self.vfs is None:
        self.vfs = VFS()
        self.vfs.reset_default()
    self.vfs.proc = self.procfs
    self.vfs.store = self.storage       # where files kept in lists (A84BL) live
    if self.vfs.isfile("/etc/clock"):       # (date -s, ntpdate): day since 1970, second of the day, counter at that moment
        try:
            d, s, m = [int(x) for x in self.vfs.read("/etc/clock").split()]
            if same_start(m):
                self.vfs.clk = (d - 18262) * 86400 + s - m
        except (ValueError, TypeError):
            pass
    if self.vfs.ext:
        from A84BL import mark_saved
        mark_saved(self.vfs)            # the loaded tree is the saved one
    for d in ("/tmp", "/run"):          # empty after a start, as everywhere
        d = self.vfs.get(d)
        if d is not None and d.is_dir and d.children:
            d.children.clear()
            self.vfs.dirty = True
    if migrated and self.sync_ok:
        self.say("[ FIX  ] Upgrading filesystem to v2")
    self.pend("Checking system files")
    n = fix_system_files(self)
    if n:
        self.say("[ FIX  ] Repaired " + str(n) + " system files")
    else:
        self.say(ok + "Checked system files")
    self.pend("Mounting VFS root")
    if self.vfs.isdir("/") and self.vfs.isdir(HOME):
        self.say(ok + "Mounted VFS root")
    else:
        self.say(bad + "Mounted VFS root: no /home/evo")
    self.pend("Loading history")
    load_history(self)
    self.say(ok + "Loaded history (" + str(len(self.history)) + ")")
    if migrated and self.sync_ok:
        self.vfs.dirty = True       # the next sync (or exit) writes v2


def load_fs(self):
    # -> (storage version or None, error text or None); sets self.vfs
    try:
        got = self.storage.read()
    except StorageError as e:
        return None, "Load fs: " + str(e)
    except MemoryError:
        return None, "Load fs: out of memory"
    if got is None:
        return None, None
    try:
        if got[0] == 1:
            try:
                from A84V1 import decode_fs     # old text format: rare, so not resident
            except MemoryError:
                import sys
                sys.modules.pop("A84V1", None)
                raise
            self.vfs = decode_fs(b"".join(got[1]).decode())
        else:
            self.vfs = decode_stream(got[1], self.storage)
    except (ValueError, StorageError, MemoryError) as e:
        if "MemoryError" in repr(e) or isinstance(e, MemoryError):
            return None, "Load fs: out of memory" + need_bytes(repr(e))
        return None, "Corrupt fs: " + str(e)
    return got[0], None


def fix_system_files(self):
    # recreate missing system dirs/files; returns how many were repaired
    v = self.vfs
    n = 0
    for d in DEFAULT_DIRS:
        if not v.exists(d):
            v.mkdir(d)
            n += 1
    if not v.isfile("/etc/hostname"):
        v.write("/etc/hostname", "arch84\n")
        n += 1
    if not v.isfile("/etc/profile"):
        v.write("/etc/profile", PROFILE)
        n += 1
    if not v.isfile("/etc/version") or v.read("/etc/version") != VERSION + "\n":
        v.write("/etc/version", VERSION + "\n")
    return n


def load_history(self):
    from A84KN import HISTORY
    hf = self.hist_file()
    lines = ()
    if self.vfs.isfile(hf):                 # ($HISTFILE, or an older version was used last)
        lines = self.vfs.read(hf).split("\n")
        self.hist_new = hf == HISTORY
    elif hf == HISTORY and hasattr(self.storage, "_recall"):
        lines = stored_lines(self.storage)
    for line in lines:
        if line != "":
            self.history.append(line)
    self.history = self.history[-self.hist_max():]


def stored_lines(st):
    # what A84KN.store_lines wrote
    from A84KN import hist_name
    from A84ST import unpack5
    text = ""
    n = None
    for i in range(10):
        e = st._recall(hist_name(st, i))
        if e is None or len(e) < 4 or int(e[0]) != 8485 or n is not None and int(e[1]) != n:
            break
        n = int(e[1])
        try:
            text += str(unpack5(e, 3)[:int(e[2])], "utf8")
        except (StorageError, ValueError):
            break                           # a damaged one: the lines before it are fine
    return text.split("\n")


def load_environment(self):
    from A84PE import isname            # (not loaded yet when this module is)
    # /etc/environment: NAME=value lines replace the built-in defaults
    # (USER, HOME, PATH, SHELL, HISTSIZE, HISTFILE, HOSTNAME ...)
    path = "/etc/environment"
    if starter():
        self.k.env.update({"USER": "root", "HOME": "/root", "HOSTNAME": "archiso"})      # the starter, like the USB stick of Arch
        if not self.vfs.exists("/root"):
            self.vfs.mkdir("/root")
        return 0
    if not self.vfs.isfile(path):
        return 0
    n = 0
    for line in self.vfs.lines(path):
        line = line.strip()
        i = line.find("=")
        if i < 1 or line[0] == "#":
            continue
        name = line[:i].strip()
        ok = not ("0" <= name[0] <= "9")
        for c in name:
            if not isname(c):
                ok = False
        if ok:
            text = line[i + 1:].strip()
            if len(text) > 1 and text[0] == text[-1] and text[0] in "\"'":
                text = text[1:-1]
            self.k.env[name] = text
            n += 1
    return n


def starter():
    # is this the starter, which has little more than archinstall?
    import A84FS
    return " archiso " in A84FS.LEFT


def run_startup(self, hello=None):
    # the enabled services (as root), the greeting (hello), then as the user /etc/profile, ~/.profile, ~/.ashrc: one command per line.
    # exit/reboot/poweroff are refused here so a bad file cannot lock
    # the user out (there is no editor on the device yet).
    t = self.term
    load_environment(self)
    if self.vfs.isfile("/etc/theme"):
        from A84TH import current, use
        use(current(self.vfs))
    self.k.who = self.k.env["USER"]
    uid = 0
    if self.vfs.isfile("/etc/passwd"):          # (A84US)
        for line in self.vfs.lines("/etc/passwd"):
            f = line.split(":")
            if f[0] == self.k.env["USER"] and len(f) > 2 and f[2].isdigit():
                uid = int(f[2])
    wants = "/etc/systemd/system/multi-user.target.wants"
    if self.vfs.isdir(wants) and self.vfs.listdir(wants):
        from A84CD import unload
        try:
            from A84SY import boot
            boot(self)
            boot = None
        except (MemoryError, ImportError, VFSError) as e:
            t.post("[ WARN ] Services: " + (str(e) or "out of memory") + "\n")
        except KeyboardInterrupt:
            self.stopped()
        unload("systemctl", "A84SY", "A84JR")
    self.vfs.uid = uid
    if hello:
        hello(self)
    home = self.k.env.get("HOME", HOME)
    for path in ("/etc/profile", home + "/.profile", home + "/.ashrc"):
        if not self.vfs.isfile(path):
            continue
        try:
            errs = self.feed(x for x in self.vfs.lines(path) if x.strip() not in LEGACY)
        except KeyboardInterrupt:
            self.stopped()
            errs = 1
        self._jump = ""
        self.status = 0
        if errs:
            self.out("[ WARN ] " + path + ": " + str(errs) + " errors\n")
            self.flush_out()


def hello(self, asked):
    # the last lines of the start, and the greeting
    t = self.term
    t.post("[  OK  ] Reached target Shell\n")
    if not asked:
        t.post(self.k.hostname() + " login: " + self.k.env["USER"] + " (auto)\n")
    self.k.stop_spin()                  # (else the first long write says so again)


def greet(self):
    # the login greeting (A84NF, "neofetch"); ~/.hushlogin turns it off. Never fatal:
    # a greeting that cannot load (low memory) is simply not shown.
    try:
        if self.vfs.isfile(self.k.env.get("HOME", HOME) + "/.hushlogin"):
            return
        from A84CD import load_command
        fn = load_command("neofetch")
        if fn is not None:
            fn(self, [])
            self.flush_out()
    except Exception:
        pass


def idle(self):
    # after how many minutes without a key it ends by itself (arch84_gfx.c, no_key): as systemd-logind's IdleActionSec, 0 is never
    for l in self.vfs.lines("/etc/systemd/logind.conf"):
        if l.strip().startswith("IdleActionSec="):
            n = l.split("=", 1)[1].strip()
            try:
                self.term.power(int(n[:-3] if n.endswith("min") else n))
            except ValueError:
                self.term.post("[ WARN ] logind.conf: IdleActionSec=5min, for example\n")


def login(self):
    # from the loaded system to the first prompt. -> a line to run there: archinstall leaves a script for the first start
    t = self.term
    self.k.spin("Startup (hold CLEAR to skip)")
    skipped = t.safe_key(self.k.tick)
    asked = False
    if self.vfs.isfile("/etc/systemd/logind.conf") and hasattr(t, "power"):
        idle(self)
    if self.vfs.isfile("/etc/shadow") and not starter():        # (the starter asks nobody)
        load_environment(self)
        self.k.who = self.k.env["USER"]
        from A84LO import login as pam
        asked = pam(self)
        pam = None
    if skipped:
        t.post("[ WARN ] Startup files skipped\n")
        if asked:
            from A84US import apply
            apply(self)
        hello(self, asked)
    else:
        self.startup(lambda sh: (hello(sh, asked), greet(sh)))
        if self.cwd == HOME:
            self.cwd = self.k.env.get("HOME", HOME)
    if not self.vfs.isdir(self.cwd):
        self.cwd = "/"
        t.write("[FAILED] Shell: bad cwd, using /\n")
    if not skipped and self.vfs.isfile("/etc/archinstall"):
        return ". /etc/archinstall"
    return ""
