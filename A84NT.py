# A84NT: the network library (Arch84 module, lazily loaded). The calculator has no network; a
# program on the computer (tools/a84bridge.py) does the work. See docs/NETWORK.md.
#
# Why not lists: any variable transfer over USB closes the running Python app (measured), so the
# channels are the two that do not interrupt it:
#   calculator -> PC   the request is DRAWN on screen as rows of characters (ALPHA, 5 bits each);
#                      the bridge reads them from screenshots.
#   PC -> calculator   the answer is TYPED: the bridge injects key presses; 32 harmless keys
#                      carry 5 bits each (measured: 300 of 300 keys, in order, 40-70 keys/s).
# Both directions carry the same frame: A8 type seq(3) len(2) payload checksum(4), as symbols.
# A DATA frame holds one chunk of the answer (LZSS-compressed when that is smaller) and a
# FIN frame (total chunks, round number) ends the answer; the calculator draws a STATUS frame
# (chunks it has, done flag, the same round number) and the bridge resends from the first missing one.
# Short cut: a DATA frame with flag 64 is the last one, the calculator clears the screen and needs no FIN.
from A84FS import TI, ms_since, now_ms
from A84CD import BUSY, HELD, NOTES, UNSIGNED
from A84NS import (ALPHA, KEYS, CANCEL, MAGIC, T_REQ, T_FAST, T_STATUS, T_DATA, T_FIN, SYNC, ROWS, COLS, MAXFRAME,
                   MAXPAYLOAD, MAXCHUNK, MAXSYM, OP_PING, OP_TIME, OP_GET, OP_ECHO, OP_STAT, OP_UPDATE, OP_UNINSTALL, OP_HTTP, OP_WEB, MAXFASTREQ, MAXDENSE, STATUS, NetError, NoNet,
                   to_symbols, from_symbols, checksum, build, parse, frame_symbols, frame_rows, utf8_split, show,
                   resync, reframe)


HISTORY = 1000      # bytes; a download asks for chunks that refer to it with "+" at the end of the URL ("#+")


