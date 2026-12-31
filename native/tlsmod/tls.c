/* tls.c: the client's side of TLS 1.3 (RFC 8446). The numbers in brackets are its chapters. The encryption is Monocypher's (X25519, ChaCha20-Poly1305) and sha256.c,
 * who the server is says cert.c. Each message counts only in its own place: what comes at another time ends the connection. */
#include <string.h>
#include "../netmod/ssh.h"
#include "../netmod/monocypher/monocypher.h"
#include "tls.h"

enum { CHANGE = 20, ALERT, HANDSHAKE, DATA };                       /* records */
enum { CLIENT_HELLO = 1, SERVER_HELLO, TICKET = 4, EXTRAS = 8, CERTIFICATE = 11, CERT_REQUEST = 13, CERT_VERIFY = 15, FINISHED = 20, KEY_UPDATE = 24 };
#define RECORD 16384u
#define SUM 16u
#define SMALL 1024u                         /* a message that is looked at in one piece */

typedef struct { uint8_t secret[32], key[32], iv[12], on; uint64_t seq; } way;
static struct {
    uint8_t state, why, alert, closed;
    way up, down;
    sha256 hash;                            /* of all messages so far */
    uint8_t mine[32], session[32];
    uint8_t secret[32];                     /* where the next secrets come from (7.1) */
    uint32_t have;                          /* bytes in `in` */
    uint32_t at, many;                      /* data in `in` that nobody has read. Until then nothing more is taken */
    uint32_t wait;                          /* bytes in `out` */
    /* the message that comes; it can lie in several records, and a record can have several */
    uint32_t got, len;                      /* of it with its 4 bytes; its length without them */
    uint32_t list, item, extra;             /* of a certificate message: what is left of the list, of this certificate, of its extensions */
    uint8_t part, bytes, fill;
    uint32_t number;
    uint8_t msg[SMALL];
    uint8_t in[5 + RECORD + 256], out[1536];
} T;

static void over(int why) {
    if (T.state == TLS_OVER) return;
    int a = T.alert;
    tls_end();
    T.state = TLS_OVER;
    T.why = (uint8_t)why;
    T.alert = (uint8_t)a;
}

/* ---- keys (7.1) ---- */
static void hmac(uint8_t *to, const uint8_t *key, const uint8_t *a, uint32_t n, const uint8_t *b, uint32_t m) {
    sha256 s;
    uint8_t pad[64], h[32];
    for (int i = 0; i < 64; i++) pad[i] = (uint8_t)((i < 32 ? key[i] : 0) ^ 0x36);
    sha256_begin(&s);
    sha256_add(&s, pad, 64);
    sha256_add(&s, a, n);
    sha256_add(&s, b, m);
    sha256_end(&s, h);
    for (int i = 0; i < 64; i++) pad[i] ^= 0x36 ^ 0x5C;
    sha256_begin(&s);
    sha256_add(&s, pad, 64);
    sha256_add(&s, h, 32);
    sha256_end(&s, to);
    wipe(&s, sizeof s);
    wipe(pad, sizeof pad);
    wipe(h, sizeof h);
}

/* HKDF-Expand-Label: n bytes, at most 32; about: 32 bytes or NULL */
static void expand(uint8_t *to, const uint8_t *secret, const char *label, const uint8_t *about, uint32_t n) {
    uint8_t b[64], h[32];
    uint32_t k = (uint32_t)strlen(label), i = 3;
    b[0] = 0;
    b[1] = (uint8_t)n;
    b[2] = (uint8_t)(6 + k);
    memcpy(b + i, "tls13 ", 6);
    memcpy(b + i + 6, label, k);
    i += 6 + k;
    b[i++] = about ? 32 : 0;
    if (about) { memcpy(b + i, about, 32); i += 32; }
    hmac(h, secret, b, i, (const uint8_t *)"\1", 1);
    memcpy(to, h, n);
    wipe(h, sizeof h);
}

static void now(uint8_t *to) { sha256 s = T.hash; sha256_end(&s, to); }

static void turn(way *w) {                  /* the keys of its secret */
    expand(w->key, w->secret, "key", NULL, 32);
    expand(w->iv, w->secret, "iv", NULL, 12);
    w->seq = 0;
    w->on = 1;
}

/* the next step of the ladder: with x (32 bytes) in it */
static void step(const uint8_t *x) {
    static const uint8_t none[32] = {0};
    uint8_t h[32], salt[32];
    sha256 s;
    sha256_begin(&s);
    sha256_end(&s, h);
    if (T.state == TLS_HELLO) hmac(T.secret, none, none, 32, NULL, 0);       /* the first: there is no secret from an earlier visit */
    expand(salt, T.secret, "derived", h, 32);
    hmac(T.secret, salt, x ? x : none, 32, NULL, 0);
    wipe(salt, sizeof salt);
}

