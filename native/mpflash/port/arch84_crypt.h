#include <stdint.h>
#define TAG 16u
#define MACMAX 544u
int arch84_sha(const void *p, uint32_t n, uint8_t *to);         /* 1: done */
int arch84_random(void *to, uint32_t n);                        /* 1: done */
void arch84_chacha(uint8_t *p, uint32_t n, const uint32_t *k, const uint8_t *nonce, uint32_t ctr);
int arch84_hmac(const uint8_t *k, const void *p, uint32_t n, const void *q, uint32_t m, uint8_t *to);
void arch84_sha1(const uint8_t *p, uint32_t n, uint8_t *to);
int arch84_key(const uint8_t *master);
int arch84_seal(const void *id, uint32_t idn, uint8_t *b, uint32_t clear, uint32_t n);
int arch84_open(const void *id, uint32_t idn, const uint8_t *b, uint32_t clear, uint32_t n, uint8_t *out);
