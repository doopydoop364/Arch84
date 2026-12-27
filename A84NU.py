# A84NU: the answer of the network bridge, the fast way (Arch84 module, lazily loaded by A84NT). Only for Arch84 in flash:
# the computer puts a whole frame into one USB message and ti_system.usb_frame finds it in memory (docs/NETWORK.md). A chunk
# that is missing is asked for again: the calculator says in its STATUS how many it has.
from A84FS import TI, ms_since, now_ms
from A84NS import CANCEL, T_DATA, T_FIN, T_STATUS, NetError, show

HISTORY = 1000          # (as in A84NT)
MAXFAST = 1200          # bytes of the answer in one frame


def buffers():
    return bytearray(16 + MAXFAST), bytearray(HISTORY + MAXFAST)


def wait_for_answer(sh, seq, sink, banner, wait, idle, bufs):
    # calls sink(bytes) for each chunk in order; returns when every one is in. The request is on the screen.
    from A84NT import give_back
    buf, past = bufs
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
            if flag & 64:                   # everything is here: the bridge looks for an empty screen
                sh.term.reset()
                give_back(sh.term)
            sink(bytes(past[HISTORY:HISTORY + ln]))
            expect += 1
            past[0:HISTORY] = past[ln:ln + HISTORY]
            if flag & 64:
                return
            t0 = now_ms()                   # (writing it can take a while)
        elif buf[1] == T_FIN and n >= 14:
            done = expect >= idx
            show(sh, T_STATUS, seq, bytes((expect >> 8, expect & 255, 1 if done else 0, buf[9])), banner)
            if done:
                give_back(sh.term)
                return
