# A84LO: passwords: passwd, and the questions of the login, su and sudo (Arch84 module, lazily loaded). /etc/shadow has
# NAME:$pbkdf2-sha256$ROUNDS$SALT$HASH for those who have one; without that file nobody is asked. It keeps people out of
# Arch84, not out of the calculator: the files themselves are not encrypted.
import time
from A84CD import COMMANDS
from A84FS import VFSError, ms_since, now_ms
from A84LE import LineEditor
from A84PF import rand
from A84US import PASSWD, apply, me, table, wheel, write

SHADOW = "/etc/shadow"


class Hidden(LineEditor):
    # the terminal draws .buf, so that stays empty
    word = ""

    def feed(self, act):
        if len(act) == 1:
            self.word += act
        elif act in ("bs", "del"):
            self.word = self.word[:-1]
        elif act == "clear" and self.word:
            self.word = ""
        else:
            LineEditor.feed(self, act)


def ask(sh, prompt):
    # -> what was typed, or None (CLEAR on an empty line)
    sh.flush_out()
    ed = Hidden([], None)
    ed.more = True
    try:
        line = sh.term.readline(prompt, ed)
    except EOFError:
        return None
    if ed.cancel:
        return None
    sh.term.echo(prompt)
    sh.term.busy()
    return ed.word or line


def shadow(sh):
    v = sh.vfs
    out = {}
    if v.isfile(SHADOW):
        uid = v.uid
        v.uid = 0                       # (only root may read it: those who ask here may not)
        try:
            for ln in v.lines(SHADOW):
                f = ln.split(":")
                if len(f) > 1 and f[1]:
                    out[f[0]] = f[1]
        finally:
            v.uid = uid
    return out


def secret(word, salt, rounds):
    return "".join(["%02x" % c for c in time.kdf(word.encode(), salt.encode(), rounds)])


def new(word):
    # as many rounds as take a third of a second: whoever has a copy of the file needs that long for each guess
    salt = "".join(["%02x" % c for c in rand(12)])
    t = now_ms()
    secret(word, salt, 500)
    n = min(max(500 * 330 // max(ms_since(t), 1), 1000), 50000)
    return "$pbkdf2-sha256$" + str(n) + "$" + salt + "$" + secret(word, salt, n)


def right(word, entry):
    f = entry.split("$")
    try:
        return len(f) == 5 and f[1] == "pbkdf2-sha256" and secret(word, f[3], int(f[2])) == f[4]
    except ValueError:                  # (too long, or somebody edited the file)
        return False


def able():
    return hasattr(time, "kdf")


def check(sh, name, prompt, tries, sorry):
    # asks for the password of `name` -> whether it was right
    entry = shadow(sh).get(name)
    for i in range(tries):
        word = ask(sh, prompt)
        if word is None:
            return False
        if entry and right(word, entry):
            return True
        if i < tries - 1:
            sh.err(sorry)
            sh.flush_out()
    return False


def su(sh, name):
    # may the one who asks become `name`? An account without a password is locked, as in Arch
    if not sh.vfs.uid or not able() or not shadow(sh):
        return True
    if check(sh, name, "Password: ", 1, ""):
        return True
    sh.err("su: Authentication failure")
    return False


def sudo(sh):
    # their own password, once in 5 minutes
    name = me(sh)
    k = sh.k
    if not sh.vfs.uid or not able() or name not in shadow(sh):
        return True
    was = getattr(k, "sudo_ok", None)
    if was and was[0] == name and ms_since(was[1]) < 300000:
        return True
    if not check(sh, name, "[sudo] password for " + name + ": ", 3, "Sorry, try again."):
        sh.err("sudo: a password is required")
        return False
    k.sudo_ok = name, now_ms()
    return True


def login(sh):
    # at the start, before any file of the user runs: again and again until it is right
    name = sh.k.env.get("USER", "evo")
    entry = shadow(sh).get(name)
    if not entry:
        return False
    if not able():
        sh.term.post("[ WARN ] No passwords without the flash build\n")
        return False
    if forgotten(sh, name):
        return bool(shadow(sh))
    sh.term.post(sh.k.hostname() + " login: " + name + "\n")
    off = getattr(sh.term, "power", None)
    while not check(sh, name, "Password: ", 1, ""):
        if off is not None and off():
            return True                 # (2nd + ON: the prompt runs poweroff, and nothing else)
        sh.term.post("Login incorrect\n")
    sh.k.sudo_ok = name, now_ms()       # (just asked; and what archinstall left to do runs with sudo)
    return True


def keep(sh, have):
    # {name: entry} -> /etc/shadow, and /etc/passwd beside it
    v = sh.vfs
    uid = v.uid
    v.uid = 0
    try:
        if have:
            v.write(SHADOW, "".join([n + ":" + have[n] + ":\n" for n in sorted(have)]))
            v.get(SHADOW).m = 0o600
        elif v.isfile(SHADOW):
            v.remove(SHADOW)
        write(sh, table(sh), wheel(sh))
    finally:
        v.uid = uid
    apply(sh)


def forgotten(sh, name):
    # the PC left a mark (native/mpflash/tools/forgot_password.py): whoever holds the calculator and the cable may take the password
    # away, as on a PC whose disk is not encrypted
    try:
        from ti_system import del_list, recall_list
        if int(recall_list("PWRST")[0]) != 84:
            return False
    except (ImportError, ValueError, RuntimeError, KeyError):
        return False
    have = shadow(sh)
    have.pop(name, None)
    keep(sh, have)
    sh.vfs.uid = 0
    if not sh.call(["sync"]):
        del_list("PWRST")
    sh.term.post("The password of " + name + " is gone, as the PC asked\n")
    return True


def cmd_passwd(sh, args):
    drop = args[:1] == ["-d"]
    if drop:
        args = args[1:]
    if len(args) > 1 or args and args[0][:1] == "-":
        sh.err("usage: passwd [-d] [USER]")
        return 2
    name = args[0] if args else me(sh)
    v = sh.vfs
    if not able():
        sh.err("passwd: only in the flash build of Arch84")
        return 1
    if name not in table(sh):
        sh.err("passwd: user '" + name + "' does not exist")
        return 1
    if v.uid and (drop or name != me(sh)):
        sh.err("passwd: Permission denied.")
        return 1
    have = shadow(sh)
    if drop:
        have.pop(name, None)
    else:
        sh.out("Changing password for " + name + ".\n")
        if v.uid and name in have and not check(sh, name, "Current password: ", 1, ""):
            sh.err("passwd: Authentication token manipulation error")
            return 10
        word = ask(sh, "New password: ")
        if not word:
            sh.err("No password has been supplied.")
            return 10
        if len(word.encode()) > 64:
            sh.err("passwd: at most 64 characters")
            return 10
        if ask(sh, "Retype new password: ") != word:
            sh.err("Sorry, passwords do not match.\npasswd: password unchanged")
            return 10
        have[name] = new(word)
    first = not v.isfile(PASSWD)
    try:
        keep(sh, have)
    except VFSError as e:
        sh.err("passwd: " + str(e))
        return 1
    sh.out("passwd: password updated successfully\n")
    if first and have:
        sh.out("Modes and owners count from now on: use sudo to change system files.\n")
    return 0


COMMANDS["passwd"] = cmd_passwd
