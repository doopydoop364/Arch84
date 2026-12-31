/* The module packs in flash, and modules that run where they lie there.
 *
 * tools/mk_xip.py describes the format. Every name in the code already has its number, so the code needs no copy in RAM:
 * only its table of constants does, because that holds addresses, and the Archive moves its records between two starts.
 * The names themselves are read in place too (arch84_qs, used by py/qstr.c).
 */
#include <string.h>
#include "py/runtime.h"
#include "py/reader.h"
#include "py/lexer.h"
#include "py/bc.h"
#include "py/emitglue.h"
#include "py/objstr.h"
#include "py/parsenum.h"
#include "py/persistentcode.h"
#include "py/mperrno.h"

#define PACK_MAGIC 0x314B5041u
#define LISTED     8            /* the loader finds these (their last letters are P to W; X is the header), */
#define MAX_PACKS  10           /* the ninth and tenth, MP?Y and MP?Z, are found here (as MOST in tools/mk_xip.py) */

#define OPTIONAL   "CKH"        /* MP?C, MP?K, MP?H: algebra, self-test, manual. Arch84 starts without them too (--optional in tools/mk_xip.py) */

static const byte *packs[MAX_PACKS + sizeof(OPTIONAL) - 1];
static uint32_t n_packs, n_core;
static const uint32_t *core;                /* the first pack */
extern const qstr_pool_t mp_qstr_const_pool;
const byte *arch84_qs;                      /* the table of names; NULL: none */

static const byte *find_in(const byte *b, const char *name, size_t len) {
    const uint32_t *h = (const uint32_t *)b, *e = h + 2;
    if (h[0] == PACK_MAGIC)
        for (uint32_t i = 0; i < h[1]; i++, e += 4)
            if (e[1] == len && memcmp(b + e[0], name, len) == 0) return b + e[2];
    return NULL;
}

static const byte *find(const char *name) {
    for (uint32_t i = 0; i < n_packs; i++) {
        const byte *d = find_in(packs[i], name, strlen(name));
        if (d) return d;
    }
    return NULL;
}

/* The third part of the code lies in a pack, because the loader knows of two (tools/mk_mpimage2.py). Here it gets its place: whatever
 * in RAM points into it is put right. Nothing in it can be called before. */
#ifndef ARCH84_WEB
extern uint32_t arch84_third[];             /* its size and CRC32, in the RAM image (tools/mk_split.py) */

static bool third(const uint32_t *c) {
    if (!c) return false;
    uint32_t crc = 0xFFFFFFFFu;
    const byte *b = (const byte *)c;
    for (uint32_t i = 0; i < arch84_third[0]; i++) {
        crc ^= b[i];
        for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & -(crc & 1));
    }
    if (~crc != arch84_third[1]) return false;
    const int16_t *at = (const int16_t *)(c + 2);
    uint32_t move = (uint32_t)(b + ((8 + 2 * c[1] + 3) & ~3u)) - c[0];
    for (uint32_t i = 0; i < c[1]; i++) *(uint32_t *)((byte *)arch84_third + at[i]) += move;
    return true;
}
#endif

const uint32_t *arch84_beside(const uint32_t *pack, char letter);   /* arch84_store.c */

static bool belongs(const uint32_t *p, const uint32_t *first, uint32_t i) {
    const uint32_t *id = p && !((uint32_t)p & 3) ? (const uint32_t *)find_in((const byte *)p, "#id", 3) : NULL;
    return id && id[0] == first[0] && id[1] == i;
}

#ifndef ARCH84_WEB
/* An optional pack: only one of this version, and whole. (An update could have been stopped while it was written) */
static bool whole(const byte *b, const uint32_t *first, char letter) {
    const uint32_t *h = (const uint32_t *)b;
    if (!b || ((uint32_t)b & 3) || h[0] != PACK_MAGIC || h[1] > 100) return false;
    const uint32_t *id = (const uint32_t *)find_in(b, "#id", 3);
    uint32_t n = (const byte *)id - b, crc = 0xFFFFFFFFu;
    if (!id || n > 65000 || (n & 3) || id[0] != first[0] || id[1] != (byte)letter) return false;
    for (uint32_t i = 0; i < n; i++) {
        crc ^= b[i];
        for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & -(crc & 1));
    }
    return ~crc == id[2];
}

bool arch84_is_optional(uint32_t letter) {
    for (const char *c = OPTIONAL; *c; c++) if ((byte)*c == letter) return true;
    return letter == 'N' || letter == 'L';      /* the network and TLS: no packs of modules (arch84_mod.c) */
}
const uint32_t *arch84_mod_file(int which) { return arch84_beside((const uint32_t *)core, which ? 'L' : 'N'); }

