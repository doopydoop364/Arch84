/* link.c: the only way out of the module. A frame of A84NS (A8, type 6, 3 bytes of counter, length, ..., checksum), and in it, high byte first:
 *   version, mask, session of the calculator (8), session of the bridge (8), counter (4), number of the first packet (2), number of the packet wanted next (2),
 *   then the packets, each with its length (2).
 * Upwards the strip on the screen is a letter box for ONE frame, and nobody tells us when it was emptied. So each frame holds every packet that has not been
 * confirmed: a new one never loses what was in the old one. Downwards each message is a frame of its own, and the bridge begins again where we are.
 * mask: every byte behind it is changed by it (USB messages double some bytes, the bridge picks the mask that makes the fewest; upwards 0).
 * No Python and no lwIP in here: test_link.py runs this file on the PC. */
#include "link.h"

#define VERSION 1
#define HEAD 7u                 /* of the frame */
#define LINK 26u                /* ours */
#define FIRST (HEAD + LINK)

static struct {
    uint8_t mine[8], theirs[8];
    uint32_t sent, seen;        /* counters */
    uint16_t first, want;       /* the number of our oldest packet that waits; of the packet that we want next */
    uint8_t shown, full, known, say;
    uint32_t at;
} L;

static uint32_t get(const uint8_t *p, int n) { uint32_t v = 0; while (n--) v = v << 8 | *p++; return v; }
static void put(uint8_t *p, uint32_t v, int n) { while (n--) { p[n] = (uint8_t)v; v >>= 8; } }
static int same(const uint8_t *a, const uint8_t *b) { uint8_t x = 0; for (int i = 0; i < 8; i++) x |= a[i] ^ b[i]; return !x; }

void link_up(const uint8_t *session) {
    uint8_t *p = (uint8_t *)&L;
    for (uint32_t i = 0; i < sizeof L; i++) p[i] = 0;
    for (int i = 0; i < 8; i++) L.mine[i] = session[i];
    L.say = 1;
}

int link_in(uint8_t *f, uint32_t room) {
    if (room < FIRST + 4 || f[0] != 0xA8 || f[1] != 6) return LINK_BAD;
    uint32_t end = HEAD + get(f + 5, 2);
    if (end < FIRST || end + 4 > room || f[HEAD] != VERSION) return LINK_BAD;
    for (uint32_t i = HEAD + 2; i < end; i++) f[i] ^= f[HEAD + 1];
    const uint8_t *h = f + HEAD + 2;
    if (!same(h, L.mine)) return LINK_BAD;                      /* for somebody before us */
    uint32_t count = get(h + 16, 4);
    if (!L.known || !same(h + 8, L.theirs)) {                   /* the bridge is new: both sides count from the beginning */
        for (int i = 0; i < 8; i++) L.theirs[i] = h[8 + i];
        L.known = L.say = 1;
        L.seen = 0;
        L.first = L.want = 0;
        L.shown = L.full = 0;
    }
    if (count <= L.seen) return LINK_BAD;                       /* an old one */
    L.seen = count;
    uint16_t done = (uint16_t)(get(h + 22, 2) - L.first);
    if (done && done <= L.shown) {
        link_done(done);
        L.first = (uint16_t)(L.first + done);
        L.shown = (uint8_t)(L.shown - done);
        L.full = 0;
    }
    uint16_t no = (uint16_t)get(h + 20, 2);
    int took = 0;
    for (uint32_t i = FIRST; i + 2 <= end; no++) {
        uint32_t n = get(f + i, 2);
        i += 2;
        if (!n || n > end - i) break;
        L.say = 1;                                              /* (also one that we had: the bridge does not know that) */
        if (no == L.want) { link_take(f + i, n); L.want++; took++; }
        i += n;
    }
    return took;
}

int link_out(uint8_t *f, uint32_t room, uint32_t now) {
    if (room > LINK_ROOM) room = LINK_ROOM;
    if (room < FIRST + 4) return LINK_BAD;
    uint8_t new = !L.full && link_get(L.shown, 0, 0);
    if (!L.say && !new && !((L.shown || !L.known) && now - L.at >= LINK_AGAIN)) return 0;
    uint32_t at = FIRST;
    int i = 0, n = 0;
    L.full = 0;
    if (L.known) for (; i < 255 && at + 2 + 4 < room; i++) {    /* (before we know the bridge it would throw them away) */
        n = link_get(i, f + at + 2, room - 4 - at - 2);
        if (n <= 0) break;
        put(f + at, (uint32_t)n, 2);
        at += 2 + (uint32_t)n;
    }
    if (n < 0 && !i) link_done(1);                              /* longer than any frame: it would stop all others (and it has no number yet) */
    else if (n < 0) L.full = 1;
    L.shown = (uint8_t)i;
    L.say = 0;
    L.at = now;
    L.sent++;
    uint8_t *h = f + HEAD;
    f[0] = 0xA8; f[1] = 6;
    put(f + 2, L.sent, 3);
    put(f + 5, at - HEAD, 2);
    h[0] = VERSION; h[1] = 0;
    for (int k = 0; k < 8; k++) { h[2 + k] = L.mine[k]; h[10 + k] = L.theirs[k]; }
    put(h + 18, L.sent, 4);
    put(h + 22, L.first, 2);
    put(h + 24, L.want, 2);
    uint32_t a = 1, b = 0;
    for (uint32_t k = 0; k < at; k++) { a = (a + f[k]) % 65521; b = (b + a) % 65521; }
    put(f + at, b, 2);
    put(f + at + 2, a, 2);
    return (int)at + 4;
}
