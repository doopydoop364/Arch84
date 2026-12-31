/* remote.c: ssh.c over one of the TCP connections of talk.c, for Python (A84SS.py). Python opens the connection and says to whom; from then on only this file reads and
 * writes there. Passwords, and whether a server is the right one, are asked by C (arch84_keys.c): Python hears yes or no. That Python says a wrong name for an address is
 * no danger: a server is known by its key. */
#include <string.h>
#include "mod.h"
#include "link.h"
#include "ssh.h"
#include "monocypher/monocypher-ed25519.h"

int link_keys(int what, mod_pair *p);
int link_ask(int what, char *code, const char *who);        /* net.c */

static struct {
    uint8_t on, talk, looked, why, signed_, none;    /* signed_: the user was asked about the key */
    uint16_t at, many;
    uint8_t who[8];
    char user[65], host[72];            /* host: with its port, unless that is 22 */
    uint8_t b[600];                     /* has come, and ssh.c has not taken it yet */
} G;

typedef struct { mod_pair p; uint8_t me[8]; } pair_me;

/* "name" or "name:port" goes to `to` (72 bytes), the start of its SHA-256 to who: what a server is kept under. 0: no name */
static int called(const char *host, uint32_t port, char *to, uint8_t *who) {
    uint32_t k = (uint32_t)strlen(host);
    uint8_t h[32];
    if (!k || k > 62) return 0;
    for (const char *p = host; *p; p++) if (*p <= ' ' || *p > 126 || *p == ':' || *p == '@' || (*p >= 'A' && *p <= 'Z')) return 0;      /* (small letters: one name, one key) */
    memcpy(to, host, k + 1);
    if (port != 22) {
        char d[6];
        int i = 0;
        to[k++] = ':';
        do { d[i++] = (char)('0' + port % 10); port /= 10; } while (port);
        while (i) to[k++] = d[--i];
        to[k] = 0;
    }
    if (!link_sha((const uint8_t *)to, k, h)) return 0;
    memcpy(who, h, 8);
    return 1;
}

static int begin(const uint8_t *arg, uint32_t n) {
    /* [1] the connection, [2] [3] the port, then "host\0user\0" */
    if (G.on || n < 8 || arg[n - 1]) return NET_BAD;
    const char *host = (const char *)arg + 4, *user = host + strlen(host) + 1;
    char to[72];
    uint8_t who[8];
    if (user >= (const char *)arg + n || !*user || strlen(user) > 64 || !called(host, (uint32_t)arg[2] << 8 | arg[3], to, who) || !talk_hold(arg[1])) return NET_BAD;
    memset(&G, 0, sizeof G);
    G.on = 1;
    G.talk = arg[1];
    strcpy(G.host, to);
    strcpy(G.user, user);
    memcpy(G.who, who, 8);
    ssh_begin();
    return 0;
}

/* a server that we know is trusted at once; one that has another key now never is */
static void look(void) {
    pair_me x;
    uint8_t now[32];
    G.looked = 1;
    memcpy(x.p.who, G.who, 8);
    if (!link_keys(KEYS_HOSTS + KEYS_GET, &x.p)) return;
    ssh_print(now);
    if (same(now, x.p.key, 32)) ssh_trust(1);
    else { G.why = SSH_CHANGED; ssh_trust(0); }
}

static int state(void) { return ssh_state() | (G.why ? G.why : ssh_why()) << 8; }

/* bytes both ways, as many as go now */
static int turn(void) {
    for (int i = 0; i < 8; i++) {
        const uint8_t *p;
        uint32_t n = ssh_out(&p);
        int r = n ? talk_write(G.talk, p, n) : 0, moved = r > 0;
        if (r > 0) ssh_sent((uint32_t)r);
        if (G.at == G.many) {
            r = talk_read(G.talk, G.b, sizeof G.b);
            G.at = 0;
            G.many = (uint16_t)(r > 0 ? r : 0);
        } else r = 1;
        if (G.at < G.many) {
            uint32_t k = ssh_in(G.b + G.at, G.many - G.at);
            G.at = (uint16_t)(G.at + k);
            moved |= k > 0;
        } else if ((!r || r == NET_CUT) && ssh_state() < SSH_DONE) {       /* it hung up without a word */
            ssh_end();
            G.why = SSH_LEFT;
            return SSH_OVER | SSH_LEFT << 8;
        }
        if (ssh_state() == SSH_ASKS && !G.looked) { look(); moved = 1; }
        if (ssh_state() == SSH_READY && !G.none && ssh_none(G.user)) G.none = moved = 1;
        if (!moved) break;
    }
    return G.why == SSH_LEFT ? SSH_OVER | SSH_LEFT << 8 : state();
}

