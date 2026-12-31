/* tls.h: the client's side of TLS 1.3 (RFC 8446), without the network: bytes in, bytes out (tls.c; docs/NETWORK_PLAN.md, "TLS").
 * One cipher, TLS_CHACHA20_POLY1305_SHA256, and one exchange of keys, X25519 */
#include <stdint.h>
enum {
    TLS_NONE,
    TLS_HELLO,          /* our hello is out: waits for the server's */
    TLS_EXTRAS,         /* encrypted from here on. These are in the order in which the messages have to come */
    TLS_CERT,
    TLS_VERIFY,
    TLS_FINISH,
    TLS_OPEN,           /* it is the right server: tls_read, tls_write */
    TLS_DONE,           /* the server has ended it properly. When the connection ends without this, something can be missing */
    TLS_OVER            /* tls_why() */
};
enum {
    TLS_FINE,
    TLS_NOT_TLS,        /* the other side speaks something else */
    TLS_OLD,            /* it has no TLS 1.3, or not our cipher */
    TLS_FORGED,         /* a signature or a sum is wrong */
    TLS_ODD,            /* against the rules */
    TLS_LONG,           /* a message that does not fit */
    TLS_REFUSED,        /* it says no: tls_alert() */
    TLS_WANTS,          /* it wants something that we do not have (another exchange, a certificate of ours) */
    TLS_BROKEN,         /* no random numbers */
    TLS_CERTIFICATE = 32    /* and more: 32 + what cert_end() said */
};
void tls_begin(const char *host);                       /* at most 253 letters */
void tls_end(void);                                     /* wipes everything */
uint32_t tls_in(const uint8_t *p, uint32_t n);          /* what came from the server -> how much of it was taken (the rest: again later) */
uint32_t tls_out(const uint8_t **p);                    /* what has to go there: its length */
void tls_sent(uint32_t n);                              /* so much of it is gone */
int tls_state(void);
int tls_why(void);
int tls_alert(void);                                    /* the number of the server's no (RFC 8446, 6) */
int tls_read(uint8_t *to, uint32_t n);
int tls_write(const uint8_t *p, uint32_t n);            /* -> how much of it was taken */
void tls_close(void);                                   /* we send nothing more */

/* cert.c: is this the server that we want? The reasons of cert_end() are BearSSL's (32 to 62) and two of our own */
enum { CERT_CLOCK = 1, CERT_NAME = 2, CERT_EXPIRED = 54 /* or not valid yet */, CERT_HOST = 56 /* it is for another name */, CERT_WEAK = 60, CERT_UNKNOWN = 62 /* leads to none of our roots */ };
void cert_begin(const char *host);
void cert_next(uint32_t n);                             /* a certificate of n bytes; the server's own comes first */
void cert_add(const uint8_t *p, uint32_t n);
void cert_done(void);                                   /* that was all of it */
int cert_end(void);                                     /* 0: we trust it, and it is for this host; else why not, below 200 */
int cert_signed(int how, const uint8_t *text, uint32_t n, const uint8_t *sig, uint32_t len);    /* how: RFC 8446, 4.2.3. 1: the first certificate's key made this */

/* of the module */
uint32_t tls_time(void);                                /* seconds since 1970; 0: there is no clock */
int tls_random(uint8_t *to, uint32_t n);                /* 1: done */
void wipe(void *p, uint32_t n);
int same(const uint8_t *a, const uint8_t *b, uint32_t n);
