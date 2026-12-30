# A84NU: the answer of the network bridge, the fast way (Arch84 module, lazily loaded by A84NT). Only for Arch84 in flash:
# the computer puts a whole frame into one USB message and ti_system.usb_frame finds it in memory (docs/NETWORK.md). A chunk
# that is missing is asked for again: the calculator says in its STATUS how many it has.
# What the calculator says is drawn as dots, hardly brighter than black, in the 12 lines of pixels below the last row of text:
# 40 bytes to a line, highest bit first (tools/a84screen.py, read_strip). So the text stays on the screen meanwhile.
from A84FS import TI, ms_since, now_ms
from A84NS import CANCEL, T_DATA, T_FAST, T_FIN, T_STATUS, NetError, NoNet, build

HISTORY = 1000          # (as in A84NT)
MAXFAST = 1200          # bytes of the answer in one frame


TOP = 198               # of the strip, as td counts


def show(sh, ftype=None, seq=0, payload=b""):
    # without a type: nothing any more
    if hasattr(sh.term, "job"):
        # in the background: only if nothing else is drawn there
        if not TI.bar(b"" if ftype is None else build(ftype, seq, payload)) and ftype is not None:
            raise NetError("the program on the screen covers the network's place")
        return
    if len(payload) > 469:
        if not TI.bar(bytearray(build(ftype, seq, payload))):
            raise NetError("something covers the network's place")
        return
    td = getattr(sh.term, "td", None)
    if td is None:
        raise NoNet("the network needs the color terminal")
    td.set_color(0, 0, 0)
    td.fill_rect(0, TOP, 320, 12)
    if ftype is None:
        return
    td.set_color(16, 20, 16)
    f = build(ftype, seq, payload)
    for i in range(0, len(f), 40):
        x = 0
        n = 0
        for c in f[i:i + 40]:
            for b in (128, 64, 32, 16, 8, 4, 2, 1):
                if c & b:
                    n += 1
                elif n:
                    td.fill_rect(x - n, TOP + i // 40, n, 1)
                    n = 0
                x += 1
        if n:
            td.fill_rect(x - n, TOP + i // 40, n, 1)


def buffers():
    return bytearray(16 + MAXFAST), bytearray(HISTORY + MAXFAST)


def nap(wait):
    from time import sleep
    sleep(0.004)
    return 0


def wait_for_answer(sh, seq, sink, wait, idle, bufs, ask=b""):
    # calls sink(bytes) for each chunk in order; returns when every one is in. The request is on the screen.
    buf, past = bufs
    said = None
    if hasattr(sh.term, "job"):
        getkey = nap                    # (the prompt, or what runs there, takes the messages)
        said = [T_FAST, seq, ask]
        t1 = now_ms()
    else:
        getkey = sh.term.ti.get_key
    usb = TI.usb_frame
    expect = 0
    heard = False
    t0 = now_ms()
    while True:
        if getkey(0) == CANCEL:             # (this is also when the calculator takes the next message)
            raise NetError("cancelled")
        n = usb(buf)
        if not n:
            sh.k.tick()
            if said and ms_since(t1) > 1000:
                t1 = now_ms()           # (a clear or a program's picture may have taken it away)
                show(sh, *said)
            if ms_since(t0) > (idle if heard else wait) * 1000:
                raise NetError("the answer stalled" if heard else
                               "no answer from the bridge: is arch84-bridge running on the computer?")
            continue
        if (buf[2] << 16) | (buf[3] << 8) | buf[4] != seq:
            continue
        t0 = now_ms()
        heard = True
        idx = (buf[7] << 8) | buf[8]
        if buf[1] == T_DATA and n >= 16 and idx == expect:
            flag = buf[9]
            ln = (buf[10] << 8) | buf[11]
            if ln > MAXFAST:
                continue
            try:
                if flag & 3:
                    TI.unlz(buf, 12, n - 4, past, HISTORY, HISTORY + ln)
                elif ln == n - 16:
                    past[HISTORY:HISTORY + ln] = buf[12:12 + ln]
                else:
                    continue
            except ValueError:
                continue                    # not unpacked: it is sent again
            if flag & 64:                   # everything is here: the bridge looks for an empty strip
                show(sh)
            sink(bytes(past[HISTORY:HISTORY + ln]))
            expect += 1
            past[0:HISTORY] = past[ln:ln + HISTORY]
            if flag & 64:
                return
            t0 = now_ms()                   # (writing it can take a while)
        elif buf[1] == T_FIN and n >= 14:
            done = expect >= idx
            p = bytes((expect >> 8, expect & 255, 1 if done else 0, buf[9]))
            show(sh, T_STATUS, seq, p)
            if said:
                said = [T_STATUS, seq, p]
            if done:
                show(sh)
                return
