/* arch84_store.c: ti_system's store_list / recall_list / del_list for the flash build.
 *
 * A84ST keeps the files in lists of up to 100 numbers v + 0.5 (v < 2^40). Here each list is one
 * record in the Archive (flash), so it survives power-off and a RAM clear. The OS's own archive
 * routines do the writing; docs/NATIVE_PLAN.md, UPDATE 9, has what was read from the firmware.
 *
 * Two rules:
 *  - NEVER let the OS collect garbage from here (`collect` below is always 0): that moves the
 *    records, and this code is running inside one of them (mpim).
 *  - The OS routines do not return an error, they stop the calculator. So everything that can go
 *    wrong is checked before the call.
 *
 * A record is never replaced in place: the new one is written and read back under the list's other
 * name (last letter A or B), then the old one is retired. Without power in between, one is whole.
 *
 * With a key (ti_system.crypt) a list is stored encrypted, under the letters C and D: an older Arch84 does not look there, and so
 * cannot take them for damaged and put something else in their place. A whole encrypted one counts before a clear one. The clear
 * ones stay readable, so a disk that is half converted works. */
#include <string.h>
#include "py/runtime.h"
#include "py/objlist.h"
#include "arch84_crypt.h"

#define U32(a) (*(volatile uint32_t *)(a))
#define CLS 0x11u               /* the class of mpim, mpix and the packs */
#define MAXN 100
#define SPARE 4096u             /* leave this much of the Archive alone */

/* OS 7.1.0.4421 (rEVOluTIon evoker/tools/profiles.py; both languages have the same addresses) */
#define FW(a) ((a) | 1u)
#define ar_lookup ((uint32_t (*)(uint32_t, const void *, uint32_t))FW(0x15B42Cu))
#define ar_describe ((void (*)(uint32_t, uint32_t *))FW(0x103D3Cu))
#define ar_retire ((int (*)(uint32_t, const void *, uint32_t, int collect))FW(0x103F98u))
#define ar_create ((int (*)(uint32_t, const void *, uint32_t, uint32_t len, uint32_t inner, int collect, void *))FW(0x1039B0u))
#define ar_write ((int (*)(uint32_t, const void *, uint32_t, uint32_t off, const void *, uint32_t))FW(0x10405Cu))
#define ar_free ((uint32_t (*)(void))FW(0x103BB0u))        /* bytes left without collecting */
#define ar_base U32(0x20014898u)
#define ar_size U32(0x200136E0u)

/* record: 8 bytes as the OS writes them, then ours: 'A' '8' turn count, count x 5 bytes, sum.
 * Encrypted: 'A' '9' turn count, 12 random bytes, count x 5 bytes, TAG bytes that only the key can make, sum. The sum tells a record that
 * was not finished (the other one counts then) from one that somebody changed, or of another key (an error, never "no such list") */
#define HEAD 4
#define HEAD9 (HEAD + 12)
#define EXTRA(side) ((side) > 1 ? 12 + TAG : 0)
static uint8_t rec[8 + HEAD9 + MAXN * 5 + TAG + 4];
static uint8_t plain[MAXN * 5];
static uint8_t have_key, hide;          /* hide: what is written now is encrypted */

typedef struct { uint16_t tok[8]; uint32_t len; } name_t;

static void check_os(void) {
    if (U32(0x380000) != 0x96F3B83Du || U32(0x380014) != 0x107u || U32(0x380018) != 0x1145u || !ar_base)
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("no archive on this OS"));
}

static void get_name(mp_obj_t o, name_t *n) {
    size_t len;
    const char *s = mp_obj_str_get_data(o, &len);
    if (len == 0 || len > 7) mp_raise_ValueError(NULL);
    for (size_t i = 0; i < len; i++) {
        unsigned c = (unsigned char)s[i];
        if (c >= 'A' && c <= 'Z') n->tok[i] = (uint16_t)(0xE800u + c - 'A');
        else if (c >= '0' && c <= '9') n->tok[i] = (uint16_t)(0xE401u + c - '0');
        else mp_raise_ValueError(NULL);
    }
    n->len = (len + 1) * 2;
}

static uint32_t find(name_t *n, int side) {
    n->tok[n->len / 2 - 1] = (uint16_t)(0xE800u + side);
    return ar_lookup(CLS, n->tok, n->len);
}

static uint32_t sum(const uint8_t *p, uint32_t n) {
    uint32_t h = 2166136261u;                               /* FNV-1a */
    while (n--) h = (h ^ *p++) * 16777619u;
    return h;
}

