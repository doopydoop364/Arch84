# A84SS: ssh (Arch84 module, lazily loaded). The connection, its keys and both questions (is this the right server, the password) are C
# (native/netmod/remote.c, ssh.c; arch84_keys.c): this opens the TCP connection, says what to run, and prints what comes back.
import time
from A84FS import ms_since, now_ms
from A84CD import COMMANDS
import A84NT
from A84NT import NetError

NET_SSH, NET_SHUT = 18, -5
SSH_BEGIN, SSH_TURN, SSH_ASK, SSH_WAYS, SSH_RUN, SSH_READ, SSH_WRITE, SSH_EOF, SSH_EXIT, SSH_FORGET = range(10)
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


def ask(sh):
    if hasattr(sh.term, "job"):
        raise NetError("not in the background: it asks something")
    sh.flush_out()
    r = door(SSH_ASK)
    A84NT.give_back(sh.term)            # (C has drawn over the text)
    return r == 1


def talk(sh, net, user, command, b):
    # b: what the command gets to read -> the number it ended with
    tries = 0
    t0 = now_ms()
    left = [b"", b""]
    buf = bytearray(1100)
    fresh = ended = False
    while True:
        net.turn()
        s = door(SSH_TURN)
        why = s >> 8
        s &= 255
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
            ask(sh)                     # (a no: the next turn says so)
            t0 = now_ms()
        elif s == READY:
            if tries == 3 or tries and not door(SSH_WAYS) & 2:
                raise NetError(user + ": Permission denied")
            if tries:
                sh.err("Permission denied, please try again.")
            if not ask(sh):
                raise NetError("no password")
            tries += 1
            t0 = now_ms()
        elif s == IN:
            if not door(SSH_RUN, b"\0\0\0" + command + b"\0") and ms_since(t0) > 5000:
                raise NetError("the command is too long")
        elif ms_since(t0) > 30000:
            raise NetError("no answer")


def cmd_ssh(sh, args):
    # ssh [-p PORT] [-l USER] [USER@]HOST COMMAND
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
    if not host or host[0] == "-" or not user or not command or not port.isdigit() or not 0 < int(port) < 65536:
        sh.err("ssh: usage: ssh [-p PORT] [-l USER] [USER@]HOST COMMAND")
        return 255
    from A84CD import ends
    b = "".join([a + e for a, e in ends(sh, "-")]).encode() if sh.stdin is not None else b""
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
                return talk(sh, net, user, command, b)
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
    # ssh-keygen -R HOST, or [HOST]:PORT as OpenSSH writes it: C asks first, or any program could make us forget a server
    host, port = "".join(args[1:]).lower(), "22"
    if host[:1] == "[" and "]:" in host:
        host, port = host[1:].split("]:", 1)
    if len(args) != 2 or args[0] != "-R" or not host or not port.isdigit() or not 0 < int(port) < 65536:
        sh.err("ssh-keygen: usage: ssh-keygen -R HOST | -R [HOST]:PORT")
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


COMMANDS.update({"ssh": cmd_ssh, "ssh-keygen": cmd_keygen})
