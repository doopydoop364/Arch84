/* arch84_lz.c: what takes most of the time of a save, in C: ti_system.lz / unlz / adler.
 * The same results as lz_compress (A84CM), lz_decompress (A84CZ) and adler (A84ST), byte for byte: tools/test_lz.py. */
#include <string.h>
#include "py/runtime.h"

mp_obj_t arch84_adler(mp_obj_t a_in, mp_obj_t b_in, mp_obj_t data) {
    mp_buffer_info_t d;
    uint32_t v[2] = { mp_obj_get_int(a_in), mp_obj_get_int(b_in) };
    mp_get_buffer_raise(data, &d, MP_BUFFER_READ);
    for (size_t i = 0; i < d.len; i++) {
        v[0] = (v[0] + ((uint8_t *)d.buf)[i]) % 65521;
        v[1] = (v[1] + v[0]) % 65521;
    }
    mp_obj_t t[2] = { MP_OBJ_NEW_SMALL_INT(v[0]), MP_OBJ_NEW_SMALL_INT(v[1]) };
    return mp_obj_new_tuple(2, t);
}

#define HASH(p) (((p)[0] * 5 + (p)[1] * 31 + (p)[2] * 131) & (hb - 1))
mp_obj_t arch84_lz(mp_obj_t data) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(data, &b, MP_BUFFER_READ);
    const uint8_t *d = b.buf;
    size_t n = b.len, hb = 64, o = 0, pos = 0, i = 0, room = n + (n >> 3) + 2;
    if (n > 0xFFFF) mp_raise_ValueError(NULL);
    while (hb < n && hb < 1024) hb <<= 1;
    /* On the stack (embed.c leaves 6 KB under Python's limit): with files loaded the heap often has no piece of 2 KB, and
     * then the data was stored as it is. A save asks for 2048 bytes at a time, only others take the heap. */
    uint16_t tab[1024];                         /* the last place of each hash, + 1 */
    uint8_t small[2048 + 256 + 2], *out = room <= sizeof(small) ? small : m_new(uint8_t, room);
    memset(tab, 0, sizeof(tab));
    for (int bit = 0; i < n; bit = (bit + 1) & 7) {
        if (!bit) { pos = o++; out[pos] = 0; }
        size_t len = 0, j = i + 2 < n ? tab[HASH(d + i)] : 0;
        if (j-- && i - j <= 4096 && !memcmp(d + j, d + i, 3))
            for (len = 3; len < 18 && i + len < n && d[j + len] == d[i + len]; ) len++;
        if (len) {
            out[o++] = (uint8_t)(i - j - 1);
            out[o++] = (uint8_t)((i - j - 1) >> 8 << 4 | (len - 3));
        } else {
            out[pos] |= 1 << bit;
            out[o++] = d[i];
            len = 1;
        }
        for (; len; len--, i++) if (i + 2 < n) tab[HASH(d + i)] = (uint16_t)(i + 1);
    }
    mp_obj_t r = mp_obj_new_bytes(out, o);
    if (out != small) m_del(uint8_t, out, room);
    return r;
}

/* unlz(c, i, n, out, o, end): c[i:n] into out[o:end] */
mp_obj_t arch84_unlz(size_t n_args, const mp_obj_t *arg) {
    mp_buffer_info_t c, w;
    mp_get_buffer_raise(arg[0], &c, MP_BUFFER_READ);
    mp_get_buffer_raise(arg[3], &w, MP_BUFFER_WRITE);
    const uint8_t *in = c.buf;
    uint8_t *out = w.buf;
    size_t i = mp_obj_get_int(arg[1]), n = mp_obj_get_int(arg[2]), o = mp_obj_get_int(arg[4]), end = mp_obj_get_int(arg[5]);
    if (n > c.len || end > w.len) goto bad;
    for (unsigned ctl = 1; o < end; ctl >>= 1) {
        if (ctl == 1) {
            if (i >= n) goto bad;
            ctl = in[i++] | 0x100;
        }
        if (ctl & 1) {
            if (i >= n) goto bad;
            out[o++] = in[i++];
        } else {
            if (i + 1 >= n) goto bad;
            size_t back = (in[i] | in[i + 1] >> 4 << 8) + 1, len = (in[i + 1] & 15) + 3;
            i += 2;
            if (back > o || o + len > end) goto bad;
            for (; len; len--, o++) out[o] = out[o - back];
        }
    }
    return mp_const_none;
bad:
    mp_raise_ValueError(MP_ERROR_TEXT("lz: bad data"));
}
