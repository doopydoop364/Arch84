/* ssh.c: the client's side of SSH (RFC 4252 to 4254). One of each kind and nothing to fall back to: curve25519-sha256 (RFC 8731), ssh-ed25519, chacha20-poly1305@openssh.com,
 * and the strict key exchange where the server has it (against Terrapin: OpenSSH's PROTOCOL, 1.10). Everything the server sends is checked here before anybody uses it. */
#include <string.h>
#include "link.h"
#include "ssh.h"
#include "monocypher/monocypher.h"
#include "monocypher/monocypher-ed25519.h"

#define ROOM 4096u              /* the longest message we take. (The list of what a server can: 1.1 KB from OpenSSH 10) */
#define SUM 16u
enum { DISCONNECT = 1, IGNORE, UNIMPLEMENTED, DEBUG, SERVICE_REQUEST, SERVICE_ACCEPT, EXT_INFO, KEXINIT = 20, NEWKEYS, ECDH_INIT = 30, ECDH_REPLY,
       USERAUTH_REQUEST = 50, USERAUTH_FAILURE, USERAUTH_SUCCESS, USERAUTH_BANNER, USERAUTH_60 = 60, GLOBAL_REQUEST = 80, REQUEST_SUCCESS, REQUEST_FAILURE,
       CHANNEL_OPEN = 90, OPEN_CONFIRMATION, OPEN_FAILURE, WINDOW_ADJUST, CHANNEL_DATA, EXTENDED_DATA, CHANNEL_EOF, CHANNEL_CLOSE, CHANNEL_REQUEST, CHANNEL_SUCCESS, CHANNEL_FAILURE };
#define WINDOW 16000u           /* so much may be on its way to us */
#define PIECE 4000u             /* and so much in one message: with its head and padding it fits into ROOM */
#define US "SSH-2.0-Arch84"
static const char KEX[] = "curve25519-sha256,curve25519-sha256@libssh.org,kex-strict-c-v00@openssh.com", HOST[] = "ssh-ed25519", CIPHER[] = "chacha20-poly1305@openssh.com";

typedef struct { uint8_t key[64]; uint32_t seq; uint8_t on; } way;      /* key: 32 bytes for the message, 32 for its length */
static struct {
    uint8_t state, why;
    uint8_t strict, asked, skip, step;      /* asked: our KEXINIT is out; skip: the server's guess was wrong, its next message does not count */
    uint8_t known;                          /* there is a session (id) and a key of the server that somebody trusts */
    way up, down;
    uint32_t len;                           /* of the message that comes, 0: not known yet */
    uint32_t have, wait;                    /* bytes in `in`, in `out` */
    uint8_t secret[32], mine[32];           /* for this exchange only */
    uint8_t id[32], host[32], next[2][64];  /* next: the keys that NEWKEYS turns on, up and down */
    sha256 hash, lines;                     /* of the exchange, so far; of both first lines, which each exchange begins with */
    uint8_t talks, fails;                   /* keyboard-interactive: 1 begun, 2 its question is in `asks`, 3 answered; how often it said no */
    char asks[64];
    uint8_t ways, tty, shell, ate, kind;    /* tty: 1 wanted, 2 asked for; ate: we said that nothing more comes; kind: of what waits to be read */
    uint16_t columns, rows;
    int32_t exit;
    uint32_t theirs, window, piece;         /* the server's number of the channel, how much it still takes, and at once */
    uint32_t mine_left;                     /* how much it may still send */
    uint32_t at, many;                      /* output in `in` that nobody has read. Until then nothing more is taken from the server */
    char command[256];
    uint8_t in[ROOM], out[1536];
} S;

static uint32_t get(const uint8_t *p) { return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3]; }
static void put(uint8_t *p, uint32_t x) { p[0] = (uint8_t)(x >> 24); p[1] = (uint8_t)(x >> 16); p[2] = (uint8_t)(x >> 8); p[3] = (uint8_t)x; }

static void over(int why) {
    if (S.state == SSH_OVER) return;
    ssh_end();
    S.state = SSH_OVER;
    S.why = (uint8_t)why;
}

static void hash_string(sha256 *h, const void *p, uint32_t n) {
    uint8_t b[4];
    put(b, n);
    sha256_add(h, b, 4);
    sha256_add(h, p, n);
}

