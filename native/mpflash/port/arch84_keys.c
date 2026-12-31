/* arch84_keys.c: which computers this calculator is paired with (docs/NETWORK_PLAN.md, "Pairing"), and the question on the screen that decides it.
 *
 * One record in the Archive, NETKEY, that no function of Python can read, write, delete or list: those end every name with A to D (arch84_store.c) or take only
 * the parts MP?? (arch84_part), and lists() looks for "A8" and "A9". Its last letter is E or F by turns, as with the lists: the new one is written and read back
 * before the old one goes. The keys never become a Python object: arch84_mod.c hands them to the network module.
 *   'K' '1' turn count, 12 bytes (random, when it is encrypted), our name (8), count x PAIR, TAG bytes, sum
 *   'K' '2' the same, encrypted with the key of the files from our name on (arch84_crypt.h). In '1' the TAG bytes are zeros. */
#include <string.h>
#include "arch84_ar.h"
#include "arch84_crypt.h"
#include "mod.h"

#define HEAD 16u
#define MANY 8u
typedef struct { uint8_t me[8]; mod_pair p[MANY]; } keys_t;
static struct { uint8_t h[8 + HEAD]; keys_t k; uint8_t end[TAG + 4]; } R;       /* (8: what the OS writes before each record) */
static keys_t K;
static uint8_t many, there, sealed;          /* there: K is what is stored */
/* Each pairing costs one, until the next start: a program that sits in between could else begin again until both numbers are the same by chance. Here and not
 * in the module, whose memory Python can have made new */
#define TRIES 10
static uint8_t tries;
int arch84_hides(void);         /* arch84_store.c: are files written encrypted now? */

static uint32_t name_len;
static const uint16_t *name(int s) {
    static uint16_t n[7];
    static const char w[] = "NETKEYE";
    for (int i = 0; i < 7; i++) n[i] = (uint16_t)(0xE800u + w[i] - 'A');
    n[6] = (uint16_t)(n[6] + s);
    name_len = sizeof n;
    return n;
}

static uint32_t sum(const uint8_t *p, uint32_t n) {
    uint32_t h = 2166136261u;                               /* FNV-1a */
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}

/* where the record of this side lies: a whole one, or NULL */
static const uint8_t *body(int s) {
    const uint16_t *n = name(s);
    uint32_t h = ar_lookup(CLS, n, name_len), info[16], x;
    if (!h) return NULL;
    ar_describe(h, info);
    const uint8_t *p = (const uint8_t *)(info[9] + info[7]);
    uint32_t len = info[5] - info[7];
    if (info[5] < info[7] || len < HEAD + 8 + TAG + 4 || p[0] != 'K' || (p[1] != '1' && p[1] != '2') || p[3] > MANY || len != HEAD + 8 + p[3] * sizeof(mod_pair) + TAG + 4) return NULL;
    memcpy(&x, p + len - 4, 4);
    return x == sum(p, len - 4) ? p : NULL;
}

static int os(void) { return U32(0x380000) == 0x96F3B83Du && U32(0x380014) == 0x107u && U32(0x380018) == 0x1145u && ar_base; }

static void load(void) {
    there = many = 0;
    memset(&K, 0, sizeof K);
    if (!os()) return;
    const uint8_t *a = body(0), *b = body(1);
    const uint8_t *p = b && (!a || (int8_t)(b[2] - a[2]) > 0) ? b : a;
    if (!p) return;
    uint32_t n = 8 + p[3] * sizeof(mod_pair);
    sealed = p[1] == '2';
    if (!sealed) memcpy(&K, p + HEAD, n);
    else if (!arch84_open("net", 3, p, HEAD, n, (uint8_t *)&K)) return;     /* (the files are locked, or have another key now) */
    many = p[3];
    there = 1;
}

/* 1: written and read back */
static int save(void) {
    uint8_t *b = R.h + 8;
    uint32_t n = 8 + many * sizeof(mod_pair), len = HEAD + n + TAG + 4, x;
    int to = 0, ok = 0, hide = arch84_hides();
    uint8_t turn = 0;
    const uint8_t *a = os() ? body(0) : NULL, *c = os() ? body(1) : NULL;
    if (!os() || ((8 + len + 47) & ~3u) + SPARE > ar_free()) return 0;
    if (a || c) { to = !(c && (!a || (int8_t)(c[2] - a[2]) > 0)); turn = (uint8_t)((to ? a : c)[2] + 1); }
    memset(&R, 0, sizeof R);
    R.h[0] = 1; R.h[4] = 1; R.h[5] = CLS;
    b[0] = 'K'; b[1] = hide ? '2' : '1'; b[2] = turn; b[3] = many;
    memcpy(b + HEAD, &K, n);
    if (hide && !(arch84_random(b + 4, 12) && arch84_seal("net", 3, b, HEAD, n))) goto out;
    x = sum(b, len - 4);
    memcpy(b + len - 4, &x, 4);
    const uint16_t *nm = name(to);
    if (ar_lookup(CLS, nm, name_len)) ar_retire(CLS, nm, name_len, 0);
    ar_create(CLS, nm, name_len, len, 8, 0, NULL);
    ar_write(CLS, nm, name_len, 0, &R, 8 + len);
    const uint8_t *now = body(to);
    if (!now || memcmp(now, b, len)) goto out;
    nm = name(!to);
    if (ar_lookup(CLS, nm, name_len)) ar_retire(CLS, nm, name_len, 0);
    ok = 1;
out:
    memset(&R, 0, sizeof R);
    return ok;
}