/* ---- records (5.2) ---- */
static void nonce(uint8_t *to, way *w) {
    memcpy(to, w->iv, 12);
    for (int i = 0; i < 8; i++) to[11 - i] ^= (uint8_t)(w->seq >> (8 * i));
    w->seq++;
}

static uint32_t room(void) { return sizeof T.out - T.wait; }

static int send(int kind, const uint8_t *p, uint32_t n) {
    uint8_t *q = T.out + T.wait;
    if (n + 5 + 1 + SUM > room()) return 0;
    memcpy(q + 5, p, n);
    q[0] = (uint8_t)kind;
    q[1] = 3;
    q[2] = 3;
    if (T.up.on) {
        crypto_aead_ctx c;
        uint8_t b[12];
        q[5 + n] = (uint8_t)kind;
        n += 1 + SUM;
        q[0] = DATA;
        q[3] = (uint8_t)(n >> 8);
        q[4] = (uint8_t)n;
        nonce(b, &T.up);
        crypto_aead_init_ietf(&c, T.up.key, b);
        crypto_aead_write(&c, q + 5, q + 5 + n - SUM, q, 5, q + 5, n - SUM);
        crypto_wipe(&c, sizeof c);
    } else { q[3] = (uint8_t)(n >> 8); q[4] = (uint8_t)n; }
    T.wait += 5 + n;
    return 1;
}

/* ---- our hello (4.1.2) ---- */
static uint8_t *two(uint8_t *p, uint32_t x) { p[0] = (uint8_t)(x >> 8); p[1] = (uint8_t)x; return p + 2; }
static uint8_t *add(uint8_t *p, const void *b, uint32_t n) { memcpy(p, b, n); return p + n; }

void tls_begin(const char *host) {
    /* ways to sign: ECDSA with P-256 and P-384, RSA-PSS; and in certificates also the old RSA */
    static const uint8_t ways[] = {0, 13, 0, 18, 0, 16, 4, 3, 5, 3, 8, 4, 8, 5, 8, 6, 4, 1, 5, 1, 6, 1}, versions[] = {0, 43, 0, 3, 2, 3, 4}, groups[] = {0, 10, 0, 4, 0, 2, 0, 29};
    uint32_t n = (uint32_t)strlen(host);
    uint8_t *m = T.msg, *p = m + 4, *q;
    tls_end();
    T.state = TLS_HELLO;
    sha256_begin(&T.hash);
    if (!n || n > 253) { over(TLS_LONG); return; }
    p = two(p, 0x0303);
    if (!tls_random(p, 32) || !tls_random(T.session, 32) || !tls_random(T.mine, 32)) { over(TLS_BROKEN); return; }
    p += 32;
    *p++ = 32;                              /* (nobody needs a session number any more; with one it looks like the old TLS to boxes on the way: D.4) */
    p = add(p, T.session, 32);
    p = add(p, "\0\2\x13\3\1\0", 6);        /* one cipher; no compression */
    q = p;
    p = two(two(two(two(p + 2, 0), n + 5), n + 3), 0);     /* the server's name (RFC 6066) */
    p[-1] = (uint8_t)(n >> 8);
    *p++ = (uint8_t)n;
    p[-3] = 0;
    p = add(p, host, n);
    p = add(add(add(p, groups, sizeof groups), ways, sizeof ways), versions, sizeof versions);
    p = two(two(two(two(two(p, 51), 38), 36), 29), 32);
    crypto_x25519_public_key(p, T.mine);
    p += 32;
    two(q, (uint32_t)(p - q) - 2);
    n = (uint32_t)(p - m);
    m[0] = CLIENT_HELLO;
    m[1] = 0;
    two(m + 2, n - 4);
    sha256_add(&T.hash, m, n);
    send(HANDSHAKE, m, n);
    cert_begin(host);
}

void tls_end(void) { wipe(&T, sizeof T); }

/* ---- the server's messages. m: the message with its 4 bytes, n: the length of both ---- */
static uint32_t get2(const uint8_t *p) { return (uint32_t)p[0] << 8 | p[1]; }