/* ---- messages ---- */
static void box(way *w, const uint8_t *key, uint8_t *to, const uint8_t *from, uint32_t n, uint64_t block) {
    uint8_t nonce[8] = {0};
    put(nonce + 4, w->seq);
    crypto_chacha20_djb(to, from, n, key, nonce, block);
}

/* the sum over n bytes at p, which are encrypted: first the length */
static void sum(way *w, uint8_t *to, const uint8_t *p, uint32_t n) {
    uint8_t once[32];
    box(w, w->key, once, NULL, 32, 0);
    crypto_poly1305(to, p, n, once);
    wipe(once, 32);
}

/* one message out: what write() has put behind `out` + wait + 5 */
static uint8_t *write(void) { return S.out + S.wait + 5; }

static int send(uint32_t n) {
    uint8_t *p = S.out + S.wait;
    uint32_t pad = 8 - ((S.up.on ? 1 : 5) + n) % 8;
    if (pad < 4) pad += 8;
    p[4] = (uint8_t)pad;
    put(p, 1 + n + pad);
    if (S.state == SSH_OVER || S.up.seq == 0xFFFFFFFFu || !link_random(p + 5 + n, pad)) { over(SSH_ODD); return 0; }
    n += 5 + pad;
    if (S.up.on) {
        box(&S.up, S.up.key + 32, p, p, 4, 0);
        box(&S.up, S.up.key, p + 4, p + 4, n - 4, 1);
        sum(&S.up, p + n, p, n);
        n += SUM;
    }
    S.up.seq++;
    S.wait += n;
    return 1;
}

static uint8_t *add(uint8_t *p, const void *s, uint32_t n) { put(p, n); memcpy(p + 4, s, n); return p + 4 + n; }

/* ---- the keys ---- */
static void offer(void) {
    uint8_t *m = write(), *p = m;
    *p++ = KEXINIT;
    if (!link_random(p, 16)) { over(SSH_ODD); return; }
    p += 16;
    p = add(p, KEX, sizeof KEX - 1);
    p = add(p, HOST, sizeof HOST - 1);
    p = add(p, CIPHER, sizeof CIPHER - 1);
    p = add(p, CIPHER, sizeof CIPHER - 1);
    for (int i = 0; i < 2; i++) p = add(p, "hmac-sha2-256", 13);        /* (not used: that cipher has its own) */
    for (int i = 0; i < 2; i++) p = add(p, "none", 4);
    for (int i = 0; i < 2; i++) p = add(p, "", 0);
    memset(p, 0, 5);
    p += 5;
    hash_string(&S.hash, m, (uint32_t)(p - m));
    S.asked = (uint8_t)send((uint32_t)(p - m));
}

/* is `name` one of the n bytes "a,b,c"? 1: the first, 2: a later one */
static int among(const uint8_t *p, uint32_t n, const char *name) {
    uint32_t k = (uint32_t)strlen(name), at = 0;
    for (uint32_t i = 0; i <= n; i++) {
        if (i < n && p[i] != ',') continue;
        if (i - at == k && !memcmp(p + at, name, k)) return at ? 2 : 1;
        at = i + 1;
    }
    return 0;
}

static void theirs(const uint8_t *m, uint32_t n) {
    static const char *const need[8] = {"curve25519-sha256", HOST, CIPHER, CIPHER, NULL, NULL, "none", "none"};
    uint32_t at = 17;
    int first = 1, bad = 0;
    for (int i = 0; i < 10; i++) {
        if (n < at + 4 || get(m + at) > n - at - 4) { over(SSH_ODD); return; }
        uint32_t k = get(m + at);
        const uint8_t *p = m + at + 4;
        at += 4 + k;
        if (i > 7 || !need[i]) continue;
        int r = among(p, k, need[i]);
        if (i < 2 && r != 1) first = 0;
        if (!i) {
            if (!r) r = among(p, k, "curve25519-sha256@libssh.org");
            if (!S.known && among(p, k, "kex-strict-s-v00@openssh.com")) S.strict = 1;
        }
        bad |= !r;
    }
    if (n < at + 5) { over(SSH_ODD); return; }
    if (bad) { over(SSH_OLD); return; }
    if (S.strict && !S.known && S.down.seq != 1) { over(SSH_ODD); return; }     /* (something came before it) */
    S.skip = m[at] && !first;
    if (!S.asked) offer();
    hash_string(&S.hash, m, n);
    if (!link_random(S.secret, 32)) { over(SSH_ODD); return; }
    crypto_x25519_public_key(S.mine, S.secret);
    uint8_t *q = write();
    if (S.state == SSH_OVER) return;
    q[0] = ECDH_INIT;
    add(q + 1, S.mine, 32);
    if (send(37)) S.step = ECDH_REPLY;
}

