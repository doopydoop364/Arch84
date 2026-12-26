/* Read-only .mpy module pack, memory-mapped in flash (XIP).
 *
 * The pack is one (or more) device vars concatenated at a known base. Layout:
 *   u32 magic  'APK1' (0x314B5041)
 *   u32 count
 *   count x { u32 name_off, u32 name_len, u32 data_off, u32 data_len }
 *            (all offsets are from the pack base)
 *   ... name bytes (e.g. "A84FS.mpy") ...
 *   ... .mpy blobs ...
 *
 * import path: builtinimport builds "<name>.mpy", calls mp_import_stat (we report
 * FILE if present) then mp_raw_code_load_file -> mp_reader_new_file (we wrap the
 * flash bytes with mp_reader_new_mem; free_len=0 so the GC never frees flash).
 */
#include <string.h>
#include "py/runtime.h"
#include "py/reader.h"
#include "py/lexer.h"
#include "py/mperrno.h"

#define PACK_MAGIC 0x314B5041u
#define PACK_LIST  0x4C4B5041u

static const unsigned char *g_pack;   /* pack base, set at entry (flash, XIP) */

void arch84_set_pack(const void *p) { g_pack = (const unsigned char *)p; }

static int pack_in(const unsigned char *b, const char *name, size_t nlen,
                   const unsigned char **data, size_t *dlen) {
    uint32_t magic, count;
    memcpy(&magic, b, 4);
    if (magic != PACK_MAGIC) return 0;
    memcpy(&count, b + 4, 4);
    for (uint32_t i = 0; i < count; i++) {
        uint32_t e[4];
        memcpy(e, b + 8 + i * 16, 16);          /* name_off,name_len,data_off,data_len */
        if (e[1] == nlen && memcmp(b + e[0], name, nlen) == 0) {
            *data = b + e[2];
            *dlen = e[3];
            return 1;
        }
    }
    return 0;
}

static int pack_find(const char *name, size_t nlen,
                     const unsigned char **data, size_t *dlen) {
    if (!g_pack) return 0;
    uint32_t magic;
    memcpy(&magic, g_pack, 4);
    if (magic != PACK_LIST) return pack_in(g_pack, name, nlen, data, dlen);
    const uint32_t *t = (const uint32_t *)g_pack;       /* several: 'APKL', count, addresses */
    for (uint32_t i = 0; i < t[1]; i++)
        if (pack_in((const unsigned char *)t[2 + i], name, nlen, data, dlen)) return 1;
    return 0;
}

mp_import_stat_t mp_import_stat(const char *path) {
    const unsigned char *d; size_t dl;
    if (pack_find(path, strlen(path), &d, &dl)) return MP_IMPORT_STAT_FILE;
    return MP_IMPORT_STAT_NO_EXIST;
}

void mp_reader_new_file(mp_reader_t *reader, const char *filename) {
    const unsigned char *d; size_t dl;
    if (!pack_find(filename, strlen(filename), &d, &dl)) {
        mp_raise_OSError(MP_ENOENT);
    }
    mp_reader_new_mem(reader, d, dl, 0);   /* free_len=0: flash, never freed */
}
