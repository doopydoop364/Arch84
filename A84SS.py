# A84SS: ssh (Arch84 module, lazily loaded). The connection, its keys and both questions (is this the right server, the password) are C
# (native/netmod/remote.c, ssh.c; arch84_keys.c): this opens the TCP connection, says what to run, and prints what comes back.
import time
from A84FS import VFSError, ms_since, now_ms
from A84CD import COMMANDS
import A84NT
from A84NT import NetError
from A84NS import CANCEL

NET_SSH, NET_SHUT = 18, -5
SSH_BEGIN, SSH_TURN, SSH_ASK, SSH_WAYS, SSH_RUN, SSH_READ, SSH_WRITE, SSH_EOF, SSH_EXIT, SSH_FORGET, SSH_MINE = range(11)
ASKS, READY, IN, RUNS, DONE, OVER = 3, 5, 7, 9, 10, 11
WHY = ("", "that is no ssh server", "the server has none of our ways to encrypt (chacha20-poly1305, ed25519, curve25519)", "a signature or a sum is wrong: somebody may be changing the messages",
       "the server breaks the rules of ssh", "the server sent a message that is too long", "the server ended the connection", "Host key verification failed.",
       "THE KEY OF THIS SERVER HAS CHANGED. Somebody may be in between, or it was set up anew (then: ssh-keygen -R HOST). Not connected.", "the server does not start that")


def door(what, more=b"\0\0\0"):
    return time.net(NET_SSH, bytearray(bytes((what,)) + more))


def text(sh, b, end, bad):
    # prints the whole lines of b (end: all of it) -> what is left
    k = len(b) if end else b.rfind(b"\n") + 1
    if not k and len(b) > 2000:
        k = len(A84NT.utf8_split(b)[0])
    if k:
        try:
            s = b[:k].decode()
        except (ValueError, UnicodeError):
            raise NetError("not text (binary data)")
        if bad:
            sh.err(s[:-1] if s[-1:] == "\n" else s)
        else:
            sh.out(s)
    return b[k:]


def ask(sh, net, word=0):
    # word: the password, also if there is a key. -> 1: yes, 2: the key signs, 3: it must not; else no
    if hasattr(sh.term, "job"):
        raise NetError("not in the background: it asks something")
    sh.flush_out()
    t0 = now_ms()
    while ms_since(t0) < 400:           # the bridge hears that we have it all: else it says it again, with a key press each time, into what is typed
        net.turn()
    r = door(SSH_ASK, bytes((word, 0, 0)))
    A84NT.give_back(sh.term)            # (C has drawn over the text)
    return r


def talk(sh, net, user, command, b, live, word):
    # b: what the command gets to read -> the number it ended with
    tries = gave = 0            # gave: how many times it will have said no if this password is wrong
    t0 = now_ms()
    left = [b"", b""]
    buf = bytearray(1100)
    fresh = ended = False
    while True:
        net.turn()
        s = door(SSH_TURN)
        why = s >> 8
        s &= 255
        if s == RUNS and live:
            return Live(sh, net).run()
        if s in (RUNS, DONE):
            buf[0] = SSH_READ
            n = time.net(NET_SSH, buf)
            if n > 0:
                i = n >> 16
                left[i] = text(sh, left[i] + bytes(buf[:n & 65535]), False, i)
                fresh = True
                continue
            if fresh:                   # (on the screen when nothing more is coming just now)
                sh.flush_out()
                sh.term.busy()
                fresh = False
        if s >= DONE:
            for i in 0, 1:
                text(sh, left[i], True, i)
            if s == OVER:
                raise NetError(WHY[why])
            s = door(SSH_EXIT)
            return s if s >= 0 else 255
        if s == RUNS:
            if b:
                n = door(SSH_WRITE, b"\0\0\0" + b[:1000])
                b = b[max(n, 0):]
            elif not ended:
                ended = door(SSH_EOF) == 1
        elif s == ASKS:
            ask(sh, net)                     # (a no: the next turn says so)
            t0 = now_ms()
        elif s == READY:
            ways = door(SSH_WAYS)
            if gave and ways >> 4 >= gave:      # (a server may ask more than one thing: only a no counts)
                tries += 1
                gave = 0
                if tries < 3 and ways & 10:
                    sh.err("Permission denied, please try again.")
            r = NET_SHUT if tries == 3 else ask(sh, net, word)
            if r == NET_SHUT:
                raise NetError(user + ": Permission denied")
            if r < 1:
                raise NetError("no password")
            if r == 1:
                gave = (ways >> 4) + 1
            t0 = now_ms()
        elif s == IN:
            if live:
                door(SSH_RUN, bytes((sh.term.cols, sh.term.rows - 1, 0, 0)))
            elif not door(SSH_RUN, b"\0\0\0" + command + b"\0") and ms_since(t0) > 5000:
                raise NetError("the command is too long")
        elif ms_since(t0) > 30000:
            raise NetError("no answer")