/* K as the hash wants it: a number without zeros in front, and never one that looks negative */
static void hash_secret(sha256 *h, const uint8_t *k) {
    uint8_t b[33];
    uint32_t i = 0;
    b[0] = 0;
    memcpy(b + 1, k, 32);
    while (i < 32 && !b[i + 1]) i++;
    if (i < 32 && !(b[i + 1] & 0x80)) i++;
    hash_string(h, b + i, 33 - i);
    wipe(b, sizeof b);
}

static void derive(uint8_t *to, const uint8_t *k, const uint8_t *h, char letter) {
    for (int i = 0; i < 2; i++) {
        sha256 x;
        sha256_begin(&x);
        hash_secret(&x, k);
        sha256_add(&x, h, 32);
        if (!i) { sha256_add(&x, &letter, 1); sha256_add(&x, S.id, 32); }
        else sha256_add(&x, to, 32);
        sha256_end(&x, to + 32 * i);
        wipe(&x, sizeof x);
    }
}

static void agree(void) {
    uint8_t *q = write();
    q[0] = NEWKEYS;
    if (!send(1)) return;
    memcpy(S.up.key, S.next[0], 64);
    S.up.on = 1;
    if (S.strict) S.up.seq = 0;
    S.step = NEWKEYS;
}

/* K_S, Q_S and the signature of the hash: string (string "ssh-ed25519", string key), string 32 bytes, string (string "ssh-ed25519", string 64 bytes) */
static void reply(const uint8_t *m, uint32_t n) {
    static const uint8_t kind[15] = {0, 0, 0, 11, 's', 's', 'h', '-', 'e', 'd', '2', '5', '5', '1', '9'};
    if (n != 179 || get(m + 1) != 51 || memcmp(m + 5, kind, 15) || get(m + 20) != 32 || get(m + 56) != 32 || get(m + 92) != 83 || memcmp(m + 96, kind, 15) || get(m + 111) != 64) { over(SSH_ODD); return; }
    static const uint8_t zero[32];
    uint8_t k[32], h[32];
    crypto_x25519(k, S.secret, m + 60);
    wipe(S.secret, 32);
    hash_string(&S.hash, m + 5, 51);
    hash_string(&S.hash, S.mine, 32);
    hash_string(&S.hash, m + 60, 32);
    hash_secret(&S.hash, k);
    sha256_end(&S.hash, h);
    if (same(k, zero, 32) || crypto_ed25519_check(m + 115, m + 24, h, 32) || (S.known && !same(S.host, m + 24, 32))) { wipe(k, 32); over(SSH_FORGED); return; }
    if (!S.known) memcpy(S.id, h, 32);
    memcpy(S.host, m + 24, 32);
    derive(S.next[0], k, h, 'C');
    derive(S.next[1], k, h, 'D');
    wipe(k, 32);
    S.step = 0;
    if (S.known) agree();
    else S.state = SSH_ASKS;                /* (nothing is taken from the server until ssh_trust) */
}

static void turned(void) {
    memcpy(S.down.key, S.next[1], 64);
    wipe(S.next, sizeof S.next);
    S.down.on = 1;
    if (S.strict) S.down.seq = 0;
    S.step = S.asked = 0;
    S.hash = S.lines;                       /* for the next time */
    if (S.known) return;
    S.known = 1;
    uint8_t *q = write();
    q[0] = SERVICE_REQUEST;
    add(q + 1, "ssh-userauth", 12);
    if (send(17)) S.state = SSH_OPENS;
}

/* ---- who we are (RFC 4252) ---- */
static uint8_t *text(uint8_t *p, const char *s) { return add(p, s, (uint32_t)strlen(s)); }