/* looks for them again: one came or went */
void arch84_optional(void) {
    const uint32_t *first = (const uint32_t *)find_in((const byte *)core, "#id", 3);
    n_packs = n_core;
    for (const char *c = OPTIONAL; *c; c++) {
        const byte *b = (const byte *)arch84_beside(core, *c);
        if (whole(b, first, *c)) packs[n_packs++] = b;
    }
}
#endif

/* list: 'APKL', count, addresses (from the loader). Before mp_init. False: not the packs of this interpreter, or not all. */
bool arch84_set_packs(const uint32_t *list) {
    n_packs = 0;
    arch84_qs = NULL;
    const uint32_t *first = list[1] ? (const uint32_t *)find_in((const byte *)list[2], "#id", 3) : NULL;
    if (!first || (first[2] > list[1] && list[1] < LISTED) || first[2] > MAX_PACKS || first[3] != MP_QSTRnumber_of) return false;
    uint32_t sum = 0;
    for (size_t q = 1; q < MP_QSTRnumber_of; q++) {
        const byte *s = mp_qstr_const_pool.qstrs[q];
        for (size_t i = 0, n = s[1] + 2u; i < n; i++) sum = (sum * 33) ^ s[i];
    }
    if (sum != first[4]) return false;
    for (uint32_t i = 0; i < first[2]; i++) {
        const uint32_t *p = i < list[1] ? (const uint32_t *)list[2 + i] : arch84_beside((const uint32_t *)list[2], 'Y' + i - LISTED);
        if (belongs(p, first, i)) packs[n_packs++] = (const byte *)p;
        else if (i < LISTED) return n_packs = 0;
        /* (else only the commands in it are missing: the loader did not see that, and nobody could type a repair if this stopped) */
    }
    arch84_qs = find("#qs");
#ifdef ARCH84_WEB
    return arch84_qs != NULL;               /* (its code is in one piece) */
#else
    if (!arch84_qs || !third((const uint32_t *)find("#c"))) return false;
    core = (const uint32_t *)list[2];
    n_core = n_packs;
    arch84_optional();
    return true;
#endif
}

mp_import_stat_t mp_import_stat(const char *path) {
    return path[0] != '#' && find(path) ? MP_IMPORT_STAT_FILE : MP_IMPORT_STAT_NO_EXIST;
}

static size_t get_uint(const byte **p) {
    size_t n = 0;
    byte c;
    do { c = *(*p)++; n = n << 7 | (c & 127); } while (c & 128);
    return n;
}

static mp_obj_t get_name(const byte **p) {
    *p += 2;
    return MP_OBJ_NEW_QSTR((*p)[-2] | (*p)[-1] << 8);
}

static mp_obj_t get_obj(const byte **p) {
    byte kind = *(*p)++;
    if (kind == 'q') return get_name(p);
    if (kind == 'e') return MP_OBJ_FROM_PTR(&mp_const_ellipsis_obj);
    if (kind == 'f') {
        double d;
        memcpy(&d, *p, 8);
        *p += 8;
        return mp_obj_new_float(d);
    }
    size_t len = get_uint(p);
    const byte *s = *p;
    *p += len;
    if (kind == 'i') return mp_parse_num_integer((const char *)s, len, 10, NULL);
    (*p)++;                                 /* the 0 behind the text */
    mp_obj_str_t *o = m_new_obj(mp_obj_str_t);
    o->base.type = kind == 's' ? &mp_type_str : &mp_type_bytes;
    o->hash = qstr_compute_hash(s, len);
    o->len = len;
    o->data = s;
    return MP_OBJ_FROM_PTR(o);
}

static mp_raw_code_t *get_code(const byte **p) {
    size_t len = get_uint(p), n_obj = get_uint(p), n_fun = get_uint(p);
    const byte *code = *p, *ip = code;
    *p += len;
    MP_BC_PRELUDE_SIG_DECODE(ip);
    (void)n_state; (void)n_exc_stack; (void)n_def_pos_args;
    size_t n_args = n_pos_args + n_kwonly_args, n = n_args + n_obj + n_fun;
    mp_uint_t *table = n ? m_new0(mp_uint_t, n) : NULL, *t = table;
    while (n_args--) *t++ = (mp_uint_t)get_name(p);
    while (n_obj--) *t++ = (mp_uint_t)get_obj(p);
    while (n_fun--) *t++ = (mp_uint_t)get_code(p);
    mp_raw_code_t *rc = mp_emit_glue_new_raw_code();
    mp_emit_glue_assign_bytecode(rc, code, table, scope_flags);
    return rc;
}

mp_raw_code_t *mp_raw_code_load_file(const char *filename) {
    const byte *p = find(filename);
    if (!p) mp_raise_OSError(MP_ENOENT);
    return get_code(&p);
}
