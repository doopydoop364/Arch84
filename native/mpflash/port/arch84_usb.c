/* arch84_usb.c: ti_system.usb_frame: a frame of the network from the computer, at 65 KB/s in place of 25-45 bytes/s.
 *
 * The bridge presses a key that nothing reacts to and puts its data into that message, in attribute fields that a Kermit
 * receiver has to ignore ("/", length, up to 94 characters). The OS leaves the last such packet where it received it, always at
 * the same address, until the next one comes; it only takes packets while Arch84 asks for keys. This looks there. Nothing is
 * written, and nothing of the OS is called. docs/NETWORK.md; the other end is usb_text() in tools/a84bridge.py.
 *
 * The text: "A84>", a counter, the length in two characters (48 + 6 bits each), then the frame of A84NS with every byte
 * below 32, 126 and 127 as "~" and the byte ^ 64. */
#include "py/runtime.h"

#define U32(a) (*(volatile uint32_t *)(a))
#ifndef USB_PACKET
#define USB_PACKET 0x2003BE6Du      /* OS 7.1.0.4421: the first character of the first of our fields */
#endif
#define FIELD 94
#define FIELDS 19

static const volatile uint8_t *const pk = (const volatile uint8_t *)USB_PACKET;

/* did a message come since the last time somebody asked this? */
bool arch84_usb_new(void) {
    static uint8_t seen;
    if (pk[0] != 'A' || pk[3] != '>' || pk[4] == seen) return false;
    seen = pk[4];
    return true;
}

/* usb_frame(BUFFER) -> length of a new frame that is now in it, 0: none (or not all here yet) */
mp_obj_t arch84_usb_frame(mp_obj_t buf) {
    static uint8_t last;
    mp_buffer_info_t w;
    mp_get_buffer_raise(buf, &w, MP_BUFFER_WRITE);
    if (U32(0x380000) != 0x96F3B83Du || U32(0x380014) != 0x107u || U32(0x380018) != 0x1145u) return MP_OBJ_NEW_SMALL_INT(0);
    if (pk[0] != 'A' || pk[1] != '8' || pk[2] != '4' || pk[3] != '>' || pk[4] == last) return MP_OBJ_NEW_SMALL_INT(0);
    uint8_t count = pk[4], *out = w.buf;
    size_t n = (size_t)(pk[5] - 48) << 6 | (size_t)(pk[6] - 48), at = 7;
    if (pk[5] < 48 || pk[6] < 48 || pk[6] > 111 || n < 11 || n > w.len) return MP_OBJ_NEW_SMALL_INT(0);
    uint32_t a = 1, b = 0;
    for (size_t i = 0; i < n; i++) {
        uint8_t c = 0;
        for (int turned = 0;;) {
            if (at >= FIELD * FIELDS) return MP_OBJ_NEW_SMALL_INT(0);
            c = pk[at + at / FIELD * 2];                    /* two characters begin each field */
            at++;
            if (turned) { c ^= 64; break; }
            if (c != '~') break;
            turned = 1;
        }
        out[i] = c;
        if (i < n - 4) { a = (a + c) % 65521; b = (b + a) % 65521; }
    }
    const uint8_t *s = out + n - 4;
    if (s[0] != b >> 8 || s[1] != (b & 255) || s[2] != a >> 8 || s[3] != (a & 255)) return MP_OBJ_NEW_SMALL_INT(0);
    last = count;
    return MP_OBJ_NEW_SMALL_INT(n);
}
