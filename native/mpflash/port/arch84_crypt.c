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

/* SHA-1 (RFC 3174): not for secrets, but it is what git numbers things with (package git) */
void arch84_sha1(const uint8_t *p, uint32_t n, uint8_t *to) {
    static const uint32_t K[4] = {0x5A827999, 0x6ED9EBA1, 0x8F1BBCDC, 0xCA62C1D6};
    uint32_t h[5] = {0x67452301, 0xEFCDAB89, 0x98BADCFE, 0x10325476, 0xC3D2E1F0}, w[16], v[5];
    for (uint32_t at = 0; at < n + 9; at += 64) {           /* (the end: 0x80, zeros, 8 bytes of length) */
        for (uint32_t i = 0; i < 16; i++) w[i] = 0;
        for (uint32_t i = 0; i < 64 && at + i <= n; i++) w[i >> 2] |= (uint32_t)(at + i < n ? p[at + i] : 0x80) << (24 - 8 * (i & 3));
        if (at + 64 >= n + 9) { w[14] = n >> 29; w[15] = n << 3; }
        memcpy(v, h, 20);
        for (uint32_t i = 0; i < 80; i++) {
            if (i > 15) { uint32_t x = w[(i + 13) & 15] ^ w[(i + 8) & 15] ^ w[(i + 2) & 15] ^ w[i & 15]; w[i & 15] = x << 1 | x >> 31; }
            uint32_t b = v[1], c = v[2], d = v[3], q = i / 20;
            uint32_t t = (v[0] << 5 | v[0] >> 27) + (q == 0 ? (b & c) | (~b & d) : q == 2 ? (b & c) | (b & d) | (c & d) : b ^ c ^ d) + v[4] + K[q] + w[i & 15];
            v[4] = d; v[3] = c; v[2] = b << 30 | b >> 2; v[1] = v[0]; v[0] = t;
        }
        for (uint32_t i = 0; i < 5; i++) h[i] += v[i];
    }
    for (uint32_t i = 0; i < 20; i++) to[i] = h[i >> 2] >> (24 - 8 * (i & 3));
}
