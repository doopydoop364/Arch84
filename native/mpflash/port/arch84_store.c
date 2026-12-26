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
 * name (last letter A or B), then the old one is retired. Without power in between, one is whole. */
#include <string.h>
#include "py/runtime.h"
#include "py/objlist.h"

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

/* record: 8 bytes as the OS writes them, then ours: 'A' '8' turn count, count x 5 bytes, sum */
#define HEAD 4
static uint8_t rec[8 + HEAD + MAXN * 5 + 4];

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
    if (info[5] < info[7] || len < HEAD + 4 || p[0] != 'A' || p[1] != '8' ||
        p[3] > MAXN || len != HEAD + p[3] * 5u + 4) return NULL;
    memcpy(&s, p + len - 4, 4);
    return s == sum(p, len - 4) ? p : NULL;
}

/* the current value (the later turn if both sides are whole) */
static const uint8_t *newest(name_t *n, int *side) {
    const uint8_t *a = body(n, 0), *b = body(n, 1);
    *side = b && (!a || (int8_t)(b[2] - a[2]) > 0);
    return *side ? b : a;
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
    uint8_t *b = rec + 8, *p = b + HEAD;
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
    if (old && old[3] == cnt && !memcmp(old + HEAD, b + HEAD, cnt * 5)) return mp_const_none;
    int to = old ? !side : 0;
    uint32_t len = HEAD + cnt * 5 + 4;
    b[0] = 'A'; b[1] = '8'; b[2] = old ? (uint8_t)(old[2] + 1) : 0; b[3] = (uint8_t)cnt;
    uint32_t s = sum(b, len - 4);
    memcpy(p, &s, 4);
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
    drop(&n, !to);
    return mp_const_none;
}

mp_obj_t arch84_recall_list(mp_obj_t name) {
    name_t n;
    int side;
    check_os();
    get_name(name, &n);
    const uint8_t *p = newest(&n, &side);
    if (!p) mp_raise_ValueError(NULL);
    size_t cnt = p[3];
    mp_obj_list_t *l = MP_OBJ_TO_PTR(mp_obj_new_list(cnt, NULL));
    for (size_t i = 0; i < cnt; i++) l->items[i] = MP_OBJ_NEW_SMALL_INT(0);     /* the next line can collect */
    p += HEAD;
    for (size_t i = 0; i < cnt; i++, p += 5) {
        uint32_t hi = (uint32_t)p[0] << 12 | (uint32_t)p[1] << 4 | p[2] >> 4;
        uint32_t lo = (uint32_t)(p[2] & 15) << 16 | (uint32_t)p[3] << 8 | p[4];
        l->items[i] = mp_obj_new_float(hi * 1048576.0 + lo + 0.5);
    }
    return MP_OBJ_FROM_PTR(l);
}

mp_obj_t arch84_del_list(mp_obj_t name) {
    name_t n;
    check_os();
    get_name(name, &n);
    drop(&n, 0);
    drop(&n, 1);
    return mp_const_none;
}

mp_obj_t arch84_archive_free(void) {
    check_os();
    return mp_obj_new_int_from_uint(ar_free());
}