/* may something of ours go out now? Not while the keys change */
static int now(int state) { return S.state == state && !S.step && !S.asked && S.wait <= sizeof S.out - 600; }

/* the others: "none", which only makes the server say what it takes, and "keyboard-interactive" (RFC 4256): the server asks */
static int bare(const char *user, const char *way, uint32_t zeros) {
    if (!now(SSH_READY) || S.talks || strlen(user) > 64) return 0;
    uint8_t *m = write(), *p = m;
    *p++ = USERAUTH_REQUEST;
    p = text(text(text(p, user), "ssh-connection"), way);
    memset(p, 0, zeros);                    /* (a language and the names of ways: empty) */
    if (!send((uint32_t)(p - m) + zeros)) return 0;
    S.state = SSH_SIGNS;
    return 1;
}
int ssh_none(const char *user) { return bare(user, "none", 0); }
int ssh_talk(const char *user) { return bare(user, "keyboard-interactive", 8) && (S.talks = 1); }
const char *ssh_question(void) { return S.state == SSH_READY && S.talks == 2 ? S.asks : NULL; }

/* name, instruction, language, how many questions, then each with its length and "may be seen". One is shown; more at once get empty answers (nobody does that) */
static void question(const uint8_t *m, uint32_t n) {
    uint32_t at = 1, k;
    for (int i = 0; i < 3; i++, at += k) {
        if (n - at < 4) { over(SSH_ODD); return; }
        k = get(m + at);
        at += 4;
        if (k > n - at) { over(SSH_ODD); return; }
    }
    if (n - at < 4) { over(SSH_ODD); return; }
    uint32_t many = get(m + at);
    at += 4;
    if (many == 1) {
        if (n - at < 5 || get(m + at) != n - at - 5) { over(SSH_ODD); return; }
        k = n - at - 5;
        if (k > sizeof S.asks - 1) k = sizeof S.asks - 1;
        for (uint32_t i = 0; i < k; i++) S.asks[i] = (char)(m[at + 4 + i] >= 32 && m[at + 4 + i] < 127 ? m[at + 4 + i] : ' ');
        S.asks[k] = 0;
        S.talks = 2;
        S.state = SSH_READY;
        return;
    }
    if (many > 8) { over(SSH_ODD); return; }
    uint8_t *q = write();
    q[0] = USERAUTH_60 + 1;
    put(q + 1, many);
    memset(q + 5, 0, 4 * many);
    send(5 + 4 * many);
}

int ssh_password(const char *user, const char *password) {
    if (!now(SSH_READY) || strlen(user) > 64 || strlen(password) > 128) return 0;
    if (S.talks == 2) {                     /* an answer */
        uint8_t *m = write();
        m[0] = USERAUTH_60 + 1;
        put(m + 1, 1);
        if (!send((uint32_t)(text(m + 5, password) - m))) return 0;
        S.talks = 3;
        S.state = SSH_SIGNS;
        return 1;
    }
    uint8_t *m = write(), *p = m;
    *p++ = USERAUTH_REQUEST;
    p = text(text(text(p, user), "ssh-connection"), "password");
    *p++ = 0;
    p = text(p, password);
    if (!send((uint32_t)(p - m))) return 0;
    S.state = SSH_SIGNS;
    return 1;
}

int ssh_key(const char *user, const uint8_t *key) {
    if (!now(SSH_READY) || S.talks || strlen(user) > 64) return 0;
    uint8_t b[36 + 220], sig[64], *m = write(), *p = b + 36;
    *p++ = USERAUTH_REQUEST;
    p = text(text(text(p, user), "ssh-connection"), "publickey");
    *p++ = 1;
    p = text(p, HOST);
    put(p, 51);
    p = add(text(p + 4, HOST), key + 32, 32);
    add(b, S.id, 32);                       /* what is signed: the session, then the message so far */
    crypto_ed25519_sign(sig, key, b, (size_t)(p - b));
    uint32_t n = (uint32_t)(p - b) - 36;
    memcpy(m, b + 36, n);
    put(m + n, 83);
    p = add(text(m + n + 4, HOST), sig, 64);
    if (!send((uint32_t)(p - m))) return 0;
    S.state = SSH_SIGNS;
    return 1;
}

int ssh_ways(void) { return S.ways; }
int ssh_fails(void) { return S.fails; }

