/* pair.c: the calculator and a computer agree on a key, once (docs/NETWORK_PLAN.md, "Pairing"). Both screens show the same number then, and somebody compares.
 *
 * Python carries these frames, so it could sit in the middle and agree on one key with each side. Then the two numbers differ. For that to be certain it must
 * not be able to try keys until the numbers are the same: so we first send only a fingerprint of our key, the computer answers with its key, and only then we
 * show ours. Whoever sits in the middle has to choose before knowing what the number depends on: one chance in a
 * million, each time. So both sides count: 10 tries until the next start here (arch84_keys.c), 3 for one --pair there (a84pair.py).
 *   1  calculator: 1, our name (8), SHA-256 of what comes in 3 (32)
 *   2  computer:   2, its name (8), its key (32), random (16), what it is called (16)
 *   3  calculator: 3, our key (32), random (16)
 * The common secret is X25519 of both; the key is HMAC(secret, "arch84 pair" and the fingerprint of all three), the number HMAC(key, "arch84 number"). */
#include "link.h"
#include "monocypher/monocypher.h"
#include "mod.h"

int link_keys(int what, mod_pair *p);           /* net.c */

static struct {
    uint8_t secret[32], open[48], one[41], two[73];     /* open: our key and random, what 3 holds */
    mod_pair p;
    uint8_t me[8];                                      /* (right behind p: mod.h) */
    char number[7];
    uint8_t step;
} P;

void wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }
static void copy(uint8_t *to, const uint8_t *p, uint32_t n) { while (n--) *to++ = *p++; }

void pair_end(void) { uint8_t s = P.step; wipe(&P, sizeof P); P.step = s == PAIR_DONE || s == PAIR_CLOSED ? s : PAIR_NONE; }
int pair_step(void) { return P.step; }

int pair_begin(void) {
    wipe(&P, sizeof P);
    if (!link_keys(KEYS_NEW, &P.p) || !link_random(P.secret, 32) || !link_random(P.open + 32, 16)) return 0;
    for (int i = 0; i < 32; i++) P.open[i] = i ? 0 : 9;
    x25519(P.open, P.secret);
    P.one[0] = 1;
    copy(P.one + 1, P.me, 8);
    if (!link_sha(P.open, 48, P.one + 9)) return 0;
    P.step = PAIR_CALLS;
    return 1;
}

/* the curve is Monocypher's (native/netmod/monocypher: 4.0.3, unchanged; what is not in use is left out by the linker) */
int x25519(unsigned char *point, const unsigned char *k) {
    static const uint8_t zero[32];
    uint8_t r[32];
    crypto_x25519(r, k, point);
    copy(point, r, 32);
    wipe(r, 32);
    return !same(point, zero, 32);
}

/* what to send now: its length, 0: nothing (more) */
uint32_t pair_out(uint8_t *to) {
    if (P.step == PAIR_CALLS) { copy(to, P.one, sizeof P.one); return sizeof P.one; }
    if (P.step == PAIR_READY) { to[0] = 3; copy(to + 1, P.open, 48); return 49; }
    return 0;
}

void pair_closed(void) { if (P.step == PAIR_CALLS) { P.step = PAIR_CLOSED; pair_end(); } }

void pair_in(const uint8_t *b, uint32_t n) {
    static const char label[] = "arch84 pair", which[] = "arch84 number";
    uint8_t s[32], m[sizeof label - 1 + 32], all[sizeof P.one + sizeof P.two + 48], h[32];
    if (P.step != PAIR_CALLS || n != sizeof P.two || b[0] != 2) return;
    copy(P.two, b, n);
    copy(s, b + 9, 32);
    int ok = x25519(s, P.secret);                       /* (0: a point that gives everybody the same secret) */
    wipe(P.secret, 32);
    copy(all, P.one, sizeof P.one);
    copy(all + sizeof P.one, P.two, sizeof P.two);
    copy(all + sizeof P.one + sizeof P.two, P.open, 48);
    copy(m, (const uint8_t *)label, sizeof label - 1);
    ok = ok && link_sha(all, sizeof all, m + sizeof label - 1) && hmac(s, m, sizeof m, P.p.key) && hmac(P.p.key, (const uint8_t *)which, sizeof which - 1, h);
    wipe(s, 32);
    if (!ok) { P.step = PAIR_NONE; pair_end(); return; }
    copy(P.p.who, b + 1, 8);
    copy((uint8_t *)P.p.name, b + 57, 16);
    uint32_t x = (uint32_t)h[0] << 24 | (uint32_t)h[1] << 16 | (uint32_t)h[2] << 8 | h[3];
    x %= 1000000u;
    for (int i = 5; i >= 0; i--) { P.number[i] = (char)('0' + x % 10); x /= 10; }
    P.step = PAIR_READY;
}

/* -> 1: yes, and stored */
int pair_ask(int (*ask)(const char *, const char *)) {
    if (P.step != PAIR_READY) return LINK_BAD;
    int r = ask(P.number, P.p.name) && link_keys(KEYS_KEEP, &P.p);
    P.step = r ? PAIR_DONE : PAIR_NONE;
    pair_end();
    return r;
}