class Live:
    # a shell over there, a line at a time: the keyboard of the terminal, which carries the network on while it waits for a key
    def __init__(self, sh, net):
        self.sh, self.net, self.ti = sh, net, sh.term.ti
        self.q = []             # pressed while the network had its turn
        self.raw = b""          # came, not shown yet
        self.inside = self.typing = self.stop = self.ended = self.new = False
        self.buf = bytearray(1100)
        self.ed = None

    def __getattr__(self, name):
        return getattr(self.ti, name)

    def get_key(self, wait):
        if self.inside:                 # Net.turn asks: there CLEAR would end it all
            k = self.ti.get_key(0)
            if k == CANCEL and not self.typing:
                self.stop = True
            elif k and k != 32:
                self.q.append(k)
            return 0
        if self.q:                      # (one for each question: all at once would look like a key that is held)
            return self.q.pop(0) if wait else 0
        t0 = now_ms()
        while wait:
            if ms_since(t0) > 900000:           # (the network keeps the calculator from switching itself off)
                raise NetError("nobody here for 15 minutes: disconnected")
            k = self.ti.get_key(0)
            if k and k != 32:
                return k
            if self.pump() or self.ended:       # out of readline, the line stays in the editor
                self.ed.done = self.again = True
                return 32
            if self.q:
                return self.q.pop(0)
        return self.ti.get_key(0)

    def pump(self):
        # the network once around -> has something come?
        self.inside = True
        try:
            self.net.turn()
        finally:
            self.inside = False
        s = door(SSH_TURN)
        self.buf[0] = SSH_READ
        n = time.net(NET_SSH, self.buf) if s & 255 in (RUNS, DONE) else 0
        if n > 0:
            self.raw += bytes(self.buf[:n & 65535])
            self.new = True
            return True
        if s & 255 == OVER:
            raise NetError(WHY[s >> 8])
        self.ended = s & 255 == DONE
        return False

    def send(self, b):
        t0 = now_ms()
        while b and not self.ended:
            n = max(door(SSH_WRITE, b"\0\0\0" + b[:500]), 0)
            b = b[n:]
            if n:
                t0 = now_ms()
            elif self.stop or ms_since(t0) > 30000:
                raise NetError("it takes no more input")
            self.pump()

    def show(self, line, said):
        # line: what stood there without an end; said: what was typed, until its echo has come -> both, as they are now
        good, self.raw = A84NT.utf8_split(self.raw)
        try:
            s = good.decode()
        except (ValueError, UnicodeError):
            s = "".join([chr(c) if c < 128 else "?" for c in good])
        rows = (line + s.replace("\x07", "").replace("\r\n", "\n")).split("\n")
        for i in range(len(rows)):
            r = rows[i]
            last = i == len(rows) - 1
            if not last and said is not None:
                echo = said[-6:] in r or "\r" in r if said else not r.strip()     # (a shell that shifts a long line draws it several times)
                said = None
                if echo:
                    continue                            # (it is on the screen already)
            if not last:
                self.sh.term.echo(r[r.rfind("\r") + 1:])
        return r, said

    def run(self):
        term = self.sh.term
        term.ti = self
        # readline would empty the whole screen, also our last frame at the bottom: the bridge then takes nobody to be here, and what comes from there waits
        wipe = term.reset
        term.reset = lambda: wipe() if getattr(term, "stale", False) else None
        line, said, stops = "", None, 0
        old = []
        t0 = now_ms()
        fresh = True
        try:
            while True:
                self.pump()
                if self.new:            # (it may have come while somebody typed)
                    self.new = False
                    line, said = self.show(line, said)
                    t0 = now_ms()
                    stops = 0
                    fresh = True
                    continue
                if fresh:
                    term.busy()
                    fresh = False
                if self.ended:
                    if line:
                        term.echo(line)
                    s = door(SSH_EXIT)
                    return s if s >= 0 else 255
                if self.stop:
                    self.stop = False
                    stops += 1
                    if stops > 2 or term.power():
                        raise NetError("cancelled")
                    self.send(b"\3")
                if ms_since(t0) < (300 if line and said is None else 1200):
                    continue
                line = line[line.rfind("\r") + 1:]
                if not self.ed:
                    from A84LE import LineEditor
                    if "assword" in line or "assphrase" in line:
                        from A84LO import Hidden as LineEditor
                    self.ed = LineEditor(old, None)
                    self.ed.more = True
                ed = self.ed
                self.again = False
                self.typing = True
                try:
                    typed = term.readline(line, ed)
                except EOFError:
                    ed.cancel = True
                self.typing = False
                if self.again:
                    ed.done = False
                    t0 = now_ms()
                    fresh = True
                    continue
                self.ed = None
                if ed.cancel:
                    self.stop = True            # CLEAR on an empty line: Ctrl + C
                    continue
                hidden = getattr(ed, "word", "")
                term.echo(line if hidden else line + typed)
                line = ""
                if typed == "~.":
                    raise NetError("disconnected")
                if typed:
                    old.append(typed)
                said = typed
                self.send((hidden or typed).encode() + b"\n")
                t0 = now_ms()
                fresh = True
        finally:
            term.ti = self.ti
            del term.reset


