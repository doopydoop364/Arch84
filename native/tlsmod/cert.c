/* Is this the server that we want? The chain of certificates up to one of our roots (roots.pem), its name, the time, and the signature under the handshake. All of the mathematics is BearSSL's.
 *
 * What is NOT checked: whether a certificate was called back (no small device does; they live for some weeks), and what it is for ("extended key usage", which BearSSL passes over).
 * A certificate with a rule about names that has to be obeyed (critical "name constraints") is refused, because BearSSL does not know such rules. */
#include <string.h>
#include "bearssl.h"
#include "tls.h"
#ifdef ROOTS_H                      /* only the tests have others */
#include ROOTS_H
#else
#include "roots.h"
#endif

enum { NO = 0, OPEN_, GOOD };
static struct {
    br_x509_minimal_context x;
    char host[254];                 /* a copy: whoever asked may have thrown it away before the certificates come */
    uint8_t state, why;
} C;

void cert_begin(const char *host) {
    uint32_t t = tls_time(), n = 0;
    memset(&C, 0, sizeof C);
    while (n < sizeof C.host && host[n]) n++;
    if (!n || n == sizeof C.host) { C.why = CERT_NAME; return; }        /* (without a name BearSSL would take every server) */
    memcpy(C.host, host, n);
    if (t < ROOTS_TIME) { C.why = CERT_CLOCK; return; }
    br_x509_minimal_init(&C.x, &br_sha256_vtable, roots, sizeof roots / sizeof *roots);
    br_x509_minimal_set_hash(&C.x, br_sha256_ID, &br_sha256_vtable);    /* no SHA-1 */
    br_x509_minimal_set_hash(&C.x, br_sha384_ID, &br_sha384_vtable);
    br_x509_minimal_set_hash(&C.x, br_sha512_ID, &br_sha512_vtable);
    br_x509_minimal_set_rsa(&C.x, br_rsa_i31_pkcs1_vrfy);
    br_x509_minimal_set_ecdsa(&C.x, &br_ec_prime_i31, br_ecdsa_i31_vrfy_asn1);
    br_x509_minimal_set_minrsa(&C.x, 256);                              /* 2048 bits */
    br_x509_minimal_set_time(&C.x, 719528 + t / 86400, t % 86400);      /* days since the year 0 */
    C.x.vtable->start_chain(&C.x.vtable, C.host);
    C.state = OPEN_;
}
void cert_next(uint32_t n) {
    if (C.state == OPEN_) C.x.vtable->start_cert(&C.x.vtable, n);
}
void cert_add(const uint8_t *p, uint32_t n) {
    if (C.state == OPEN_) C.x.vtable->append(&C.x.vtable, p, n);
}
void cert_done(void) {
    if (C.state == OPEN_) C.x.vtable->end_cert(&C.x.vtable);
}
int cert_end(void) {
    if (C.state == OPEN_) {
        C.why = (uint8_t)C.x.vtable->end_chain(&C.x.vtable);
        C.state = C.why ? NO : GOOD;
    }
    return C.state == GOOD ? 0 : C.why ? C.why : CERT_NAME;
}
int cert_signed(int how, const uint8_t *text, uint32_t n, const uint8_t *sig, uint32_t len) {
    unsigned use = 0;
    uint8_t sum[64];
    br_hash_compat_context h;
    if (C.state != GOOD) return 0;
    const br_x509_pkey *k = C.x.vtable->get_pkey(&C.x.vtable, &use);
    if (!k || !(use & BR_KEYTYPE_SIGN)) return 0;
    const br_hash_class *kind = how == 0x0403 || how == 0x0804 ? &br_sha256_vtable : how == 0x0503 || how == 0x0805 ? &br_sha384_vtable : how == 0x0806 ? &br_sha512_vtable : NULL;
    if (!kind) return 0;                                                /* (the older RSA signature is only allowed in certificates) */
    kind->init(&h.vtable);
    kind->update(&h.vtable, text, n);
    kind->out(&h.vtable, sum);
    uint32_t size = how & 0x0800 ? 32 + 16 * (uint32_t)(how - 0x0804) : how == 0x0403 ? 32 : 48;
    if (how & 0x0800) return k->key_type == BR_KEYTYPE_RSA && br_rsa_i31_pss_vrfy(sig, len, kind, kind, sum, size, &k->key.rsa) == 1;
    return k->key_type == BR_KEYTYPE_EC && k->key.ec.curve == (how == 0x0403 ? BR_EC_secp256r1 : BR_EC_secp384r1) && br_ecdsa_i31_vrfy_asn1(&br_ec_prime_i31, sum, size, &k->key.ec, sig, len) == 1;
}
