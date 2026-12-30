/* arch84_crypt.c: what arch84_store.c needs to keep lists encrypted. ChaCha20 (RFC 8439) hides, HMAC-SHA256 (RFC 2104) notices every change;
 * the hash is the chip's. test_crypt.py compares both with the published examples. No Python in here: the keys never become an object. */
#include <string.h>
#include "arch84_crypt.h"

#define R(x, n) ((x) << (n) | (x) >> (32 - (n)))
static struct { uint32_t cipher[8]; uint8_t mac[32]; } key;

void arch84_chacha(uint8_t *p, uint32_t n, const uint32_t *k, const uint8_t *nonce, uint32_t ctr) {
    static const uint8_t ix[8][4] = {{0,4,8,12},{1,5,9,13},{2,6,10,14},{3,7,11,15},{0,5,10,15},{1,6,11,12},{2,7,8,13},{3,4,9,14}};
    uint32_t s[16] = {0x61707865, 0x3320646e, 0x79622d32, 0x6b206574}, w[16];
    memcpy(s + 4, k, 32);
    memcpy(s + 13, nonce, 12);
    for (uint32_t at = 0; at < n; at += 64) {
        s[12] = ctr++;
        memcpy(w, s, 64);
        for (int r = 0; r < 80; r++) {
            uint32_t *a = w + ix[r & 7][0], *b = w + ix[r & 7][1], *c = w + ix[r & 7][2], *d = w + ix[r & 7][3];
            *a += *b; *d = R(*d ^ *a, 16); *c += *d; *b = R(*b ^ *c, 12);
            *a += *b; *d = R(*d ^ *a, 8);  *c += *d; *b = R(*b ^ *c, 7);
        }
        for (uint32_t i = 0; i < 64 && at + i < n; i++) p[at + i] ^= (uint8_t)((w[i / 4] + s[i / 4]) >> i % 4 * 8);
    }
}

/* of a key of 32 bytes and up to MACMAX bytes of two pieces */
int arch84_hmac(const uint8_t *k, const void *p, uint32_t n, const void *q, uint32_t m, uint8_t *to) {
    uint8_t a[64 + MACMAX], b[96];
    if (n + m > MACMAX) return 0;
    for (int i = 0; i < 64; i++) { a[i] = (i < 32 ? k[i] : 0) ^ 0x36; b[i] = a[i] ^ 0x36 ^ 0x5C; }
    memcpy(a + 64, p, n);
    memcpy(a + 64 + n, q, m);
    return arch84_sha(a, 64 + n + m, b + 64) && arch84_sha(b, 96, to);
}

/* master: 32 bytes; NULL: forget it */
int arch84_key(const uint8_t *master) {
    int ok = master && arch84_hmac(master, "arch84 cipher", 13, "", 0, (uint8_t *)key.cipher) && arch84_hmac(master, "arch84 mac", 10, "", 0, key.mac);
    if (!ok) for (volatile uint8_t *p = (uint8_t *)&key; p < (uint8_t *)(&key + 1); ) *p++ = 0;
    return ok;
}

/* b: `clear` bytes that stay readable (the last 12 are the nonce), n to hide, then TAG bytes of room. id: what else has to be right (the name) */
int arch84_seal(const void *id, uint32_t idn, uint8_t *b, uint32_t clear, uint32_t n) {
    uint8_t h[32];
    arch84_chacha(b + clear, n, key.cipher, b + clear - 12, 1);
    if (!arch84_hmac(key.mac, id, idn, b, clear + n, h)) return 0;
    memcpy(b + clear + n, h, TAG);
    return 1;
}

/* the hidden bytes to `out`; 0: this is not what was stored, and out is untouched */
int arch84_open(const void *id, uint32_t idn, const uint8_t *b, uint32_t clear, uint32_t n, uint8_t *out) {
    uint8_t h[32], bad = 0;
    if (!arch84_hmac(key.mac, id, idn, b, clear + n, h)) return 0;
    for (int i = 0; i < TAG; i++) bad |= h[i] ^ b[clear + n + i];
    if (bad) return 0;
    memcpy(out, b + clear, n);
    arch84_chacha(out, n, key.cipher, b + clear - 12, 1);
    return 1;
}