def public(sh, make):
    # the line for authorized_keys (or GitHub); make: a new key first
    if not hasattr(time, "net"):
        raise NetError("only Arch84 in flash has a network of its own")
    if make and hasattr(sh.term, "job"):
        raise NetError("not in the background: it may ask something")
    A84NT.free(sh)
    sh.flush_out()
    b = bytearray(36)
    b[0], b[1] = SSH_MINE, make
    try:
        r = time.net(NET_SSH, b)
    except OSError:
        raise NetError("this Arch84 came without the network part")
    finally:
        time.net()
        if make:
            A84NT.give_back(sh.term)
    if r:
        raise NetError("the old key stays" if r == NET_SHUT else "the key cannot be saved" if make else "there is no key yet: ssh-keygen")
    b = b"\0\0\0\x0bssh-ed25519\0\0\0 " + bytes(b[4:])
    s = ""
    for i in range(0, 51, 3):
        n = b[i] << 16 | b[i + 1] << 8 | b[i + 2]
        for k in 18, 12, 6, 0:
            s += "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"[n >> k & 63]
    return "ssh-ed25519 " + s + " " + sh.k.env.get("USER", "evo") + "@" + sh.k.hostname() + "\n"


def cmd_copy_id(sh, args):
    # ssh-copy-id [-p PORT] [USER@]HOST: the server learns our key; for this once with the password
    try:
        if len(args) not in (1, 3) or args[-1][:1] == "-":
            raise NetError("usage: ssh-copy-id [-p PORT] [USER@]HOST")
        line = public(sh, 0)
    except NetError as e:
        sh.err("ssh-copy-id: " + str(e))
        return 1
    r = cmd_ssh(sh, args + ["umask 077; mkdir -p .ssh && cat >> .ssh/authorized_keys"], line.encode())
    if not r:
        sh.out("The server knows the key now\n")
    return r