/* the body of one side, or NULL if it is absent or was not finished */
static const uint8_t *body(name_t *n, int side) {
    uint32_t h = find(n, side), info[16], s;
    if (!h) return NULL;
    ar_describe(h, info);
    const uint8_t *p = (const uint8_t *)(info[9] + info[7]);
    uint32_t len = info[5] - info[7];
    if (info[5] < info[7] || len < HEAD + 4 || p[0] != 'A' || p[1] != (side > 1 ? '9' : '8') ||
        p[3] > MAXN || len != HEAD + p[3] * 5u + 4 + EXTRA(side)) return NULL;
    memcpy(&s, p + len - 4, 4);
    return s == sum(p, len - 4) ? p : NULL;
}

/* the current value (the later turn if both sides are whole) */
static const uint8_t *newest(name_t *n, int *side) {
    for (int s = 2; s >= 0; s -= 2) {
        const uint8_t *a = body(n, s), *b = body(n, s + 1);
        *side = s + (b && (!a || (int8_t)(b[2] - a[2]) > 0));
        if (a || b) return *side & 1 ? b : a;
    }
    return NULL;
}

/* its numbers, 5 bytes each */
static const uint8_t *numbers(name_t *n, int side, const uint8_t *p) {
    if (side < 2) return p + HEAD;
    if (!have_key) mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("locked"));
    if (!arch84_open(n->tok, n->len - 2, p, HEAD9, p[3] * 5u, plain))       /* (without the side's letter) */
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("damaged"));
    return plain;
}

static void drop(name_t *n, int side) {
    if (find(n, side)) ar_retire(CLS, n->tok, n->len, 0);
}

mp_obj_t arch84_store_list(mp_obj_t name, mp_obj_t list) {
    name_t n;
    size_t cnt;
    mp_obj_t *it;
    int side;
    check_os();
    get_name(name, &n);
    mp_obj_get_array(list, &cnt, &it);
    if (cnt == 0 || cnt > MAXN) mp_raise_ValueError(NULL);
    int base = hide ? 2 : 0, head = hide ? HEAD9 : HEAD;
    uint8_t *b = rec + 8, *p = b + head;
    for (size_t i = 0; i < cnt; i++, p += 5) {
        mp_float_t x = mp_obj_get_float(it[i]);
        if (!(x >= 0 && x < 1099511627776.0)) mp_raise_ValueError(NULL);
        uint32_t hi = (uint32_t)(x * (1 / 1048576.0));
        uint32_t lo = (uint32_t)(x - hi * 1048576.0);
        if (hi * 1048576.0 + lo + 0.5 != x) mp_raise_ValueError(NULL);  /* would not come back the same */
        p[0] = (uint8_t)(hi >> 12); p[1] = (uint8_t)(hi >> 4);
        p[2] = (uint8_t)(hi << 4 | lo >> 16);
        p[3] = (uint8_t)(lo >> 8); p[4] = (uint8_t)lo;
    }
    const uint8_t *old = newest(&n, &side);
    const uint8_t *was = old ? numbers(&n, side, old) : NULL;       /* (one that cannot be read is not replaced) */
    if (old && (side & 2) == base && old[3] == cnt && !memcmp(was, b + head, cnt * 5)) return mp_const_none;
    int to = base + (old && side == base);
    uint32_t len = HEAD + cnt * 5 + 4 + EXTRA(to);
    b[0] = 'A'; b[1] = hide ? '9' : '8'; b[2] = old ? (uint8_t)(old[2] + 1) : 0; b[3] = (uint8_t)cnt;
    if (hide && !(arch84_random(b + HEAD, 12) && arch84_seal(n.tok, n.len - 2, b, HEAD9, cnt * 5)))
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("no encryption"));
    uint32_t s = sum(b, len - 4);
    memcpy(b + len - 4, &s, 4);
    rec[0] = 1; rec[1] = rec[2] = rec[3] = 0; rec[4] = 1; rec[5] = CLS; rec[6] = rec[7] = 0;

    if (((8 + len + 47) & ~3u) + SPARE > ar_free())
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("archive full"));
    drop(&n, to);
    find(&n, to);                                           /* sets the name's last letter */
    ar_create(CLS, n.tok, n.len, len, 8, 0, NULL);
    ar_write(CLS, n.tok, n.len, 0, rec, 8 + len);
    const uint8_t *now = body(&n, to);
    if (!now || memcmp(now, b, len))
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("archive write"));
    for (int i = 0; i < 4; i++) if (i != to) drop(&n, i);
    return mp_const_none;
}