/* ---- the program there (RFC 4254): one channel, our number is 0 ---- */
int ssh_run(const char *command, int columns, int rows) {
    if (!now(SSH_IN) || (command && strlen(command) >= sizeof S.command)) return 0;
    S.shell = !command;
    if (command) strcpy(S.command, command);
    S.tty = columns > 0;
    S.columns = (uint16_t)columns;
    S.rows = (uint16_t)rows;
    S.exit = -1;
    S.mine_left = WINDOW;
    uint8_t *m = write();
    m[0] = CHANNEL_OPEN;
    uint8_t *p = text(m + 1, "session");
    put(p, 0);
    put(p + 4, WINDOW);
    put(p + 8, PIECE);
    if (!send((uint32_t)(p + 12 - m))) return 0;
    S.state = SSH_STARTS;
    return 1;
}

static uint8_t *channel(int kind) { uint8_t *m = write(); m[0] = (uint8_t)kind; put(m + 1, S.theirs); return m + 5; }

/* the terminal, then the program: each waits for its yes */
static void start(void) {
    uint8_t *m = write(), *p = channel(CHANNEL_REQUEST);
    if (S.tty == 1) {
        p = text(p, "pty-req");
        *p++ = 1;
        p = text(p, "dumb");
        put(p, S.columns); put(p + 4, S.rows); put(p + 8, 0); put(p + 12, 0);
        p = add(p + 16, "", 1);             /* modes: none (a zero ends them) */
        S.tty = 2;
    } else {
        p = text(p, S.shell ? "shell" : "exec");
        *p++ = 1;
        if (!S.shell) p = text(p, S.command);
        S.tty = 0;
    }
    send((uint32_t)(p - m));
}

int ssh_read(uint8_t *to, uint32_t n, int *kind) {
    *kind = S.kind;
    if (n > S.many) n = S.many;
    memcpy(to, S.in + S.at, n);
    S.at += n;
    S.many -= n;
    if (n && !S.many && S.mine_left < WINDOW / 2 && S.state == SSH_RUNS) {
        uint8_t *p = channel(WINDOW_ADJUST);        /* (there is room: ssh_in left it when it took that message) */
        put(p, WINDOW - S.mine_left);
        if (send(9)) S.mine_left = WINDOW;
    }
    return (int)n;
}

int ssh_write(const uint8_t *p, uint32_t n) {
    if (!now(SSH_RUNS) || S.ate) return 0;
    if (n > 512) n = 512;
    if (n > S.window) n = S.window;
    if (n > S.piece) n = S.piece;
    if (!n) return 0;
    add(channel(CHANNEL_DATA), p, n);
    if (!send(9 + n)) return 0;
    S.window -= n;
    return (int)n;
}

int ssh_eof(void) {
    if (!now(SSH_RUNS) || S.ate) return 0;
    channel(CHANNEL_EOF);
    S.ate = 1;
    return send(5);
}

int ssh_exit(void) { return S.exit; }

static int is(const uint8_t *m, uint32_t n, uint32_t at, const char *s) {
    uint32_t k = (uint32_t)strlen(s);
    return n >= at + 4 + k && get(m + at) == k && !memcmp(m + at + 4, s, k);
}

