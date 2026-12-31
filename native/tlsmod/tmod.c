/* tmod.c: the module L (docs/NETWORK_PLAN.md, "TLS"): one encrypted connection, bytes in, bytes out. It does not know the network: Python carries what is encrypted between
 * the network's module and this one, and that is no secret. */
#include <string.h>
#include "../netmod/mod.h"
#include "tls.h"

static const mod_api *home;                 /* only while a call runs */
static uint32_t now_, since;                /* the time that we were told, and when */

int tls_random(uint8_t *to, uint32_t n) {
    for (uint32_t k; n; to += k, n -= k) {
        k = n < 32 ? n : 32;
        if (!home->random(home, to, k)) return 0;
    }
    return 1;
}
uint32_t tls_time(void) { return now_ ? now_ + (home->ms(home) - since) / 1000 : 0; }
void wipe(void *p, uint32_t n) { volatile uint8_t *b = p; while (n--) *b++ = 0; }
int same(const uint8_t *a, const uint8_t *b, uint32_t n) { volatile uint8_t x = 0; while (n--) x |= *a++ ^ *b++; return !x; }

__attribute__((visibility("default"))) int mod_main(const mod_api *api, int what, void *arg, uint32_t n) {
    uint8_t *b = arg;
    int k = NET_BAD;
    home = api;
    if (what == SEC_BEGIN) {
        if (n > 5 && !b[n - 1]) {           /* (it ends somewhere) */
            memcpy(&now_, b, 4);
            since = api->ms(api);
            tls_begin((const char *)b + 4);
            k = 0;
        }
    } else if (what == SEC_STATE) k = tls_state() | tls_why() << 8 | tls_alert() << 16;
    else if (what == SEC_IN) k = (int)tls_in(b, n);
    else if (what == SEC_OUT) {
        const uint8_t *p;
        uint32_t m = tls_out(&p);
        if (m > n) m = n;
        memcpy(b, p, m);
        tls_sent(m);
        k = (int)m;
    } else if (what == SEC_READ) k = tls_read(b, n);
    else if (what == SEC_WRITE) k = tls_write(b, n);
    else if (what == SEC_CLOSE) { tls_close(); k = 0; }
    home = 0;
    return k;
}