def cmd_ssh(sh, args, give=None):
    # give: for ssh-copy-id: what the command reads, and the password signs in
    # ssh [-p PORT] [-l USER] [USER@]HOST [COMMAND]
    user, port, i = sh.k.env.get("USER", "evo"), "22", 0
    while args[i:i + 1] in (["-p"], ["-l"], ["-T"]):
        if args[i] == "-p":
            port = "".join(args[i + 1:i + 2])
        elif args[i] == "-l":
            user = "".join(args[i + 1:i + 2])
        i += 1 if args[i] == "-T" else 2
    host = "".join(args[i:i + 1])
    command = " ".join(args[i + 1:]).encode()
    if "@" in host:
        k = host.rfind("@")
        user, host = host[:k], host[k + 1:]
    if not host or host[0] == "-" or not user or not port.isdigit() or not 0 < int(port) < 65536:
        sh.err("ssh: usage: ssh [-p PORT] [-l USER] [USER@]HOST [COMMAND]")
        return 255
    from A84CD import ends
    b = "".join([a + e for a, e in ends(sh, "-")]).encode() if sh.stdin is not None else b""
    if give:
        b = give
    live = not command and sh.stdin is None             # (a pipe without a command: it is the shell that reads it)
    if live and (hasattr(sh.term, "job") or sh._sink is not None):
        sh.err("ssh: a shell needs the screen and the keys: ssh HOST COMMAND")
        return 255
    try:
        import A84IP
        host = host.lower()
        port = int(port)
        net = A84IP.Net(sh)
        try:
            net.connect()
            t = A84IP.Talk(net, net.find(host), port)
            try:
                if door(SSH_BEGIN, bytes((t.i, port >> 8, port & 255)) + host.encode() + b"\0" + user.encode() + b"\0"):
                    raise NetError("not a name for a server or a user")
                return talk(sh, net, user, command, b, live, 1 if give else 0)
            finally:
                t.close()
        finally:
            net.close()
    except NetError as e:
        sh.err("ssh: " + str(e))
        return 255
    finally:
        A84NT.drop("A84IP")


def cmd_keygen(sh, args):
    # ssh-keygen: a key of our own; -y: its public half again
    if not args or args == ["-t", "ed25519"] or args == ["-y"]:
        try:
            line = public(sh, 0 if args == ["-y"] else 1)
            sh.out(line)
            if args != ["-y"]:
                d = sh.k.env["HOME"] + "/.ssh"
                if not sh.vfs.isdir(d):
                    sh.vfs.mkdir(d)
                sh.vfs.write(d + "/id_ed25519.pub", line)
                sh.out("Give this line to the servers: ssh-copy-id USER@HOST\n")
                import A84QD
                if not A84QD.on(sh.k.storage):
                    sh.out("Your files are not encrypted: whoever has this calculator can sign in too. sudo cryptsetup encrypt\n")
            return 0
        except (NetError, VFSError) as e:
            sh.err("ssh-keygen: " + str(e))
            return 1
    # ssh-keygen -R HOST, or [HOST]:PORT as OpenSSH writes it: C asks first, or any program could make us forget a server
    host, port = "".join(args[1:]).lower(), "22"
    if host[:1] == "[" and "]:" in host:
        host, port = host[1:].split("]:", 1)
    if len(args) != 2 or args[0] != "-R" or not host or not port.isdigit() or not 0 < int(port) < 65536:
        sh.err("ssh-keygen: usage: ssh-keygen [-y] | -R HOST | -R [HOST]:PORT")
        return 1
    port = int(port)
    if hasattr(sh.term, "job"):
        sh.err("ssh-keygen: not in the background: it asks something")
        return 1
    try:
        if not hasattr(time, "net"):
            raise NetError("only Arch84 in flash has a network of its own")
        A84NT.free(sh)
        sh.flush_out()
        try:
            r = door(SSH_FORGET, bytes((0, port >> 8, port & 255)) + host.encode() + b"\0")
        except OSError:
            raise NetError("this Arch84 came without the network part")
        finally:
            time.net()
            A84NT.give_back(sh.term)
        if r:
            raise NetError("not forgotten" if r == NET_SHUT else host + " is not known")
        sh.out(host + ": forgotten\n")
    except NetError as e:
        sh.err("ssh-keygen: " + str(e))
        return 1


COMMANDS.update({"ssh": cmd_ssh, "ssh-keygen": cmd_keygen, "ssh-copy-id": cmd_copy_id})