static void session(const uint8_t *m, uint32_t n) {
    int kind = m[0];
    if (kind == GLOBAL_REQUEST) {           /* (OpenSSH tells its other keys that way) */
        if (n < 6 || get(m + 1) > n - 6) { over(SSH_ODD); return; }
        if (m[5 + get(m + 1)]) { write()[0] = REQUEST_FAILURE; send(1); }
        return;
    }
    if (kind < CHANNEL_OPEN || kind > CHANNEL_FAILURE) { over(SSH_ODD); return; }
    if (kind == CHANNEL_OPEN) {             /* we let nobody in */
        if (n < 9 || get(m + 1) > n - 9) { over(SSH_ODD); return; }
        uint8_t *q = write();
        q[0] = OPEN_FAILURE;
        memcpy(q + 1, m + 5 + get(m + 1), 4);
        put(q + 5, 1);
        add(add(q + 9, "", 0), "", 0);
        send(17);
        return;
    }
    if (n < 5 || get(m + 1) || (S.state != SSH_STARTS && S.state != SSH_RUNS)) { over(SSH_ODD); return; }
    if (S.state == SSH_STARTS && S.piece == 0) {
        if (kind == OPEN_FAILURE) { over(SSH_CANNOT); return; }
        if (kind != OPEN_CONFIRMATION || n < 17 || !get(m + 13)) { over(SSH_ODD); return; }
        S.theirs = get(m + 5);
        S.window = get(m + 9);
        S.piece = get(m + 13);
        start();
        return;
    }
    if (kind == WINDOW_ADJUST) {
        if (n != 9 || get(m + 5) > 0xFFFFFFFFu - S.window) { over(SSH_ODD); return; }
        S.window += get(m + 5);
    } else if (kind == CHANNEL_SUCCESS && S.state == SSH_STARTS) {
        if (S.tty) { S.tty = 0; start(); }
        else S.state = SSH_RUNS;
    } else if (kind == CHANNEL_FAILURE && S.state == SSH_STARTS) over(SSH_CANNOT);
    else if (kind == CHANNEL_DATA || kind == EXTENDED_DATA) {
        uint32_t at = kind == CHANNEL_DATA ? 5 : 9;
        if (n < at + 4 || get(m + at) != n - at - 4 || n - at - 4 > S.mine_left) { over(SSH_ODD); return; }
        S.many = n - at - 4;
        S.mine_left -= S.many;
        S.at = (uint32_t)(m - S.in) + at + 4;
        S.kind = kind != CHANNEL_DATA;
    } else if (kind == CHANNEL_REQUEST) {
        if (n < 10 || get(m + 5) > n - 10) { over(SSH_ODD); return; }
        uint32_t at = 9 + get(m + 5);
        if (is(m, n, 5, "exit-status") && n == at + 5) S.exit = (int32_t)(get(m + at + 1) & 0x7FFFFFFF);
        else if (m[at]) { channel(CHANNEL_FAILURE); send(5); }
    } else if (kind == CHANNEL_CLOSE) {
        if (S.state == SSH_STARTS) { over(SSH_CANNOT); return; }
        channel(CHANNEL_CLOSE);
        if (send(5)) S.state = SSH_DONE;
    } else if (kind != CHANNEL_EOF) over(SSH_ODD);
}

/* ---- what comes ---- */
static void message(const uint8_t *m, uint32_t n) {
    int kind = m[0], first = !S.known;
    if (S.skip && kind >= 30 && kind < 50) { S.skip = 0; return; }
    if (kind == DISCONNECT) { over(SSH_LEFT); return; }
    if (kind == KEXINIT && !S.step) { theirs(m, n); return; }
    if (S.step) {
        if (kind == S.step && kind == ECDH_REPLY) { reply(m, n); return; }
        if (kind == S.step && kind == NEWKEYS && n == 1) { turned(); return; }
        if (kind >= 20 || (first && S.strict)) { over(SSH_ODD); return; }
    } else if (first) { if (kind >= 20) over(SSH_ODD); return; }
    if (kind == IGNORE || kind == DEBUG || kind == UNIMPLEMENTED || kind == EXT_INFO) return;
    if (kind == SERVICE_ACCEPT && S.state == SSH_OPENS) { S.state = SSH_READY; return; }
    if (kind == USERAUTH_BANNER && S.state < SSH_IN) return;
    if (S.state == SSH_SIGNS) {
        if (kind == USERAUTH_SUCCESS && n == 1) { S.state = SSH_IN; return; }
        if (kind == USERAUTH_FAILURE && n >= 6 && get(m + 1) == n - 6) {
            S.ways = (uint8_t)(4 | !!among(m + 5, n - 6, "publickey") | !!among(m + 5, n - 6, "password") << 1 | !!among(m + 5, n - 6, "keyboard-interactive") << 3);
            if (S.talks == 1) S.ways &= 7;          /* (it has nothing to ask) */
            S.talks = 0;
            if (S.fails < 255) S.fails++;
            S.state = SSH_READY;
            return;
        }
        if (kind == USERAUTH_60 && S.talks) { question(m, n); return; }
        if (kind == USERAUTH_60) { over(SSH_CANNOT); return; }          /* (the password is too old: only a new one would do) */
    } else if (S.state >= SSH_IN) { session(m, n); return; }
    over(SSH_ODD);
}