static void hello(const uint8_t *m, uint32_t n) {
    static const uint8_t again[32] = {0xCF, 0x21, 0xAD, 0x74, 0xE5, 0x9A, 0x61, 0x11, 0xBE, 0x1D, 0x8C, 0x02, 0x1E, 0x65, 0xB8, 0x91,
                                      0xC2, 0xA2, 0x11, 0x16, 0x7A, 0xBB, 0x8C, 0x5E, 0x07, 0x9E, 0x09, 0xE2, 0xC8, 0xA8, 0x33, 0x9C};
    const uint8_t *key = NULL;
    int version = 0;
    if (n < 4 + 2 + 32 + 1 || get2(m + 4) != 0x0303) { over(TLS_ODD); return; }
    uint32_t at = 39 + m[38];
    if (m[38] > 32 || n < at + 3) { over(TLS_ODD); return; }
    uint32_t cipher = get2(m + at);
    if (m[at + 2]) { over(TLS_ODD); return; }
    at += 3;
    if (n == at) { over(TLS_OLD); return; }                     /* (before TLS 1.3 there need not be any extensions) */
    if (n < at + 2 || get2(m + at) != n - at - 2) { over(TLS_ODD); return; }
    for (at += 2; at < n; ) {
        if (n - at < 4) { over(TLS_ODD); return; }
        uint32_t what = get2(m + at), k = get2(m + at + 2);
        at += 4;
        if (k > n - at) { over(TLS_ODD); return; }
        if (what == 43) {
            if (k != 2 || version || get2(m + at) != 0x0304) { over(TLS_ODD); return; }
            version = 1;
        } else if (what == 51) {
            if (key) { over(TLS_ODD); return; }
            key = m + at;
            if (k != 36 || get2(key) != 29 || get2(key + 2) != 32) key = m;       /* (looked at below) */
        }
        at += k;
    }
    if (!version) { over(TLS_OLD); return; }
    if (!memcmp(m + 6, again, 32)) { over(TLS_WANTS); return; }
    if (m[38] != 32 || memcmp(m + 39, T.session, 32) || cipher != 0x1303 || !key || key == m) { over(TLS_ODD); return; }
    uint8_t x[32], h[32], zero = 0;
    crypto_x25519(x, T.mine, key + 4);
    wipe(T.mine, 32);
    for (int i = 0; i < 32; i++) zero |= x[i];
    if (!zero) { over(TLS_ODD); return; }
    step(x);
    T.state = TLS_EXTRAS;
    wipe(x, 32);
    now(h);
    expand(T.up.secret, T.secret, "c hs traffic", h, 32);
    expand(T.down.secret, T.secret, "s hs traffic", h, 32);
    turn(&T.down);
    turn(&T.up);
}

/* Finished (4.4.4): the sum over all messages before it, with a key of that side's secret */
static void finish(uint8_t *to, const uint8_t *secret) {
    uint8_t k[32], h[32];
    expand(k, secret, "finished", NULL, 32);
    now(h);
    hmac(to, k, h, 32, NULL, 0);
    wipe(k, 32);
}

static void finished(const uint8_t *m, uint32_t n) {
    uint8_t b[36], h[32], up[32];
    finish(b, T.down.secret);
    if (n != 36) { over(TLS_ODD); return; }
    if (!same(b, m + 4, 32)) { over(TLS_FORGED); return; }
    sha256_add(&T.hash, m, n);
    now(h);                                 /* what the keys of the data depend on: up to here */
    memcpy(b, "\x14\0\0\x20", 4);
    finish(b + 4, T.up.secret);
    step(NULL);
    expand(up, T.secret, "c ap traffic", h, 32);
    expand(T.down.secret, T.secret, "s ap traffic", h, 32);
    turn(&T.down);
    T.up.on = 0;
    if (!send(CHANGE, (const uint8_t *)"\1", 1)) { over(TLS_LONG); return; }      /* (means nothing, as the session number: D.4) */
    T.up.on = 1;
    if (!send(HANDSHAKE, b, 36)) { over(TLS_LONG); return; }
    memcpy(T.up.secret, up, 32);
    turn(&T.up);
    wipe(up, 32);
    wipe(T.secret, 32);
    T.state = TLS_OPEN;
}

static void verify(const uint8_t *m, uint32_t n) {
    static const char what[34] = "TLS 1.3, server CertificateVerify";
    uint8_t b[130];
    if (n < 8 || get2(m + 6) != n - 8) { over(TLS_ODD); return; }
    memset(b, ' ', 64);
    memcpy(b + 64, what, 34);
    now(b + 98);
    if (!cert_signed((int)get2(m + 4), b, 130, m + 8, n - 8)) { over(TLS_FORGED); return; }
    T.state = TLS_FINISH;
}

static void next(way *w) {                  /* 7.2 */
    uint8_t s[32];
    expand(s, w->secret, "traffic upd", NULL, 32);
    memcpy(w->secret, s, 32);
    wipe(s, 32);
    turn(w);
}