/* `cryptsetup` calls this with the other files, so that the restart after it erases the readable copy of this one too */
int arch84_keys_same(void) {
    load();
    int r = !there || sealed == arch84_hides() || save();
    memset(&K, 0, sizeof K);
    return r;
}

/* for the module (mod.h, KEYS_..); p: a mod_pair, behind it 8 bytes: our name */
int arch84_keys(int what, mod_pair *p) {
    uint8_t *me = (uint8_t *)(p + 1);
    load();
    int r = 0;
    uint32_t i = 0;
    while (i < many && memcmp(K.p[i].who, p->who, 8)) i++;
    if (what == KEYS_ID) {
        if ((r = there && many)) {
            memcpy(me, K.me, 8);
            if (sealed != arch84_hides()) save();           /* the files were encrypted since, or are no longer: this goes along */
        }
    } else if (what == KEYS_NEW) {
        if (tries == TRIES) return memset(&K, 0, sizeof K), 0;
        tries++;
        if (there) memcpy(me, K.me, 8);
        r = there || arch84_random(me, 8);
    } else if (what == KEYS_GET) {
        if ((r = i < many)) *p = K.p[i];
    } else if (what == KEYS_KEEP) {
        if (i == many && many == MANY) memmove(K.p, K.p + 1, (--many) * sizeof *p), i = many;           /* the oldest goes */
        memcpy(K.me, me, 8);
        K.p[i] = *p;
        if (i == many) many++;
        tries = 0;                                          /* (somebody has said yes) */
        r = save();                                         /* (also over one that cannot be read: whoever pairs is logged in, so its key is gone) */
    } else if (what == KEYS_DROP) {
        if ((r = i < many)) {
            memmove(K.p + i, K.p + i + 1, (many - i - 1) * sizeof *p);
            many--;
            r = save();
        }
    } else if (what >= KEYS_NTH) {                  /* the name only, not the key */
        if ((r = (uint32_t)(what - KEYS_NTH) < many)) { *p = K.p[what - KEYS_NTH]; memset(p->key, 0, 32); }
    }
    memset(&K, 0, sizeof K);
    there = 0;
    return r;
}

/* The question. All of it in C: while it is there no program runs that could draw another code or press a key.
 * -> 1: ENTER, 0: CLEAR or 2nd + ON, or nobody for two minutes. (Not in a job: arch84_mod.c) */
void arch84_say(const char *s, int x, int y, uint16_t c);       /* arch84_gfx.c */
void arch84_blank(int y0, int y1);
void *arch84_api(void);
void arch84_asks(const char *s);
uint32_t arch84_ms(void);
int arch84_ask(const char *code, const char *who) {
    unsigned (*key)(void) = (unsigned (*)(void))((void **)arch84_api())[7];     /* (offset 28: the next key, 0: none) */
    char big[8] = {0}, nm[17] = {0};
    for (int i = 0; i < 6; i++) big[i] = code[i];
    for (int i = 0; i < 16 && who[i]; i++) nm[i] = who[i] >= 32 && who[i] < 127 ? who[i] : '?';
    arch84_blank(30, 228);
    arch84_asks("ARCH84 ASKS");             /* violet: no program can do that */
    arch84_say("Pairing with the computer", 0, 38, 0xFFFF);
    arch84_say(nm, 10, 60, 0x07FF);
    arch84_say("Does it show this number?", 0, 90, 0xFFFF);
    arch84_say(big, 130, 118, 0xFFE0);
    arch84_say("ENTER  yes, the same", 0, 150, 0xFFFF);
    arch84_say("CLEAR  no", 0, 172, 0xFFFF);
    uint32_t t = arch84_ms();
    int r = -1;
    for (uint32_t t0 = t; arch84_ms() - t < 400 && arch84_ms() - t0 < 3000;) if (key() & 0xFFFF) t = arch84_ms();       /* what was typed before the question does not count */
    t = arch84_ms();
    while (r < 0) {
        unsigned k = key() & 0xFFFF;
        if (k == 9) r = 1;                          /* the numbers of the keys: gk in arch84_gfx.c */
        else if (k == 15 || arch84_ms() - t > 120000) r = 0;
    }
    arch84_blank(30, 228);
    arch84_asks(NULL);
    return r;
}