/* crypt(32 bytes): the key, and what is written from now on is encrypted; crypt(False), crypt(True): only the writing; crypt(None): forget it.
 * -> whether it encrypts */
mp_obj_t arch84_crypt(mp_obj_t k) {
    if (k == mp_const_true || k == mp_const_false) hide = have_key && k == mp_const_true;
    else {
        mp_buffer_info_t b = {0};
        if (k != mp_const_none) mp_get_buffer_raise(k, &b, MP_BUFFER_READ);
        have_key = hide = (uint8_t)arch84_key(b.len == 32 ? b.buf : NULL);
        memset(plain, 0, sizeof(plain));
        if (!hide && k != mp_const_none) mp_raise_ValueError(NULL);
    }
    return mp_obj_new_bool(hide);
}

mp_obj_t arch84_recall_list(mp_obj_t name) {
    name_t n;
    int side;
    check_os();
    get_name(name, &n);
    const uint8_t *p = newest(&n, &side);
    if (!p) mp_raise_ValueError(NULL);
    size_t cnt = p[3];
    p = numbers(&n, side, p);
    mp_obj_list_t *l = MP_OBJ_TO_PTR(mp_obj_new_list(cnt, NULL));
    for (size_t i = 0; i < cnt; i++) l->items[i] = MP_OBJ_NEW_SMALL_INT(0);     /* the next line can collect */
    for (size_t i = 0; i < cnt; i++, p += 5) {
        uint32_t hi = (uint32_t)p[0] << 12 | (uint32_t)p[1] << 4 | p[2] >> 4;
        uint32_t lo = (uint32_t)(p[2] & 15) << 16 | (uint32_t)p[3] << 8 | p[4];
        l->items[i] = mp_obj_new_float(hi * 1048576.0 + lo + 0.5);
    }
    return MP_OBJ_FROM_PTR(l);
}

/* lists(at): (name, at of the next) of the first saved list from there on, 0 is the start; None: no more. Records lie from the end downwards, a
 * header of 44 bytes over the contents (mploader/clean.h), and new ones come last: one may store what this names, and go on. */
mp_obj_t arch84_lists(mp_obj_t at) {
    check_os();
    uint32_t p = mp_obj_get_int(at);
    if (!p) p = ar_base + ar_size - 44;
    while (p >= ar_base && !(p & 3) && U32(p) == 0x23455432u) {
        uint32_t len = U32(p + 16), nb = U32(p + 24), r = p, n = (len + 47) & ~3u;
        if (n > p - ar_base) break;
        p -= n;
        if (U32(r + 4) != 0xFFu || U32(r + 12) != CLS || nb < 4 || nb > 16 || len < 16) continue;
        const uint8_t *b = (const uint8_t *)(p + 52);
        if (b[0] != 'A' || (b[1] != '8' && b[1] != '9')) continue;
        char s[8];
        uint32_t k = 0;
        for (; k < nb / 2 - 1; k++) {
            uint32_t c = *(const uint16_t *)(r + 28 + 2 * k);
            s[k] = (char)(c - 0xE800u < 26u ? c - 0xE800u + 'A' : c - 0xE401u < 10u ? c - 0xE401u + '0' : 0);
            if (!s[k]) break;
        }
        if (k < nb / 2 - 1) continue;
        mp_obj_t t[2] = {mp_obj_new_str(s, k), MP_OBJ_NEW_SMALL_INT(p)};
        return mp_obj_new_tuple(2, t);
    }
    return mp_const_none;
}

mp_obj_t arch84_del_list(mp_obj_t name) {
    name_t n;
    check_os();
    get_name(name, &n);
    for (int i = 0; i < 4; i++) drop(&n, i);
    return mp_const_none;
}

mp_obj_t arch84_archive_free(void) {
    check_os();
    return mp_obj_new_int_from_uint(ar_free());
}

/* The parts of Arch84 itself. There are two sets of names, MPI? and MQI?; the loader takes the newest whole one
 * (native/mploader/pick.h), so a new version is written beside the one that runs (A84SF).
 *   part()             -> "P" or "Q", the set that runs now; None: in neither
 *   part(NAME)         -> its bytes, as they lie in flash; None: there is none
 *   part(NAME, n)      a new one of n bytes, 0: away with it
 *   part(NAME, at, b)  writes b there, and reads it back
 * Of the set that runs only the optional packs can be changed (MP?C...). A whole new one can be used after part(NAME). */