/* the user's key as ssh_key() wants it: 32 bytes secret, 32 public. 1: there is one */
static const char MINE[8] = "ed25519";
static int mine(uint8_t *key) {
    pair_me x;
    uint8_t pub[32];
    memcpy(x.p.who, MINE, 8);
    int r = link_keys(KEYS_OWN + KEYS_GET, &x.p);
    if (r) crypto_ed25519_key_pair(key, pub, x.p.key);      /* (wipes the seed) */
    wipe(&x, sizeof x);
    return r;
}

int remote_mine(uint8_t *arg, uint32_t n) {
    uint8_t key[64];
    if (n < 36) return NET_BAD;
    int have = mine(key);
    if (arg[1]) {
        pair_me x;
        if (have && !link_ask(ASK_RENEW, (char *)arg, "")) { wipe(key, sizeof key); return NET_SHUT; }
        memset(&x, 0, sizeof x);
        memcpy(x.p.who, MINE, 8);
        have = link_random(x.p.key, 32) && link_keys(KEYS_OWN + KEYS_KEEP, &x.p) && mine(key);
        wipe(&x, sizeof x);
    }
    if (have) memcpy(arg + 4, key + 32, 32);
    wipe(key, sizeof key);
    return have ? 0 : NET_BAD;
}

static int ask(int word_only) {
    if (ssh_state() == SSH_ASKS && G.looked) {
        pair_me x;
        memset(&x, 0, sizeof x);
        ssh_print(x.p.key);
        if (!link_ask(ASK_HOST, (char *)x.p.key, G.host)) { ssh_trust(0); return 0; }
        memcpy(x.p.who, G.who, 8);
        for (int i = 0; i < 16 && G.host[i]; i++) x.p.name[i] = G.host[i];
        link_keys(KEYS_HOSTS + KEYS_KEEP, &x.p);        /* (no room for it: then it is asked again next time) */
        ssh_trust(1);
        return 1;
    }
    if (ssh_state() == SSH_READY) {
        char word[ASK_ROOM], who[202], *p = who;
        uint8_t key[64];
        strcpy(p, G.user);
        p += strlen(p);
        *p++ = '@';
        strcpy(p, G.host);
        if (ssh_question()) {
            p += strlen(p);
            *p++ = '\n';
            strcpy(p, ssh_question());
        } else if (!word_only && !G.signed_ && (!ssh_ways() || ssh_ways() & 1) && mine(key)) {     /* (each time: else any program could sign in with it, unseen) */
            G.signed_ = 1;
            int r = link_ask(ASK_KEY, word, who) ? ssh_key(G.user, key) ? 2 : 0 : 3;
            wipe(key, sizeof key);
            return r;
        } else if ((ssh_ways() & 10) == 8) return ssh_talk(G.user) ? 3 : 0;
        else if (ssh_ways() && !(ssh_ways() & 2)) return NET_SHUT;
        int r = link_ask(ASK_SECRET, word, who) && ssh_password(G.user, word);
        wipe(word, sizeof word);
        return r;
    }
    return NET_BAD;
}

/* `ssh-keygen -R`: also without a network. A no: NET_SHUT; not known: NET_BAD */
int remote_forget(const uint8_t *arg, uint32_t n) {
    pair_me x;
    char to[72];
    uint8_t who[8];
    if (n < 6 || arg[n - 1] || !called((const char *)arg + 4, (uint32_t)arg[2] << 8 | arg[3], to, who)) return NET_BAD;
    memcpy(x.p.who, who, 8);
    int r = link_keys(KEYS_HOSTS + KEYS_GET, &x.p);
    wipe(&x, sizeof x);
    if (!r) return NET_BAD;
    if (!link_ask(ASK_FORGET, to, to)) return NET_SHUT;
    memcpy(x.p.who, who, 8);
    return link_keys(KEYS_HOSTS + KEYS_DROP, &x.p) ? 0 : NET_BAD;
}

void remote_end(int i) {
    if (!G.on || G.talk != i) return;
    ssh_end();
    wipe(&G, sizeof G);
}

int remote(uint8_t *arg, uint32_t n) {
    if (n < 4) return NET_BAD;
    if (arg[0] == SSH_BEGIN) return begin(arg, n);
    if (!G.on) return NET_BAD;
    int kind;
    switch (arg[0]) {
    case SSH_TURN: return turn();
    case SSH_ASK: return ask(arg[1]);
    case SSH_WAYS: return ssh_ways() | ssh_fails() << 4;
    case SSH_RUN: return arg[n - 1] ? NET_BAD : ssh_run(n > 5 ? (const char *)arg + 4 : NULL, arg[1], arg[2]);
    case SSH_READ: n = (uint32_t)ssh_read(arg, n, &kind); return n ? (int)n | kind << 16 : 0;
    case SSH_WRITE: return ssh_write(arg + 4, n - 4);
    case SSH_EOF: return ssh_eof();
    case SSH_EXIT: return ssh_exit();
    }
    return NET_BAD;
}
