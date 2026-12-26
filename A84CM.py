# A84CM: the compressor (LZSS, unpacked by A84CZ) of the filesystem codec (Arch84 module, loaded by A84CY).
from A84FS import TI

LZ_HASH = 1024      # match table entries (2 bytes each)


def lz_compress(d):
    # Fixed memory: a 2 KB hash table (last position of each 3-byte hash,
    # pos+1 in 2 bytes, 0 = empty; candidates are verified) and a pre-sized
    # output. The earlier dict-per-position version grew to >10 KB of
    # fragmenting reallocations on incompressible frames.
    n = len(d)
    out = bytearray(n + (n >> 3) + 2)
    hb = 64                     # table sized to the input: tiny frames stay tiny
    while hb < n and hb < LZ_HASH:
        hb <<= 1
    tab = bytearray(hb * 2)
    mask = hb - 1
    o = 0
    i = 0
    pos = 0
    ctl = 0
    nbit = 0
    while i < n:
        if nbit == 0:
            pos = o
            o += 1
            ctl = 0
        ln = 0
        if i + 2 < n:
            h = ((d[i] * 5 + d[i + 1] * 31 + d[i + 2] * 131) & mask) * 2
            j = (tab[h] | (tab[h + 1] << 8)) - 1
            if j >= 0 and i - j <= 4096 and d[j] == d[i] and d[j + 1] == d[i + 1] \
                    and d[j + 2] == d[i + 2]:
                ln = 3
                while ln < 18 and i + ln < n and d[j + ln] == d[i + ln]:
                    ln += 1
        if ln:
            v = i - j - 1
            out[o] = v & 255
            out[o + 1] = ((v >> 8) << 4) | (ln - 3)
            o += 2
            step = ln
        else:
            ctl |= 1 << nbit
            out[o] = d[i]
            o += 1
            step = 1
        p = i
        e = i + step
        if e > n - 2:
            e = n - 2
        while p < e:
            h = ((d[p] * 5 + d[p + 1] * 31 + d[p + 2] * 131) & mask) * 2
            tab[h] = (p + 1) & 255
            tab[h + 1] = (p + 1) >> 8
            p += 1
        i += step
        nbit += 1
        if nbit == 8:
            out[pos] = ctl
            nbit = 0
    if nbit:
        out[pos] = ctl
    return bytes(out[:o])


if hasattr(TI, "lz"):       # Arch84 in flash has the same in C
    lz_compress = TI.lz


def make_frame(raw, stats):
    # frame = mode(1) rawlen(2) paylen(2) payload; mode 1 = LZSS, 0 = raw
    payload = raw
    mode = 0
    try:
        c = lz_compress(raw)
        if len(c) < len(raw):
            payload = c
            mode = 1
    except MemoryError:
        pass            # a sync must not fail just because the hash dict did not fit
    n = len(raw)
    m = len(payload)
    fr = bytes([mode, n >> 8, n & 255, m >> 8, m & 255]) + payload
    if stats is not None:
        stats[0] += n
        stats[1] += len(fr)
    return fr
