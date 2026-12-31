/* mod.c: the module. For now only what shows that it runs: its own data, zeros, a pointer between them, and a function of Arch84. */
#include "mod.h"
#include "monocypher/monocypher-ed25519.h"

int net_main(const mod_api *api, int what, uint8_t *arg, uint32_t n);        /* net.c */

static int calls = 40;                              /* data */
static uint32_t sum[64];                            /* zeros */
static const char *volatile words[] = {"arch", "84"};       /* a pointer from the data into the code: has to be corrected (volatile: really look) */
static uint32_t *volatile last = &sum[63];          /* and one into the data */

__attribute__((visibility("default"))) int mod_main(const mod_api *api, int what, void *arg, uint32_t n) {
    uint32_t *a = arg;
    if (what == NET_SIGNED) {
        const uint8_t *b = arg;
        return n < 96 || crypto_ed25519_check(b + 32, b, b + 96, n - 96) ? NET_BAD : 0;
    }
    if (what != MOD_TEST) return net_main(api, what, arg, n);
    if (n < 20) return NET_BAD;
    calls++;
    *last += a[0] + a[1];
    a[2] = *last;
    const char *w = words[1];
    a[3] = (uint32_t)w[0] << 8 | (uint32_t)w[1];
    a[4] = api->ms(api);
    if (n >= 60) {                                  /* the other two: random numbers, and the SHA-256 of "arch" */
        if (!api->random(api, a + 5, 8) || !api->sha256(api, words[0], 4, (uint8_t *)(a + 7))) return -2;
    }
    return calls;
}