def new_seq(salt=0):
    t = now_ms()
    if t is None:
        t = 0
    # above 16000001 (older versions stay below): the last chunk may say that it is the last (flag 64)
    return (t // 3 + salt * 7919) % 777000 + 16000002


_n = [0]


def drop(name):
    # on the calculator a module that is only needed for a moment leaves again (desktop Python keeps it)
    import sys
    if getattr(sys.implementation, "name", "") != "cpython":
        sys.modules.pop(name, None)


def fast():
    # Arch84 in flash can look into the USB messages themselves
    return hasattr(TI, "usb_frame")


def buffers():
    if fast():
        import A84NU
        return A84NU.buffers()
    # the symbols of one frame; the last HISTORY bytes of the answer (a compressed chunk may refer to them) and the new ones
    return bytearray(MAXSYM), bytearray(HISTORY + 300)


def wait_for_answer(sh, seq, sink, banner, wait, idle, bufs=None):
    # Reads the key presses of the answer; calls sink(chunk bytes) for each chunk in order. Returns
    # when the FIN frame arrives and every chunk is in. The request frame is on screen.
    # The loop below allocates nothing per key (a garbage collection pause would miss presses).
    import gc
    term = sh.term
    getkey = term.ti.get_key
    sym = {}
    for i in range(32):
        sym[KEYS[i]] = i
    fb, past = bufs or buffers()
    n = -1                      # symbols in fb, -1: not inside a frame
    pos = 0                     # SYNC symbols matched so far
    need = 0
    expect = 0
    told = 0
    bad = False                 # a damaged frame came in
    last = 0
    gc.collect()
    t_key = now_ms()            # the last symbol key: silence for `idle` (or `wait` before the first key) is an error
    heard = False
    spin = 0
    while True:
        k = getkey(0)
        if k == 0:
            last = 0
            spin += 1
            if spin >= 40:
                spin = 0
                d = ms_since(t_key)
                if d is not None and d > (idle if heard else wait) * 1000:
                    raise NetError("the answer stalled" if heard else
                                   "no answer from the bridge: is arch84-bridge running on the computer?")
                if n >= 0 and ms_since(t_key) > 1500:
                    n = -1                  # a frame that stopped half way: wait for the next one
                    pos = 0
            continue
        if k == last:
            continue
        last = k
        if k == CANCEL:
            raise NetError("cancelled")
        s = sym.get(k)
        if s is None:
            continue
        t_key = now_ms()
        heard = True
        if n < 0:
            if s == SYNC[pos]:
                pos += 1
                if pos == 8:
                    n = 0
                    need = 0
                    pos = 0
            else:
                pos = 1 if s == 31 else 0
            continue
        fb[n] = s
        n += 1
        while n >= 0:
            if need == 0:
                if n < 12:
                    break
                hdr = from_symbols(fb[:12])
                ln = (hdr[5] << 8) | hdr[6]
                if hdr[0] != MAGIC or ln > MAXCHUNK:
                    n, need = reframe(fb, n)
                    bad = n < 0
                    continue
                need = ((11 + ln) * 8 + 4) // 5
            if n < need:
                break
            fr = parse(from_symbols(fb[:need]))
            if fr is None:
                n, need = reframe(fb, n)
                bad = n < 0
                continue
            left = n - need                 # symbols of the next frame that arrived behind this one
            if left > 0:
                tail = bytes(fb[need:n])
                fb[0:left] = tail
            n = -1
            pos = 0
            need = 0
            if fr[1] == seq:
                ft = fr[0]
                p = fr[2]
                if ft == T_DATA and len(p) >= 5 and ((p[0] << 8) | p[1]) > expect:
                    bad = True                      # one is missing
                elif ft == T_DATA and len(p) >= 5 and ((p[0] << 8) | p[1]) == expect:
                    ln = (p[3] << 8) | p[4]
                    try:
                        if ln > len(past) - HISTORY:
                            raise ValueError
                        if p[2] & 3:
                            from A84CZ import lz_decompress
                            lz_decompress(p, ln, 5, None, past, HISTORY)
                        else:
                            past[HISTORY:HISTORY + ln] = p[5:]
                    except ValueError:
                        ln = -1                         # not unpacked: the bridge sends it again
                    if ln >= 0:
                        if p[2] & 64:                   # everything is here: no FIN comes, the bridge looks for an empty screen
                            sh.term.reset()
                            give_back(sh.term)
                        sink(bytes(past[HISTORY:HISTORY + ln]))
                        expect += 1
                        for i in range(HISTORY):        # (a slice would need another 1 KB)
                            past[i] = past[i + ln]
                        if p[2] & 64:
                            return
                elif ft == T_FIN and len(p) >= 3:
                    total = (p[0] << 8) | p[1]
                    done = expect >= total
                    show(sh, T_STATUS, seq, bytes((expect >> 8, expect & 255, 1 if done else 0, p[2])), banner)
                    if done:
                        give_back(term)
                        return
            if left > 0:                    # the next frame may already have started behind this one
                j = resync(fb, left)
                if j >= 0:
                    rest = left - j
                    fb[0:rest] = bytes(fb[j:left])
                    n = rest
                    need = 0
        if bad:
            # say so at once (round 0), the bridge looks between chunks
            bad = False
            told = (told + 1) & 255
            show(sh, T_STATUS, seq, bytes((expect >> 8, expect & 255, 0, 0, told)), banner)


def give_back(term):
    # the screen, after a request: the next paint starts from a clean one
    term.stale = True
    term.prev = []


def hush(sh):
    # a request that failed: the bridge presses keys until it sees that its frame is gone. They must not end up in the
    # command line: wait until none came for a second
    give_back(sh.term)
    try:
        sh.term.post("")
    except MemoryError:
        pass
    getkey = sh.term.ti.get_key
    t0 = t = now_ms()
    while t is not None and ms_since(t) < 1000 and ms_since(t0) < 15000:
        if getkey(0):
            t = now_ms()


def receive(sh, seq, sink, banner, wait=40.0, idle=20.0, bufs=None, ask=b""):
    try:
        if fast():
            import A84NU
            try:
                A84NU.wait_for_answer(sh, seq, sink, wait, idle, bufs, ask)
            finally:
                A84NU.show(sh)
            return
        wait_for_answer(sh, seq, sink, banner, wait, idle, bufs)
    except BaseException:
        if fast():
            raise                   # (nothing was typed)
        hush(sh)                    # whatever went wrong (timeout, CLEAR, memory), give the screen back:
        raise                       # the bridge sees it and stops typing


def free(sh, what="net"):
    # wait until no other job uses it
    if what in BUSY:
        from time import sleep
        key = None if hasattr(sh.term, "job") else sh.term.ti.get_key
        while what in BUSY:
            sleep(0.01)
            if key and key(0) == CANCEL:            # (looking also takes the messages for the other one)
                raise NetError("cancelled")


def hold(sh):
    # what comes next asks more than once: a paired calculator keeps its connection until release(). -> False: somebody has done so already
    if HELD:
        return False
    HELD.append([sh.term, None])
    return True


def release():
    t = HELD.pop()[1]
    if t:
        t.close()
        t.net.close()


def request(sh, op, args, sink, wait=40.0, idle=20.0, label="network"):
    # sends one request and streams the answer through sink(bytes)
    held = HELD and HELD[0][0] is sh.term and HELD[0][1]
    can = None
    if not held:
        free(sh)
    if fast():
        import A84IP
        try:
            can = held or A84IP.paired()
            if held or can and (UNSIGNED[0] is None or ms_since(UNSIGNED[0]) > 300000):
                try:
                    return A84IP.ask(sh, op, args, sink, wait, idle)
                except A84IP.NotHere:
                    pass                # another computer, or an old bridge: as if there were no pairing
        finally:
            drop("A84IP")
    BUSY.append("net")
    try:
        ask(sh, op, args, sink, wait, idle, label)
    finally:
        BUSY.remove("net")
    if can is not None and (UNSIGNED[1] is None or ms_since(UNSIGNED[1]) > 3600000):
        # the first time, then once an hour, and only at the next prompt
        UNSIGNED[1] = now_ms()
        NOTES.append("This calculator and this computer are not paired: what they say to each other is not signed. Better: sudo net pair")


def ask(sh, op, args, sink, wait, idle, label):
    dense = fast() and len(args) + 1 > MAXFASTREQ
    if len(args) + 1 > (MAXDENSE if dense else MAXFASTREQ if fast() else MAXPAYLOAD):
        raise NetError("request too long")
    bufs = buffers()            # before the bridge is asked: without them its answer would be typed into the prompt
    _n[0] += 1
    seq = new_seq(_n[0])
    banner = "NET " + label[:18] + " CLEAR=quit"
    if fast():
        import A84NU
        A84NU.show(sh, T_FAST, seq, bytes((op,)) + args)
    else:
        show(sh, T_REQ, seq, bytes((op,)) + args, banner)
    receive(sh, seq, sink, banner, wait, idle, bufs, bytes((op,)) + args)


def call(sh, op, args=b"", wait=40.0):
    # small answers: -> (status, data bytes)
    out = bytearray()
    request(sh, op, args, out.extend, wait, label="request")
    if len(out) == 0:
        raise NetError("empty answer")
    return out[0], bytes(out[1:])


def explain(status, data):
    s = STATUS[status] if status < len(STATUS) else "error " + str(status)
    try:
        d = data.decode()
    except (ValueError, UnicodeError):
        d = ""
    if d != "":
        s += ": " + d
    return s


def fetch_text(sh, url, sink, limit=300000, label="download", wait=40.0):
    # downloads url, calling sink(text) for each piece; -> characters received
    state = [None, b"", 0]      # status, carry, total

    def on_chunk(raw):
        if state[0] is None:
            state[0] = raw[0]
            raw = raw[1:]
            if state[0] != 0:
                state[1] = bytes(raw)
                return
        elif state[0] != 0:
            state[1] = state[1] + bytes(raw)
            return
        data = state[1] + bytes(raw)
        state[2] += len(raw)
        if state[2] > limit:
            raise NetError("too big (limit " + str(limit) + " bytes)")
        done, rest = utf8_split(data)
        state[1] = rest
        if len(done):
            try:
                sink(done.decode())
            except (ValueError, UnicodeError):
                raise NetError("not text (binary data)")
    request(sh, OP_GET, (url + ("+" if "#" in url else "#+")).encode(), on_chunk, wait, label=label)
    if state[0] is None:
        raise NetError("empty answer")
    if state[0] != 0:
        raise NetError(explain(state[0], state[1]))
    if state[1]:
        raise NetError("not text (cut-off character)")
    return state[2]


def fetch_file(sh, url, path, limit=300000, label="download", wait=40.0, writer=None):
    # downloads url into the file `path` (replaced); -> bytes. writer: an A84BM.BlobWriter, which puts the text
    # into lists as it arrives (loaded by the caller: loading takes seconds, and the bridge does not wait)
    from A84FS import VFSError
    sh.vfs.write(path, "")

    def sink(text):
        sh.vfs.append(path, text)
    try:
        n = fetch_text(sh, url, writer.feed if writer else sink, limit, label, wait)
        if writer and writer.n:
            sh.vfs.put(path, writer.finish())
            sh.vfs.ext = True
        return n
    except (NetError, VFSError, MemoryError):
        try:
            sh.vfs.remove(path)
        except VFSError:
            pass
        raise
