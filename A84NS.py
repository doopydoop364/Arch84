# A84NS: the frames of the network link, see A84NT (which loads this): building, checking and drawing them.
# A part of its own because the calculator needs 4 bytes of free memory for each byte it compiles at once.
from A84ST import adler

ALPHA = "0123456789ABCDEFGHJKLMNPQRSTUVWX"
# positional get_key code of each symbol: no Enter, CLEAR (cancel), 2nd, alpha, mode, del, and not
# key 32 (scancode 0x28), the one key nothing in Arch84 reacts to: the bridge's keepalive press
KEYS = (34, 24, 26, 25, 95, 85, 75, 65, 55, 104, 94, 84, 74, 64, 54, 44,
        103, 93, 83, 73, 63, 53, 43, 33, 102, 92, 82, 72, 62, 52, 42, 91)
CANCEL = 45
MAGIC = 0xA8
T_REQ = 1
T_STATUS = 2
T_DATA = 3
T_FIN = 4
T_FAST = 5              # a request whose answer may come the fast way (A84NU)
T_NET = 6               # the calculator's own network (A84IP): the bridge only carries it
SYNC = (31, 0, 31, 0, 31, 0, 31, 0)
ROWS = 10               # frame rows on screen (row 0 is a banner)
COLS = 30               # symbols per row: columns 1..30 (the edge cells of the screen draw differently)
MAXFRAME = ROWS * COLS * 5 // 8      # bytes that fit
MAXPAYLOAD = MAXFRAME - 11
MAXCHUNK = 600          # longest payload the calculator accepts in a frame from the bridge
MAXSYM = ((MAXCHUNK + 11) * 8 + 4) // 5 + 8      # symbols of the longest frame we accept
OP_PING = 1
OP_TIME = 2
OP_GET = 3
OP_ECHO = 4
OP_STAT = 5
OP_UPDATE = 6
OP_UNINSTALL = 7
OP_HTTP = 8             # a request of git to its server, in pieces (tools/a84bridge.py, op_http)
OP_WEB = 9              # a page of any public web site (tools/a84web.py)
MAXFASTREQ = 460        # what a request may hold where it is drawn as dots (A84NU: 12 lines of 40 bytes)
MAXDENSE = 2860         # and with six bits in each dot, when both sides can do that
STATUS = ("ok", "bad request", "denied", "fetch failed", "http error", "too big", "unknown operation")


class NetError(Exception):
    pass


class NoNet(NetError):
    pass                    # this terminal cannot show frames: there is no network here


def to_symbols(data):
    out = []
    acc = 0
    nb = 0
    for b in data:
        acc = (acc << 8) | b
        nb += 8
        while nb >= 5:
            nb -= 5
            out.append((acc >> nb) & 31)
        acc &= (1 << nb) - 1
    if nb:
        out.append((acc << (5 - nb)) & 31)
    return out


def from_symbols(syms):
    out = bytearray()
    acc = 0
    nb = 0
    for s in syms:
        acc = (acc << 5) | s
        nb += 5
        if nb >= 8:
            nb -= 8
            out.append((acc >> nb) & 255)
            acc &= (1 << nb) - 1
    return bytes(out)


def checksum(data):
    a, b = adler(1, 0, data)
    return bytes((b >> 8, b & 255, a >> 8, a & 255))


def build(ftype, seq, payload):
    n = len(payload)
    head = bytes((MAGIC, ftype, (seq >> 16) & 255, (seq >> 8) & 255, seq & 255, n >> 8, n & 255))
    body = head + payload
    return body + checksum(body)


def parse(data):
    # -> (type, seq, payload) or None when the frame is damaged
    if len(data) < 11 or data[0] != MAGIC:
        return None
    n = (data[5] << 8) | data[6]
    if len(data) < 11 + n:
        return None
    body = data[:7 + n]
    if checksum(body) != data[7 + n:11 + n]:
        return None
    return data[1], (data[2] << 16) | (data[3] << 8) | data[4], data[7:7 + n]


def frame_symbols(ftype, seq, payload):
    return to_symbols(build(ftype, seq, payload))


def frame_rows(frame):
    # the frame as ROWS rows of COLS characters ("." pads the end)
    s = to_symbols(frame)
    txt = "".join([ALPHA[v] for v in s])
    txt = txt + "." * (ROWS * COLS - len(txt))
    return [" " + txt[i * COLS:(i + 1) * COLS] for i in range(ROWS)]


def utf8_split(data):
    # (complete, rest): rest is the start of a character that is not all here yet
    n = len(data)
    i = n - 1
    k = 0
    while i >= 0 and k < 4:
        b = data[i]
        if b & 0xC0 != 0x80:
            need = 1
            if b >= 0xF0:
                need = 4
            elif b >= 0xE0:
                need = 3
            elif b >= 0xC0:
                need = 2
            if n - i < need:
                return data[:i], data[i:]
            break
        i -= 1
        k += 1
    return data, b""


def show(sh, ftype, seq, payload, banner):
    term = sh.term
    td = getattr(term, "td", None)
    if td is None:
        raise NoNet("the network needs the color terminal")
    # the whole screen: row 0 is a banner in green, the others are white text the PC reads from a screenshot
    rows = [banner] + frame_rows(build(ftype, seq, payload))
    term.reset()
    td.set_color(0, 200, 0)
    for i in range(len(rows)):
        td.draw_text(0, i * 18 + 20, rows[i])
        if i == 0:
            td.set_color(225, 225, 225)
    term.stale = True               # (until the next paint)


def resync(buf, n):
    # a damaged frame: look inside the n symbols it swallowed for the start of the next one
    # -> index of the first symbol after a SYNC, or -1
    for i in range(n - 7):
        j = 0
        while j < 8 and buf[i + j] == SYNC[j]:
            j += 1
        if j == 8:
            return i + 8
    return -1


def reframe(fb, n):
    # a damaged frame: continue with whatever the next SYNC inside it starts -> (n, need)
    j = resync(fb, n)
    if j < 0:
        return -1, 0
    rest = n - j
    fb[0:rest] = bytes(fb[j:n])
    return rest, 0
