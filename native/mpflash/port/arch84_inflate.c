/* arch84_inflate.c: unpacks a zlib stream (RFC 1950, 1951) whose size is known, as they are in the packs of git: ti_system.inflate.
 * The way of Mark Adler's puff: slow for a big computer, small, and every wrong input ends with 0. test_inflate.py compares it with Python's. */
#include <stdint.h>
#include <string.h>

typedef struct { const uint8_t *in; uint32_t n, at, bits, have; int bad; } src;
typedef struct { uint16_t count[16], symbol[288]; } tree;

static uint32_t bits(src *s, uint32_t need) {
    while (s->have < need) {
        if (s->at >= s->n) { s->bad = 1; return 0; }
        s->bits |= (uint32_t)s->in[s->at++] << s->have;
        s->have += 8;
    }
    uint32_t v = s->bits & ((1u << need) - 1);
    s->bits >>= need;
    s->have -= need;
    return v;
}

static int symbol(src *s, const tree *t) {
    int code = 0, first = 0, index = 0;
    for (int len = 1; len <= 15; len++) {
        code |= (int)bits(s, 1);
        if (s->bad) return -1;
        int count = t->count[len];
        if (code - count < first) return t->symbol[index + (code - first)];
        index += count;
        first = (first + count) << 1;
        code <<= 1;
    }
    return -1;
}

/* lengths -> tree; how many codes are missing, below 0: too many */
static int grow(tree *t, const uint8_t *len, int n) {
    uint16_t at[16];
    memset(t->count, 0, sizeof t->count);
    for (int i = 0; i < n; i++) t->count[len[i]]++;
    if (t->count[0] == n) return 0;
    int left = 1;
    for (int i = 1; i <= 15; i++) { left = (left << 1) - t->count[i]; if (left < 0) return left; }
    at[1] = 0;
    for (int i = 1; i < 15; i++) at[i + 1] = at[i] + t->count[i];
    for (int i = 0; i < n; i++) if (len[i]) t->symbol[at[len[i]]++] = i;
    return left;
}

/* in[*at...] -> `size` bytes in out, *at behind the stream. 1: all is right */
int arch84_inflate(const uint8_t *in, uint32_t n, uint32_t *at, uint8_t *out, uint32_t size) {
    static const uint16_t LB[29] = {3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258};
    static const uint8_t LX[29] = {0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0};
    static const uint16_t DB[30] = {1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577};
    static const uint8_t OR[19] = {16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};
    src s = { in, n, *at, 0, 0, 0 };
    tree lt, dt;
    uint8_t len[320];
    uint32_t o = 0, last;
    if (n < 2 || s.at > n - 2 || (in[s.at] & 15) != 8 || (in[s.at] << 8 | in[s.at + 1]) % 31 || in[s.at + 1] & 32) return 0;
    s.at += 2;
    do {
        last = bits(&s, 1);
        uint32_t type = bits(&s, 2);
        if (s.bad || type == 3) return 0;
        if (type == 0) {
            s.bits = s.have = 0;
            if (n - s.at < 4) return 0;
            uint32_t k = in[s.at] | in[s.at + 1] << 8;
            if ((k ^ 0xFFFF) != (uint32_t)(in[s.at + 2] | in[s.at + 3] << 8)) return 0;
            s.at += 4;
            if (k > n - s.at || k > size - o) return 0;
            memcpy(out + o, in + s.at, k);
            s.at += k;
            o += k;
            continue;
        }
        if (type == 1) {
            for (int i = 0; i < 288; i++) len[i] = i < 144 ? 8 : i < 256 ? 9 : i < 280 ? 7 : 8;
            grow(&lt, len, 288);
            memset(len, 5, 30);
            grow(&dt, len, 30);
        } else {
            int nl = (int)bits(&s, 5) + 257, nd = (int)bits(&s, 5) + 1, nc = (int)bits(&s, 4) + 4, i = 0;
            if (s.bad || nl > 286 || nd > 30) return 0;
            memset(len, 0, 19);
            for (int k = 0; k < nc; k++) len[OR[k]] = (uint8_t)bits(&s, 3);
            if (grow(&lt, len, 19) != 0) return 0;
            while (i < nl + nd) {
                int c = symbol(&s, &lt), v = 0, k;
                if (c < 0) return 0;
                if (c < 16) { len[i++] = (uint8_t)c; continue; }
                if (c == 16) { if (!i) return 0; v = len[i - 1]; k = 3 + (int)bits(&s, 2); }
                else k = c == 17 ? 3 + (int)bits(&s, 3) : 11 + (int)bits(&s, 7);
                if (i + k > nl + nd) return 0;
                while (k--) len[i++] = (uint8_t)v;
            }
            if (s.bad || !len[256]) return 0;
            int e = grow(&lt, len, nl);
            if (e && (e < 0 || nl != lt.count[0] + lt.count[1])) return 0;
            e = grow(&dt, len + nl, nd);
            if (e && (e < 0 || nd != dt.count[0] + dt.count[1])) return 0;
        }
        for (;;) {
            int c = symbol(&s, &lt);
            if (c < 0) return 0;
            if (c < 256) { if (o >= size) return 0; out[o++] = (uint8_t)c; continue; }
            if (c == 256) break;
            if ((c -= 257) >= 29) return 0;
            uint32_t k = LB[c] + bits(&s, LX[c]);
            if ((c = symbol(&s, &dt)) < 0) return 0;
            uint32_t d = DB[c] + bits(&s, c < 4 ? 0 : (uint32_t)(c >> 1) - 1);
            if (s.bad || d > o || k > size - o) return 0;
            while (k--) { out[o] = out[o - d]; o++; }
        }
    } while (!last);
    if (o != size || n - s.at < 4) return 0;
    uint32_t a = 1, b = 0;
    for (uint32_t i = 0; i < size; i++) { a = (a + out[i]) % 65521; b = (b + a) % 65521; }
    if (((uint32_t)in[s.at] << 24 | in[s.at + 1] << 16 | in[s.at + 2] << 8 | in[s.at + 3]) != (b << 16 | a)) return 0;
    *at = s.at + 4;
    return 1;
}