/* a whole small message. last: nothing came after it in its record */
static void message(const uint8_t *m, uint32_t n, int last) {
    int kind = m[0];
    if (T.state == TLS_HELLO && kind == SERVER_HELLO) {
        if (!last) { over(TLS_ODD); return; }                   /* (what comes next has other keys) */
        sha256_add(&T.hash, m, n);
        hello(m, n);
    } else if (T.state == TLS_EXTRAS && kind == EXTRAS) {
        if (n < 6 || get2(m + 4) != n - 6) { over(TLS_ODD); return; }
        sha256_add(&T.hash, m, n);
        T.state = TLS_CERT;
    } else if (T.state == TLS_CERT && kind == CERT_REQUEST) over(TLS_WANTS);
    else if (T.state == TLS_VERIFY && kind == CERT_VERIFY) {
        verify(m, n);
        if (T.state == TLS_FINISH) sha256_add(&T.hash, m, n);
    } else if (T.state == TLS_FINISH && kind == FINISHED) {
        if (!last) { over(TLS_ODD); return; }
        finished(m, n);
    } else if (T.state == TLS_OPEN && kind == KEY_UPDATE) {
        if (!last || n != 5 || m[4] > 1) { over(TLS_ODD); return; }
        next(&T.down);
        if (m[4] && !T.closed) {
            if (!send(HANDSHAKE, (const uint8_t *)"\x18\0\0\1\0", 5)) { over(TLS_LONG); return; }
            next(&T.up);
        }
    } else over(TLS_ODD);
}

/* the certificates (4.4.2), as they come: a byte 0, the length of the list (3), then each: length (3), it, the length of its extensions (2), these */
static void certificates(const uint8_t *p, uint32_t n) {
    while (n) {
        if (T.part == 3 || T.part == 5) {                       /* a certificate, or what is not looked at */
            uint32_t *left = T.part == 3 ? &T.item : &T.extra, k = n < *left ? n : *left;
            if (T.part == 3) cert_add(p, k);
            p += k;
            n -= k;
            *left -= k;
            if (!*left) {
                if (T.part == 3) cert_done();
                T.part = T.part == 3 ? 4 : 2;
            }
            continue;
        }
        static const uint8_t size[5] = {1, 3, 3, 0, 2};
        if (T.part == 2 && !T.fill && !T.list) { over(TLS_ODD); return; }       /* more than the list had */
        T.number = T.number << 8 | *p++;
        n--;
        if (++T.fill < size[T.part]) continue;
        uint32_t x = T.number;
        T.fill = 0;
        T.number = 0;
        if (T.part == 0) {
            if (x) { over(TLS_ODD); return; }
            T.part = 1;
        } else if (T.part == 1) {
            if (x != T.len - 4 || !x) { over(TLS_ODD); return; }
            T.list = x;
            T.part = 2;
        } else if (T.part == 2) {
            if (!x || T.list < 5 || x > T.list - 5) { over(TLS_ODD); return; }
            T.list -= 5 + x;
            T.item = x;
            cert_next(x);
            T.part = 3;
        } else {
            if (x > T.list) { over(TLS_ODD); return; }
            T.list -= x;
            T.extra = x;
            T.part = x ? 5 : 2;
        }
    }
}

static void handshake(const uint8_t *p, uint32_t n) {
    if (!n) { over(TLS_ODD); return; }
    while (n && T.state != TLS_OVER) {
        if (T.got < 4) {
            T.msg[T.got++] = *p++;
            n--;
            if (T.got < 4) continue;
            T.len = (uint32_t)T.msg[1] << 16 | get2(T.msg + 2);
            int kind = T.msg[0];
            if (kind == CERTIFICATE && T.state == TLS_CERT) {
                T.part = T.fill = 0;
                T.number = T.list = 0;
                if (T.len < 4) { over(TLS_ODD); return; }
                sha256_add(&T.hash, T.msg, 4);
            } else if (kind == TICKET && T.state == TLS_OPEN) {
                if (T.len > RECORD) { over(TLS_LONG); return; }
            } else if (T.len > SMALL - 4) { over(TLS_LONG); return; }
            if (T.len) continue;
        }
        uint32_t left = T.len + 4 - T.got, k = n < left ? n : left;
        int kind = T.msg[0];
        if (kind == CERTIFICATE && T.state == TLS_CERT) {
            sha256_add(&T.hash, p, k);
            certificates(p, k);
            if (T.state == TLS_OVER) return;
        } else if (kind != TICKET || T.state != TLS_OPEN) memcpy(T.msg + T.got, p, k);
        T.got += k;
        p += k;
        n -= k;
        if (T.got < T.len + 4) return;
        T.got = 0;
        if (kind == CERTIFICATE && T.state == TLS_CERT) {
            if (T.part != 2 || T.fill || T.list) { over(TLS_ODD); return; }
            int why = cert_end();
            if (why) { over(TLS_CERTIFICATE + why); return; }
            T.state = TLS_VERIFY;
        } else if (kind != TICKET || T.state != TLS_OPEN) message(T.msg, T.len + 4, !n);
    }
}

