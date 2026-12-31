/* link.c: the only way out of the module. A frame of A84NS (A8, type 6, 3 bytes of counter, length, ..., checksum), and in it, high byte first:
 *   kind, mask, session of the calculator (8), session of the bridge (8), counter (4), number of the first packet (2), number of the packet wanted next (2),
 *   then what the kind says:
 *   DATA     packets, each with its length (2); tag (16)
 *   HELLO    the calculator's name (8). It is not signed: nobody knows yet which key counts. It only begins a session
 *   WELCOME  the bridge's name (8); tag
 *   NO       1: this calculator is not paired with me, 2: I do not know this session, say hello, 3: nobody asked me to pair. Not signed
 *   PAIR     a step of pair.c, not signed
 * Upwards the strip on the screen is a letter box for ONE frame, and nobody tells us when it was emptied. So each frame holds every packet that has not been
 * confirmed: a new one never loses what was in the old one. Downwards each message is a frame of its own, and the bridge begins again where we are.
 * mask: every byte behind it is changed by it (USB messages double some bytes, the bridge picks the mask that makes the fewest; upwards 0).
 * The tag is an HMAC over the direction, everything before the packets and a fingerprint of the packets. It names both sessions, random numbers of this time: an
 * old frame is worth nothing. Python carries the frames and sees them, but it cannot make one: no function signs what a program gives (docs/NETWORK_PLAN.md).
 * No Python and no lwIP in here: test_link.py runs this file on the PC. */
#include "link.h"
#include "mod.h"

enum { DATA = 2, HELLO, WELCOME, NO, PAIR };
#define HEAD 7u                 /* of the frame */
#define LINK 26u                /* ours */
#define FIRST (HEAD + LINK)
#define TAG 16u

static struct {
    uint8_t mine[8], theirs[8], key[32];
    uint32_t sent, seen;        /* counters */
    uint16_t first, want;       /* the number of our oldest packet that waits; of the packet that we want next */
    uint8_t shown, full, say, state;
    uint32_t at;
} L;

static uint32_t get(const uint8_t *p, int n) { uint32_t v = 0; while (n--) v = v << 8 | *p++; return v; }
static void put(uint8_t *p, uint32_t v, int n) { while (n--) { p[n] = (uint8_t)v; v >>= 8; } }
static void copy(uint8_t *to, const uint8_t *p, uint32_t n) { while (n--) *to++ = *p++; }
int same(const uint8_t *a, const uint8_t *b, uint32_t n) { volatile uint8_t x = 0; while (n--) x |= *a++ ^ *b++; return !x; }

int hmac(const uint8_t *key, const uint8_t *p, uint32_t n, uint8_t *to) {
    uint8_t b[512], h[32];
    if (n > sizeof b - 64) return 0;
    for (int i = 0; i < 64; i++) b[i] = (i < 32 ? key[i] : 0) ^ 0x36;
    copy(b + 64, p, n);
    int ok = link_sha(b, 64 + n, h);
    for (int i = 0; i < 64; i++) b[i] = (i < 32 ? key[i] : 0) ^ 0x5C;
    copy(b + 64, h, 32);
    ok = ok && link_sha(b, 96, to);
    for (int i = 0; i < 64; i++) ((volatile uint8_t *)b)[i] = 0;
    return ok;
}

/* h: ours in the frame, unmasked; end: behind the packets */
static int sign(const uint8_t *h, const uint8_t *end, uint8_t way, uint8_t *to) {
    uint8_t b[512], m[1 + LINK + 4 + 32];
    const uint8_t *p = h + LINK;
    uint32_t n = (uint32_t)(end - p);
    m[0] = way;
    copy(m + 1, h, LINK);
    m[2] = 0;                                                   /* (the mask is only how it travels) */
    put(m + 1 + LINK, n, 4);
    for (int i = 0; i < 32; i++) b[i] = 0;                      /* the chip takes some hundred bytes at once: a chain, as in arch84_mod.c */
    while (n) {
        uint32_t k = n < 480 ? n : 480;
        copy(b + 32, p, k);
        if (!link_sha(b, 32 + k, m + 1 + LINK + 4)) return 0;
        copy(b, m + 1 + LINK + 4, 32);
        p += k; n -= k;
    }
    copy(m + 1 + LINK + 4, b, 32);
    return hmac(L.key, m, sizeof m, to);
}

/* a new session: what waits goes out in that one */
static int begin(void) {
    for (int i = 0; i < 8; i++) L.theirs[i] = 0;
    for (int i = 0; i < 32; i++) L.key[i] = 0;
    L.seen = 0;
    L.first = L.want = 0;
    L.shown = L.full = 0;
    L.state = LINK_ALONE;
    if (!link_random(L.mine, 8)) return 0;
    uint8_t id[8];
    L.state = link_id(id) ? LINK_ASKS : LINK_ALONE;
    L.say = 1;
    return 1;
}