/* the first line, "SSH-2.0-...": others may come before it. -> 1: go on */
static void line(uint8_t c) {
    if (c != '\n') {
        if (S.have == 255 || S.down.seq == 50) over(SSH_NOT_SSH);
        else S.in[S.have++] = c;
        return;
    }
    if (S.have && S.in[S.have - 1] == '\r') S.have--;
    if (S.have >= 4 && !memcmp(S.in, "SSH-", 4)) {
        if (S.have < 8 || (memcmp(S.in + 4, "2.0-", 4) && (S.have < 9 || memcmp(S.in + 4, "1.99-", 5)))) { over(SSH_NOT_SSH); return; }
        hash_string(&S.hash, S.in, S.have);
        S.lines = S.hash;
        S.down.seq = 0;
        S.state = SSH_KEYS;
        offer();
    } else S.down.seq++;                    /* (counts those lines) */
    S.have = 0;
}

uint32_t ssh_in(const uint8_t *p, uint32_t n) {
    uint32_t took = 0;
    while (took < n || S.len) {
        if (S.state == SSH_NONE || S.state == SSH_ASKS || S.state == SSH_OVER || S.state == SSH_DONE || S.many || S.wait > sizeof S.out - 600) break;     /* (an answer needs room) */
        if (S.state == SSH_HELLO) { line(p[took++]); continue; }
        uint32_t need = S.len ? 4 + S.len + (S.down.on ? SUM : 0) : 4, k = need - S.have;
        if (k > n - took) k = n - took;
        memcpy(S.in + S.have, p + took, k);
        S.have += k;
        took += k;
        if (S.have < need) break;
        if (!S.len) {
            uint8_t b[4];
            if (S.down.on) box(&S.down, S.down.key + 32, b, S.in, 4, 0);
            else memcpy(b, S.in, 4);
            uint32_t len = get(b);
            if (len > ROOM - 4 - SUM) { over(len > 262144 ? SSH_FORGED : SSH_LONG); break; }
            if (len < (S.down.on ? 8u : 12u) || (len + (S.down.on ? 0 : 4)) % 8) { over(S.down.on ? SSH_FORGED : SSH_ODD); break; }
            S.len = len;
            continue;
        }
        if (S.down.on) {
            uint8_t want[SUM];
            sum(&S.down, want, S.in, 4 + S.len);
            if (!same(want, S.in + 4 + S.len, SUM)) { over(SSH_FORGED); break; }
            box(&S.down, S.down.key, S.in + 4, S.in + 4, S.len, 1);
        }
        uint32_t len = S.len, pad = S.in[4];
        S.len = S.have = 0;
        if (pad < 4 || pad + 2 > len || S.down.seq == 0xFFFFFFFFu) { over(SSH_ODD); break; }
        S.down.seq++;
        message(S.in + 5, len - 1 - pad);
    }
    return took;
}

uint32_t ssh_out(const uint8_t **p) { *p = S.out; return S.wait; }
void ssh_sent(uint32_t n) {
    if (n > S.wait) n = S.wait;
    S.wait -= n;
    memmove(S.out, S.out + n, S.wait);
}

int ssh_state(void) { return S.state; }
int ssh_why(void) { return S.why; }
void ssh_end(void) { wipe(&S, sizeof S); }

void ssh_begin(void) {
    ssh_end();
    S.state = SSH_HELLO;
    sha256_begin(&S.hash);
    hash_string(&S.hash, US, sizeof US - 1);
    memcpy(S.out, US "\r\n", sizeof US + 1);
    S.wait = sizeof US + 1;
}

void ssh_print(uint8_t *to) {
    static const uint8_t kind[15] = {0, 0, 0, 11, 's', 's', 'h', '-', 'e', 'd', '2', '5', '5', '1', '9'}, size[4] = {0, 0, 0, 32};
    sha256 h;
    sha256_begin(&h);
    sha256_add(&h, kind, 15);
    sha256_add(&h, size, 4);
    sha256_add(&h, S.host, 32);
    sha256_end(&h, to);
}

void ssh_trust(int yes) {
    if (S.state != SSH_ASKS) return;
    if (!yes) { over(SSH_REFUSED); return; }
    S.state = SSH_KEYS;
    agree();
}