/* a whole record is in `in`: n bytes after its 5 */
static void record(uint32_t n) {
    uint8_t *p = T.in + 5;
    int kind = T.in[0];
    if (kind == CHANGE && T.state < TLS_OPEN) {                 /* (means nothing: 5) */
        if (n != 1 || *p != 1 || T.got) over(TLS_ODD);
        return;
    }
    if (T.down.on) {
        crypto_aead_ctx c;
        uint8_t b[12];
        if (kind != DATA || n < SUM + 1) { over(TLS_ODD); return; }
        n -= SUM;
        nonce(b, &T.down);
        crypto_aead_init_ietf(&c, T.down.key, b);
        int bad = crypto_aead_read(&c, p, p + n, T.in, 5, p, n);
        crypto_wipe(&c, sizeof c);
        if (bad) { over(TLS_FORGED); return; }
        while (n && !p[n - 1]) n--;                             /* (it may be longer than it is) */
        if (!n) { over(TLS_ODD); return; }
        kind = p[--n];
    }
    if (n > RECORD) { over(TLS_LONG); return; }
    if (T.got && kind != HANDSHAKE) { over(TLS_ODD); return; }     /* (nothing in between: 5.1) */
    if (kind == HANDSHAKE) handshake(p, n);
    else if (kind == ALERT) {
        if (n != 2) { over(TLS_ODD); return; }
        T.alert = p[1];
        if (!p[1] && T.state == TLS_OPEN) T.state = TLS_DONE;
        else over(T.state == TLS_HELLO && (p[1] == 40 || p[1] == 70 || p[1] == 71) ? TLS_OLD : TLS_REFUSED);
    } else if (kind == DATA && T.state == TLS_OPEN) {
        T.at = 5;
        T.many = n;
    } else over(TLS_ODD);
}

uint32_t tls_in(const uint8_t *p, uint32_t n) {
    uint32_t took = 0;
    while (took < n) {
        if (T.state == TLS_NONE || T.state >= TLS_DONE || T.many || room() < 200) break;        /* (an answer needs room) */
        uint32_t need = 5;
        if (T.have >= 5) need += get2(T.in + 3);
        uint32_t k = need - T.have;
        if (k > n - took) k = n - took;
        memcpy(T.in + T.have, p + took, k);
        T.have += k;
        took += k;
        if (T.have < 5) continue;
        if (T.have == 5) {
            uint32_t len = get2(T.in + 3);
            if (T.in[0] < CHANGE || T.in[0] > DATA || T.in[1] != 3) { over(T.state == TLS_HELLO ? TLS_NOT_TLS : TLS_ODD); break; }
            if (len > RECORD + 256) { over(TLS_LONG); break; }
            if (!len) { over(TLS_ODD); break; }
            continue;
        }
        if (T.have < need) continue;
        T.have = 0;
        record(need - 5);
    }
    return took;
}

uint32_t tls_out(const uint8_t **p) { *p = T.out; return T.wait; }
void tls_sent(uint32_t n) {
    if (n > T.wait) n = T.wait;
    T.wait -= n;
    memmove(T.out, T.out + n, T.wait);
}
int tls_state(void) { return T.state; }
int tls_why(void) { return T.why; }
int tls_alert(void) { return T.alert; }

int tls_read(uint8_t *to, uint32_t n) {
    if (n > T.many) n = T.many;
    memcpy(to, T.in + T.at, n);
    T.at += n;
    T.many -= n;
    return (int)n;
}

int tls_write(const uint8_t *p, uint32_t n) {
    uint32_t k = room();
    if (T.state != TLS_OPEN || T.closed || k < 300) return 0;       /* (200 are kept for answers) */
    k -= 200 + 5 + 1 + SUM;
    if (n > k) n = k;
    return n && send(DATA, p, n) ? (int)n : 0;
}

void tls_close(void) {
    if (T.state == TLS_OPEN && !T.closed && send(ALERT, (const uint8_t *)"\1\0", 2)) T.closed = 1;
}