bool arch84_is_optional(uint32_t letter);   /* pack.c */
void arch84_optional(void);
bool arch84_mod_busy(const void *p);         /* arch84_mod.c */
static uint32_t where(const name_t *n, uint32_t *len) {
    uint32_t info[16], h = ar_lookup(CLS, n->tok, n->len);
    if (!h) return 0;
    ar_describe(h, info);
    *len = info[5] - info[7];
    return info[5] < info[7] ? 0 : info[9] + info[7];
}

static int runs(void) {
    name_t n;
    uint32_t len, me = (uint32_t)&runs;
    n.tok[0] = 0xE80C; n.tok[2] = 0xE808; n.len = 8;
    for (int i = 0; i < 4; i++) {
        n.tok[1] = 0xE80F + (i >> 1);
        n.tok[3] = i & 1 ? 0xE817 : 0xE80C;                 /* mp?m, mp?x: where the code is */
        uint32_t p = where(&n, &len);
        if (p && me - p < len) return 'P' + (i >> 1);
    }
    return 0;
}

/* Another part of the set that `pack` (MP?P) belongs to, NULL: none. For pack.c, before mp_init: raises nothing. */
const uint32_t *arch84_beside(const uint32_t *pack, char letter) {
    name_t n;
    uint32_t len;
    n.tok[0] = 0xE80C; n.tok[2] = 0xE808; n.len = 8;
    for (int i = 0; i < 2; i++) {
        n.tok[1] = 0xE80F + i;
        n.tok[3] = 0xE80F;
        if (where(&n, &len) != (uint32_t)pack) continue;
        n.tok[3] = 0xE800 + letter - 'A';
        return (const uint32_t *)where(&n, &len);
    }
    return NULL;
}

mp_obj_t arch84_part(size_t cnt, const mp_obj_t *a) {
    name_t n;
    uint32_t len = 0, p;
    check_os();
    int me = runs();
    char c = (char)me;
    if (!cnt) return me ? mp_obj_new_str(&c, 1) : mp_const_none;
    get_name(a[0], &n);
    n.len -= 2;
    if (n.len != 8 || n.tok[0] != 0xE80C || (n.tok[1] != 0xE80F && n.tok[1] != 0xE810) || n.tok[2] != 0xE808) mp_raise_ValueError(NULL);
    p = where(&n, &len);
    bool mine = n.tok[1] - 0xE80Fu + 'P' == (uint32_t)me;
    bool opt = mine && arch84_is_optional('A' + n.tok[3] - 0xE800u);
    if (cnt == 1) {
        if (opt) arch84_optional();
        return p ? mp_obj_new_memoryview('B', len, (void *)p) : mp_const_none;
    }
    if (mine && (!opt || arch84_mod_busy((const void *)p))) mp_raise_ValueError(NULL);      /* nothing that Arch84 needs to run */
    uint32_t at = mp_obj_get_int(a[1]);
    if (cnt == 2) {
        if (at && (at > 65000 || at + 60 + SPARE > ar_free()))
            mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("archive full"));
        if (p) ar_retire(CLS, n.tok, n.len, 0);
        if (opt) arch84_optional();
        if (!at) return mp_const_none;
        rec[0] = 1; rec[1] = rec[2] = rec[3] = 0; rec[4] = 1; rec[5] = CLS; rec[6] = rec[7] = 0;
        ar_create(CLS, n.tok, n.len, at, 8, 0, NULL);
        ar_write(CLS, n.tok, n.len, 0, rec, 8);
        return mp_const_none;
    }
    mp_buffer_info_t b;
    mp_get_buffer_raise(a[2], &b, MP_BUFFER_READ);
    if (!p || at > len || b.len > len - at || (uint32_t)b.buf < 0x20000000u) mp_raise_ValueError(NULL);
    for (uint32_t i = 0; i < b.len; i++)                    /* a second time in the same place stops the OS (error 26) */
        if (((uint8_t *)p)[at + i] != 0xFF) mp_raise_ValueError(NULL);
    ar_write(CLS, n.tok, n.len, 8 + at, b.buf, b.len);
    if (memcmp((void *)(p + at), b.buf, b.len))
        mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("archive write"));
    return mp_const_none;
}