int link_up(void) {
    uint8_t *p = (uint8_t *)&L;
    for (uint32_t i = 0; i < sizeof L; i++) p[i] = 0;
    pair_end();
    return begin();
}

int link_state(void) { return L.state; }
void link_again(void) { begin(); }
void link_say(void) { L.say = 1; }

int link_in(uint8_t *f, uint32_t room) {
    if (room < FIRST + 4 || f[0] != 0xA8 || f[1] != 6) return LINK_BAD;
    uint32_t end = HEAD + get(f + 5, 2);
    if (end < FIRST || end + 4 > room) return LINK_BAD;
    uint8_t *h = f + HEAD, kind = h[0], h32[32];
    for (uint32_t i = HEAD + 2; i < end; i++) f[i] ^= h[1];
    if (!same(h + 2, L.mine, 8)) return LINK_BAD;               /* for somebody before us */
    if (kind == NO && end == FIRST + 1) {
        if (f[FIRST] == 3) pair_closed();
        if (f[FIRST] == 1 && L.state == LINK_ASKS) L.state = LINK_REFUSED;
        if (f[FIRST] == 2 && L.state == LINK_UP) begin();
        return 0;
    }
    if (kind == PAIR) {
        int was = pair_step();
        pair_in(f + FIRST, end - FIRST);
        if (pair_step() != was) L.say = 1;
        return 0;
    }
    if (L.state == LINK_ALONE || (kind != DATA && kind != WELCOME) || end < FIRST + TAG) return LINK_BAD;
    end -= TAG;
    if (kind == WELCOME) {
        if (L.state == LINK_UP) return 0;                       /* (the second answer to a hello) */
        if (end != FIRST + 8 || !link_key(f + FIRST, L.key)) return LINK_BAD;
    } else if (L.state != LINK_UP || !same(h + 10, L.theirs, 8)) return LINK_BAD;
    if (!sign(h, f + end, 'd', h32) || !same(h32, f + end, TAG)) return LINK_BAD;
    /* it is from the computer that we are paired with, and of this session */
    uint32_t count = get(h + 18, 4);
    if (count <= L.seen) return LINK_BAD;                       /* an old one */
    L.seen = count;
    if (kind == WELCOME) {
        copy(L.theirs, h + 10, 8);
        L.state = LINK_UP;
        L.say = 1;
        return 0;
    }
    uint16_t done = (uint16_t)(get(h + 24, 2) - L.first);
    if (done && done <= L.shown) {
        link_done(done);
        L.first = (uint16_t)(L.first + done);
        L.shown = (uint8_t)(L.shown - done);
        L.full = 0;
    }
    uint16_t no = (uint16_t)get(h + 22, 2);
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
    if (room < FIRST + 8 + TAG + 4) return LINK_BAD;
    int p = pair_step(), pairs = p == PAIR_CALLS || p == PAIR_READY, up = L.state == LINK_UP && !pairs;
    if (L.state == LINK_ALONE && !pairs) return 0;
    uint8_t new = up && !L.full && link_get(L.shown, 0, 0);
    if (!L.say && !new && !((L.shown || !up) && now - L.at >= LINK_AGAIN)) return 0;
    uint32_t at = FIRST, most = room - TAG - 4;
    int i = 0, n = 0;
    L.full = 0;
    if (up) for (; i < 255 && at + 2 < most; i++) {
        n = link_get(i, f + at + 2, most - at - 2);
        if (n <= 0) break;
        put(f + at, (uint32_t)n, 2);
        at += 2 + (uint32_t)n;
    } else if (pairs) at += pair_out(f + at);
    else {
        if (!link_id(f + at)) return LINK_BAD;
        at += 8;
    }
    if (n < 0 && !i) link_done(1);                              /* longer than any frame: it would stop all others (and it has no number yet) */
    else if (n < 0) L.full = 1;
    if (!pairs) L.shown = (uint8_t)i;
    L.say = 0;
    L.at = now;
    L.sent++;
    uint8_t *h = f + HEAD, h32[32];
    h[0] = pairs ? PAIR : up ? DATA : HELLO; h[1] = 0;
    copy(h + 2, L.mine, 8);
    copy(h + 10, L.theirs, 8);
    put(h + 18, L.sent, 4);
    put(h + 22, L.first, 2);
    put(h + 24, L.want, 2);
    if (up) {
        if (!sign(h, f + at, 'u', h32)) return LINK_BAD;
        copy(f + at, h32, TAG);
        at += TAG;
    }
    f[0] = 0xA8; f[1] = 6;
    put(f + 2, L.sent, 3);
    put(f + 5, at - HEAD, 2);
    uint32_t a = 1, b = 0;
    for (uint32_t k = 0; k < at; k++) { a = (a + f[k]) % 65521; b = (b + a) % 65521; }
    put(f + at, b, 2);
    put(f + at + 2, a, 2);
    return (int)at + 4;
}
