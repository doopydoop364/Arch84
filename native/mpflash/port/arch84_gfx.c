/* arch84_gfx.c: ti_graphics (drawing) and ti_system (keys) for the flash build, on EVOKER's AppAPI.
 * Same look as on TI's Python: its 10x18 font (ti_font.h), y counted from the top of the screen.
 * The lists of ti_system (the saved files) are in arch84_store.c. */
#include <string.h>
#include "py/runtime.h"
#include "py/objmodule.h"
#ifdef ARCH84_WEB
#include "font.h"                       /* (its own: nothing of TI's goes on a web page) */
#define ti_font arch84_font
#else
#include "ti_font.h"
#endif

#define W 320
#define H 240
#define API(off) (*(void **)((char *)api + (off)))
static void *api;
static uint16_t color;
static int d0 = H, d1;          /* rows drawn but not shown yet */

void *arch84_api(void) { return api; }

static void flush(void) {
    if (d0 >= d1) return;
    if (*(uint32_t *)((char *)api + 104) >= 4)
        ((void (*)(uint32_t, uint32_t))API(124))(d0, d1 - d0);      /* present_rows */
    else
        ((void (*)(void))API(52))();                                /* present */
    d0 = H; d1 = 0;
}

void arch84_rows(int a, int b) { if (a < d0) d0 = a; if (b > d1) d1 = b; }

/* The bar, 30 rows, is ours: there Python only gets shades of grey. So a colored bar can only be from C, and the question of the pairing
 * (arch84_keys.c) has one: a program can draw all the rest of it. Not "every color but that one": red and blue dots by turns look violet as well */
#define OURS 30
static uint8_t trusted;
uint16_t arch84_top(uint16_t c) {
    unsigned r = c >> 11, g = c >> 6 & 31, b = c & 31;
    if (r != g || g != b) { r = (r + 2 * g + b) / 4; c = (uint16_t)(r << 11 | r << 6 | r); }
    return c;
}

static void fill(int x, int y, int w, int h) {
    volatile uint16_t *fb = API(0);
    int x1 = x + w, y1 = y + h;
    if (x < 0) x = 0;
    if (y < 0) y = 0;
    if (x1 > W) x1 = W;
    if (y1 > H) y1 = H;
    if (x >= x1 || y >= y1) return;
    if (y < d0) d0 = y;
    if (y1 > d1) d1 = y1;
    for (; y < y1; y++) {
        uint16_t c = y < OURS && !trusted ? arch84_top(color) : color;
        for (int i = x; i < x1; i++) fb[y * W + i] = c;
    }
}

static void text(const char *s, size_t n, int x, int y) {
    for (; n--; s++, x += 10) {
        unsigned c = (unsigned char)*s - 33u;
        if (c > 93) continue;
        unsigned bit = c * (10 * FONT_H);
        for (int r = 0; r < FONT_H; r++)
            for (int i = 0; i < 10; i++, bit++)
                if (ti_font[bit >> 3] >> (bit & 7) & 1) fill(x + i, y - 3 + FONT_TOP + r, 1, 1);
    }
}

/* for arch84_keys.c */
void arch84_say(const char *s, int x, int y, uint16_t c) { uint16_t was = color; color = c; text(s, strlen(s), x, y); color = was; flush(); }
void arch84_blank(int y0, int y1) { uint16_t was = color; color = 0; fill(0, y0, W, y1 - y0); color = was; flush(); }

#define RGB(r, g, b) (uint16_t)(((r) & 0xF8) << 8 | ((g) & 0xFC) << 3 | (b) >> 3)

#define GREY RGB(80, 84, 80)
static void bar(const char *s, size_t n) {
    uint16_t c = color;         /* (a service writes there while a program draws) */
    color = GREY; fill(0, 0, 300, 30);      /* (the system's battery icon is right of it) */
    color = 0xFFFF; text(s, n < 29 ? n : 29, 5, 9);
    color = c;
}

/* the bar of a question that is really from Arch84; NULL: over */
void arch84_asks(const char *s) {
    uint16_t c = color;
    trusted = 1;
    color = s ? RGB(160, 0, 255) : GREY; fill(0, 0, W, 30);
    color = 0xFFFF; text(s ? s : "ARCH84", s ? strlen(s) : 6, 5, 9);
    trusted = 0;
    color = c;
    flush();
}

void arch84_gfx_init(void *a) {
    api = a;
    d0 = H; d1 = 0;
    color = 0; fill(0, 0, W, H);
    color = GREY; fill(0, 0, W, 30);
    color = 0;
    bar("ARCH84", 6);
    flush();
}

/* ti_system.bar(text): in place of ARCH84 in the bar at the top, if there is one now. bar(): the battery, 0 (full) to 7 (empty), and 8 more
 * while it charges. The system measures it now and then and keeps these two (OS 7.1.0.4421, read only): what USB's "battery" is made of. */
static mp_obj_t t_bar(size_t n, const mp_obj_t *a) {
#ifdef ARCH84_WEB
    if (!n) return MP_OBJ_NEW_SMALL_INT(0);
#else
    if (!n) return MP_OBJ_NEW_SMALL_INT((*(volatile uint8_t *)0x20013600 & 7) | (*(volatile uint8_t *)0x20014858 & 1) << 3);
#endif
    volatile uint16_t *p = API(0);
    size_t l;
    /* bar(bytes): the network's strip, the last 12 lines, for a job (A84NU.show). Only where nothing else is: -> was it free? */
    if (mp_obj_is_type(a[0], &mp_type_bytes)) {
        const char *s = mp_obj_str_get_data(a[0], &l);
        p += (H - 12) * W;
        for (size_t i = 0; i < 12 * W; i++) if (p[i] && p[i] != RGB(16, 20, 16)) return mp_const_false;
        for (size_t i = 0; i < 12 * W; i++) p[i] = i / 8 < l && s[i / 8] << i % 8 & 128 ? RGB(16, 20, 16) : 0;
        d0 = d0 < H - 12 ? d0 : H - 12; d1 = H;
        flush();
        return mp_const_true;
    }
    /* bar(bytearray): the same strip with 6 bits in each dot, 2 of each color, all nearly black; the first dot (MARK) says so. 2,879 bytes fit */
    if (mp_obj_is_type(a[0], &mp_type_bytearray)) {
        mp_buffer_info_t b;
        mp_get_buffer_raise(a[0], &b, MP_BUFFER_READ);
        const uint8_t *s = b.buf;
        p += (H - 12) * W;
        for (size_t i = 0; i < 12 * W; i++) if (p[i] & 0xE79C && p[i] != RGB(16, 20, 16)) return mp_const_false;
        for (size_t i = 0; i < 12 * W; i++) {
            size_t at = (i - 1) * 6, k = at >> 3;
            uint32_t v = (k < b.len && i ? s[k] : 0) << 8 | (k + 1 < b.len && i ? s[k + 1] : 0);
            v = v >> (10 - (at & 7)) & 63;
            p[i] = i ? (v >> 4) << 11 | (v >> 2 & 3) << 5 | (v & 3) : 0x0841;
        }
        d0 = d0 < H - 12 ? d0 : H - 12; d1 = H;
        flush();
        return mp_const_true;
    }
    if (*p == GREY) {
        const char *s = mp_obj_str_get_data(a[0], &l);
        bar(s, l);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(t_bar_o, 0, 1, t_bar);

static mp_obj_t g_color(mp_obj_t o) {
    mp_obj_t *c;
    mp_obj_get_array_fixed_n(o, 3, &c);
    int r = mp_obj_get_int(c[0]), g = mp_obj_get_int(c[1]), b = mp_obj_get_int(c[2]);
    color = RGB(r, g, b);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(g_color_o, g_color);

static mp_obj_t g_fill(size_t n, const mp_obj_t *a) {
    (void)n;
    fill(mp_obj_get_int(a[0]), mp_obj_get_int(a[1]), mp_obj_get_int(a[2]), mp_obj_get_int(a[3]));
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(g_fill_o, 4, 4, g_fill);

static mp_obj_t g_text(mp_obj_t s, mp_obj_t x, mp_obj_t y) {
    size_t n;
    const char *p = mp_obj_str_get_data(s, &n);
    text(p, n, mp_obj_get_int(x), mp_obj_get_int(y));
    flush();
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_3(g_text_o, g_text);

static mp_obj_t g_line(size_t n, const mp_obj_t *a) {
    (void)n;
    int x = mp_obj_get_int(a[0]), y = mp_obj_get_int(a[1]);
    int x2 = mp_obj_get_int(a[2]), y2 = mp_obj_get_int(a[3]);
    int dx = x2 > x ? x2 - x : x - x2, dy = y2 > y ? y - y2 : y2 - y, e = dx + dy;
    for (;;) {
        fill(x, y, 1, 1);
        if (x == x2 && y == y2) break;
        int t = 2 * e;
        if (t >= dy) { e += dy; x += x < x2 ? 1 : -1; }
        if (t <= dx) { e += dx; y += y < y2 ? 1 : -1; }
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(g_line_o, 4, 4, g_line);

/* scancode -> the get_key code of ti_system (tools/csc.py) */
static const unsigned char gk[57] = {0,34,24,26,25,0,0,0,0,105,95,85,75,65,55,45,0,104,94,84,74,64,54,44,0,103,93,83,73,63,53,43,33,102,92,82,72,62,52,42,32,0,91,81,71,61,51,41,31,15,14,13,12,11,21,22,23};

/* After 2nd + ON every question for a key is answered with CLEAR (EVOKER's read_key), and once we have ended TI's OS switches off. The OS keeps
 * ten keys at most, so more CLEARs than that at once are no keys. Then: CLEAR for who waits, CLEAR and nothing by turns for who only looks
 * (or it would throw them away for ever); the prompt asks power() and saves. An app that does not end by that: the way out of 2nd + CLEAR. */
#define RAW_CLEAR 15
static unsigned power, next;            /* how many since then; a key that was read too early */
void arch84_way_out(void);
bool arch84_job(void);                  /* arch84_job.c: there is a job, so whoever waits lets it run */
void arch84_wait(bool);
bool arch84_usb_new(void);              /* arch84_usb.c */
void arch84_rest(void) { ((void (*)(uint32_t))API(60))(4); }

/* Nobody presses a key: after `minutes` of that Arch84 ends as after 2nd + ON, and closes EVOKER's list as well. At TI's home screen the OS
 * then switches off by itself (3 minutes); in the list or here it never does, and the battery runs empty. */
static uint8_t minutes = 5, hold, idle, quiet;  /* hold: jobs of the user run; idle: `power` is our doing; quiet: the bar says it already */
static uint32_t since, seen;                    /* the last key; when somebody last stopped waiting for one */
#ifdef ARCH84_WEB
static uint32_t *evoker_off(void) { return NULL; }
static bool charging(void) { return true; }
#else
/* EVOKER 2's own "2nd + ON was pressed" (runtime.S, rt_power_request): poll_key goes straight to read_key, whose first lines load its
 * address. NULL if they are not exactly those. */
static uint32_t *evoker_off(void) {
    const uint16_t *p = (const uint16_t *)((uint32_t)API(28) & ~1u);
    int32_t to;
    if ((uint32_t)API(104) < 6) return NULL;            /* (EVOKER 1.2.1 has it too, but leaves a frozen picture) */
    if ((p[0] & 0xF800) == 0xE000) to = (int32_t)((uint32_t)p[0] << 21) >> 20;          /* b.n */
    else if ((p[0] & 0xFC00) == 0xF000 && (p[1] & 0xF800) == 0xB800) to = (p[0] & 0x3FF) << 12 | (p[1] & 0x7FF) << 1;   /* b.w, forwards */
    else return NULL;
    p = (const uint16_t *)((uint32_t)p + 4 + to);
    if ((uint32_t)p < 0x20000000u || (uint32_t)p >= 0x20180000u) return NULL;
    if (p[0] != 0xB510 || p[1] != 0xF2AF || (p[2] & 0x8F00) != 0x0400 || p[3] != 0x6820 || (p[4] & 0xFD07) != 0xB900) return NULL;
    return (uint32_t *)((((uint32_t)(p + 1) + 4) & ~3u) - ((p[2] >> 4 & 0x700) | (p[2] & 0xFF)));       /* push, adr.w r4, ldr r0, cbnz r0 */
}
static bool charging(void) { return *(volatile uint8_t *)0x20014858 & 1; }      /* (t_bar) */
#endif
/* EVOKER's wait_key (a held arrow again after 500 ms, then every 120), but it gives up after 5 ms */
static unsigned look_key(void) {
    static unsigned held;
    static uint32_t at;
    unsigned k = ((uint16_t (*)(void))API(28))(), d = 4;
    uint32_t t = ((uint32_t (*)(void))API(56))();
    if (k) { held = 0; return k; }
    while (d && !((int (*)(uint16_t))API(128))(d)) d--;
    if (d != held) { held = d; at = t + 500; }
    else if (d && (int32_t)(t - at) >= 0) { at = t + 120; return d; }
    if (!arch84_job()) arch84_rest();
    return 0;
}
static unsigned raw_key(int w) {
    unsigned k = next, n = 0;
    next = 0;
    if (k) return k;
    if (!power) {
        /* (2ND or CLEAR held: the OS does not report a second key meanwhile, so only looking finds 2ND + CLEAR) */
        int (*down)(uint16_t) = (int (*)(uint16_t))API(128);
        if (w && evoker_off()) k = look_key();
        else k = ((uint16_t (*)(void))API(w && !arch84_job() && !down(54) && !down(RAW_CLEAR) ? 24 : 28))();
        if (k != RAW_CLEAR) return k;
        while (n < 12 && (next = ((uint16_t (*)(void))API(28))()) == RAW_CLEAR) n++;
        if (n < 12) return k;
        next = 0;
    }
    if (++power > 2000) {
        if (!idle) arch84_way_out();
        else { power = idle = minutes = 0; return 0; }      /* (a program that takes no CLEAR: nobody asked for this, so nothing is lost) */
    }
    return w || power & 1 ? RAW_CLEAR : 0;
}
bool arch84_powered(void) { return power; }
unsigned arch84_front_key(unsigned);     /* arch84_front.c */
unsigned arch84_front_turn(bool);
/* ti_system.power(): has 2nd + ON been pressed, or no key for so long? power(n): n minutes, 0 is never. power(-1): not now, power(-2): again
 * (A84PJ: jobs). power(-3): Arch84 could not end (the files cannot be saved): never, if it was not 2nd + ON */
static mp_obj_t t_power(size_t n, const mp_obj_t *a) {
    int v = n ? mp_obj_get_int(a[0]) : -4;
    if (v >= 0) minutes = v > 240 ? 240 : v;
    else if (v > -3) { hold = v == -1; since = ((uint32_t (*)(void))API(56))(); }
    else if (v == -3 && idle) power = idle = minutes = 0;
    return mp_obj_new_bool(power);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(t_power_o, 0, 1, t_power);

/* somebody waits, and there is no key */
static void no_key(void) {
    uint32_t t = ((uint32_t (*)(void))API(56))(), most = minutes * 60000u;
    if (!most || hold || power || charging() || !evoker_off()) { since = t; return; }
    if (t - since > most) power = idle = 1;
    else if (t - since > most - 20000 && !quiet) {
        static const char msg[] = "Switching off. Any key: stay";
        volatile uint16_t *p = API(0);
        quiet = 1;
        if (*p == GREY) { bar(msg, sizeof(msg) - 1); flush(); }
    }
}
/* the end of all (embed.c) */
void arch84_end(void) {
    uint32_t *off = idle ? evoker_off() : NULL;
    if (off) *off = 1;
}

static mp_obj_t t_key(mp_obj_t wait) {
    int w = mp_obj_is_true(wait);
    flush();
    if (w) {                            /* (the key of the bridge, 32, is nobody's; after a long command the time starts anew) */
        uint32_t t = ((uint32_t (*)(void))API(56))();
        if (t - seen > 3000) since = t;
    }
    for (;;) {
        unsigned k = 0;
        if (w) { uint16_t c = color; k = arch84_front_turn(true); color = c; }
        if (k) return MP_OBJ_NEW_SMALL_INT(k);
        k = raw_key(w);
        k = arch84_front_key(k < sizeof(gk) ? gk[k] : 0);
        if (k == 32 && arch84_job() && arch84_usb_new()) {      /* the key of a message from the bridge: no key, and the job that waits for it is next */
            k = 0;
            arch84_wait(true);
        }
        arch84_check_keys(NULL);
        if (k || w) seen = ((uint32_t (*)(void))API(56))();
        if (k && k != 32) { since = seen; quiet = 0; }
        if (k || !w) return MP_OBJ_NEW_SMALL_INT(k);
        no_key();
        if (arch84_job()) arch84_wait(false);
    }
}
static MP_DEFINE_CONST_FUN_OBJ_1(t_key_o, t_key);

void arch84_console_clear(void);        /* embed.c */
static mp_obj_t t_clr(void) { d0 = H; d1 = 0; arch84_console_clear(); return mp_const_none; }
static MP_DEFINE_CONST_FUN_OBJ_0(t_clr_o, t_clr);

extern const mp_obj_fun_builtin_var_t arch84_net_o;      /* arch84_net.c */
extern const mp_obj_fun_builtin_var_t arch84_cvm_o;      /* arch84_cvm.c */
extern const mp_obj_fun_builtin_fixed_t arch84_chip8_o;  /* arch84_chip8.c */
static const mp_rom_map_elem_t g_tab[] = {
    { MP_ROM_QSTR(MP_QSTR_setColor), MP_ROM_PTR(&g_color_o) },
    { MP_ROM_QSTR(MP_QSTR_fillRect), MP_ROM_PTR(&g_fill_o) },
    { MP_ROM_QSTR(MP_QSTR_drawString), MP_ROM_PTR(&g_text_o) },
    { MP_ROM_QSTR(MP_QSTR_drawLine), MP_ROM_PTR(&g_line_o) },
    { MP_ROM_QSTR(MP_QSTR_net), MP_ROM_PTR(&arch84_net_o) },
    { MP_ROM_QSTR(MP_QSTR_cvm), MP_ROM_PTR(&arch84_cvm_o) },
    { MP_ROM_QSTR(MP_QSTR_chip8), MP_ROM_PTR(&arch84_chip8_o) },
};
static MP_DEFINE_CONST_DICT(g_dict, g_tab);
const mp_obj_module_t arch84_ti_graphics = { .base = { &mp_type_module }, .globals = (mp_obj_dict_t *)&g_dict };

/* time: EVOKER's counter of milliseconds since the calculator started */
static uint32_t ticks(void) { return ((uint32_t (*)(void))API(56))(); }
uint32_t arch84_ms(void) { return ticks(); }           /* for the native module (arch84_mod.c) */
static mp_obj_t c_ms(void) { return MP_OBJ_NEW_SMALL_INT(ticks() & 0x3FFFFFFF); }
static MP_DEFINE_CONST_FUN_OBJ_0(c_ms_o, c_ms);
static mp_obj_t c_diff(mp_obj_t a, mp_obj_t b) {        /* right across the wrap, up to 6 days either way */
    uint32_t d = mp_obj_get_int(a) - mp_obj_get_int(b);
    return MP_OBJ_NEW_SMALL_INT((int32_t)(d << 2) >> 2);
}
static MP_DEFINE_CONST_FUN_OBJ_2(c_diff_o, c_diff);
/* whole seconds, from the clock chip (seconds, minutes, hours, days). TI never sets it: a reboot starts it at 0. */
#ifdef ARCH84_WEB                       /* native/web/web.c has what is the chip's here */
uint32_t arch84_web_clock(void), arch84_web_mark(int);
void arch84_web_random(void *, uint32_t);
void arch84_web_sha(const void *, uint32_t, uint8_t *);
#endif
static mp_obj_t c_mono(void) {
#ifdef ARCH84_WEB
    return MP_OBJ_NEW_SMALL_INT(arch84_web_clock() & 0x3FFFFFFF);
#else
    volatile uint32_t *r = (volatile uint32_t *)0x40102000;
    uint32_t s, t;
    do { s = r[0]; t = ((r[3] * 24 + r[2]) * 60 + r[1]) * 60 + s; } while (s != r[0]);
    return MP_OBJ_NEW_SMALL_INT(t & 0x3FFFFFFF);
#endif
}
static MP_DEFINE_CONST_FUN_OBJ_0(c_mono_o, c_mono);
/* time.mark(n): remember 15 bits until the next reboot, in the chip's alarm (it is off, and an hour from 24 to 31 never comes);
 * time.mark(): that number, or -1 after a reboot. The chip has no other register to spare (+0x1C keeps nothing). */
static mp_obj_t c_mark(size_t n, const mp_obj_t *a) {
#ifdef ARCH84_WEB
    return MP_OBJ_NEW_SMALL_INT((int)arch84_web_mark(n ? mp_obj_get_int(a[0]) : -1));
#else
    volatile uint32_t *r = (volatile uint32_t *)0x40102010;
    if (n) {
        uint32_t v = mp_obj_get_int(a[0]);
        r[0] = v & 63; r[1] = v >> 6 & 63; r[2] = 24 | (v >> 12 & 7);
    }
    return MP_OBJ_NEW_SMALL_INT((r[2] & 24) == 24 ? (int)((r[2] & 7) << 12 | (r[1] & 63) << 6 | (r[0] & 63)) : -1);
#endif
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(c_mark_o, 0, 1, c_mark);
static mp_obj_t c_sleep(mp_obj_t s) {
    mp_float_t t = mp_obj_get_float(s);
    flush();
    uint16_t c = color;
    arch84_front_turn(false);
    color = c;
    uint32_t n = t > 0 ? (uint32_t)(t * 1000) : 0, k = ticks();
    if (arch84_job()) do {          /* (sleep(0): only the others' turn) */
        arch84_wait(!n);
        arch84_check_keys(NULL);
    } while (ticks() - k < n);
    k = ticks() - k;
    for (n = k < n ? n - k : 0; n; n -= k) {     /* in pieces: 2ND + CLEAR must work meanwhile */
        k = n < 100 ? n : 100;
        ((void (*)(uint32_t))API(60))(k);
        arch84_check_keys(NULL);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(c_sleep_o, c_sleep);
mp_obj_t arch84_job_start(size_t, const mp_obj_t *);
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(c_job_o, 1, 2, arch84_job_start);
/* time.urandom(n): n bytes (1 to 256) of the chip's random number generator. It is on the secure side, where an app must not reach; this is
 * the OS's own function for it (psa_generate_random, service 0x40000100, OS 7.1.0.4421), which it uses itself. The emulator's gives the
 * same numbers after each start. */
#ifndef ARCH84_WEB
#include "arch84_crypt.h"
#endif
static mp_obj_t c_urandom(mp_obj_t n) {
    vstr_t v;
    vstr_init_len(&v, ((mp_obj_get_int(n) - 1) & 255) + 1);
#ifdef ARCH84_WEB
    arch84_web_random(v.buf, v.len);
#else
    if (!arch84_random(v.buf, v.len)) mp_raise_ValueError(NULL);
#endif
    return mp_obj_new_str_from_vstr(&mp_type_bytes, &v);
}
static MP_DEFINE_CONST_FUN_OBJ_1(c_urandom_o, c_urandom);
/* SHA-256 of n bytes at p, by the chip: the same service (psa_hash_compute, function 0x300). Its request is 56 bytes: the algorithm in the
 * second word, the function in the eleventh. */
#ifdef ARCH84_WEB
#define sha arch84_web_sha
#else
int arch84_random(void *to, uint32_t n) { return !((int (*)(void *, uint32_t))0x162885u)(to, n); }
int arch84_sha(const void *p, uint32_t n, uint8_t *to) {
    uint32_t rq[14] = {0, 0x02000009u}, in[4] = {(uint32_t)rq, 56, (uint32_t)p, n}, out[2] = {(uint32_t)to, 32};
    rq[10] = 0x300;
    return !((int (*)(uint32_t, uint32_t, void *, uint32_t, void *, uint32_t))0x16283Du)(0x40000100u, 0, in, 2, out, 1);
}
static void sha(const void *p, uint32_t n, uint8_t *to) { if (!arch84_sha(p, n, to)) mp_raise_ValueError(NULL); }
#endif

/* time.kdf(password, salt, rounds): 32 bytes, PBKDF2-HMAC-SHA256 (test_passwords.py compares it with Python's). At most 64 and 28 bytes. */
static mp_obj_t c_kdf(mp_obj_t pw, mp_obj_t salt, mp_obj_t rounds) {
    mp_buffer_info_t k, s;
    uint8_t a[96], b[96], h[32] = {0};          /* the inner block and what follows it; the outer one */
    mp_get_buffer_raise(pw, &k, MP_BUFFER_READ);
    mp_get_buffer_raise(salt, &s, MP_BUFFER_READ);
    if (k.len > 64 || s.len > 28) mp_raise_ValueError(NULL);
    memset(a, 0, 96);
    memcpy(a, k.buf, k.len);
    for (int i = 0; i < 64; i++) { b[i] = a[i] ^ 0x5C; a[i] ^= 0x36; }
    memcpy(a + 64, s.buf, s.len);
    a[64 + s.len + 3] = 1;
    uint32_t n = 64 + s.len + 4;
    for (mp_int_t r = mp_obj_get_int(rounds); r > 0; r--) {
        sha(a, n, b + 64);
        sha(b, 96, a + 64);
        n = 96;
        for (int i = 0; i < 32; i++) h[i] ^= a[64 + i];
    }
    return mp_obj_new_bytes(h, 32);
}
static MP_DEFINE_CONST_FUN_OBJ_3(c_kdf_o, c_kdf);
#ifndef ARCH84_WEB
/* time.sha1(bytes): 20 bytes */
static mp_obj_t c_sha1(mp_obj_t b) {
    mp_buffer_info_t k;
    uint8_t h[20];
    mp_get_buffer_raise(b, &k, MP_BUFFER_READ);
    arch84_sha1(k.buf, k.len, h);
    return mp_obj_new_bytes(h, 20);
}
static MP_DEFINE_CONST_FUN_OBJ_1(c_sha1_o, c_sha1);
mp_obj_t arch84_net_call(size_t, const mp_obj_t *);         /* arch84_mod.c */
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(c_net_o, 0, 2, arch84_net_call);
mp_obj_t arch84_tls_call(size_t, const mp_obj_t *);
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(c_tls_o, 0, 2, arch84_tls_call);
#endif
extern const mp_obj_fun_builtin_var_t arch84_front_o, arch84_screen_o;
extern const mp_obj_fun_builtin_fixed_t arch84_cards_o;
mp_obj_t arch84_apps(size_t, const mp_obj_t *);
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(c_apps_o, 0, 2, arch84_apps);
static const mp_rom_map_elem_t c_tab[] = {
#ifndef ARCH84_WEB
    { MP_ROM_QSTR(MP_QSTR_sha1), MP_ROM_PTR(&c_sha1_o) },
    { MP_ROM_QSTR(MP_QSTR_net), MP_ROM_PTR(&c_net_o) },
    { MP_ROM_QSTR(MP_QSTR_tls), MP_ROM_PTR(&c_tls_o) },
    { MP_ROM_QSTR(MP_QSTR_front), MP_ROM_PTR(&arch84_front_o) },
    { MP_ROM_QSTR(MP_QSTR_cards), MP_ROM_PTR(&arch84_cards_o) },
#endif
    { MP_ROM_QSTR(MP_QSTR_screen), MP_ROM_PTR(&arch84_screen_o) },
    { MP_ROM_QSTR(MP_QSTR_apps), MP_ROM_PTR(&c_apps_o) },
    { MP_ROM_QSTR(MP_QSTR_urandom), MP_ROM_PTR(&c_urandom_o) },
    { MP_ROM_QSTR(MP_QSTR_kdf), MP_ROM_PTR(&c_kdf_o) },
    { MP_ROM_QSTR(MP_QSTR_ticks_ms), MP_ROM_PTR(&c_ms_o) },
    { MP_ROM_QSTR(MP_QSTR_ticks_diff), MP_ROM_PTR(&c_diff_o) },
    { MP_ROM_QSTR(MP_QSTR_monotonic), MP_ROM_PTR(&c_mono_o) },
    { MP_ROM_QSTR(MP_QSTR_mark), MP_ROM_PTR(&c_mark_o) },
    { MP_ROM_QSTR(MP_QSTR_sleep), MP_ROM_PTR(&c_sleep_o) },
#ifndef ARCH84_WEB
    { MP_ROM_QSTR(MP_QSTR_job), MP_ROM_PTR(&c_job_o) },
#endif
};
static MP_DEFINE_CONST_DICT(c_dict, c_tab);
const mp_obj_module_t arch84_time = { .base = { &mp_type_module }, .globals = (mp_obj_dict_t *)&c_dict };

mp_obj_t arch84_store_list(mp_obj_t, mp_obj_t), arch84_recall_list(mp_obj_t), arch84_del_list(mp_obj_t), arch84_archive_free(void), arch84_usb_frame(mp_obj_t);
static MP_DEFINE_CONST_FUN_OBJ_1(t_usb_o, arch84_usb_frame);
static MP_DEFINE_CONST_FUN_OBJ_2(t_store_o, arch84_store_list);
static MP_DEFINE_CONST_FUN_OBJ_1(t_recall_o, arch84_recall_list);
static MP_DEFINE_CONST_FUN_OBJ_1(t_del_o, arch84_del_list);
static MP_DEFINE_CONST_FUN_OBJ_0(t_free_o, arch84_archive_free);
#ifndef ARCH84_WEB
mp_obj_t arch84_crypt(mp_obj_t), arch84_lists(mp_obj_t);
static MP_DEFINE_CONST_FUN_OBJ_1(t_lists_o, arch84_lists);
static MP_DEFINE_CONST_FUN_OBJ_1(t_crypt_o, arch84_crypt);
/* inflate(buffer, position, size) -> (bytes, position behind it): one zlib stream (packs of git) */
int arch84_inflate(const uint8_t *in, uint32_t n, uint32_t *at, uint8_t *out, uint32_t size);
static mp_obj_t t_inflate(mp_obj_t buf, mp_obj_t pos, mp_obj_t size) {
    mp_buffer_info_t b;
    vstr_t v;
    mp_get_buffer_raise(buf, &b, MP_BUFFER_READ);
    uint32_t at = mp_obj_get_int(pos), n = mp_obj_get_int(size);
    if (n > 2000000) mp_raise_ValueError(NULL);
    vstr_init_len(&v, n);
    if (!arch84_inflate(b.buf, b.len, &at, (uint8_t *)v.buf, n)) mp_raise_ValueError(NULL);
    mp_obj_t r[2] = { mp_obj_new_str_from_vstr(&mp_type_bytes, &v), MP_OBJ_NEW_SMALL_INT(at) };
    return mp_obj_new_tuple(2, r);
}
static MP_DEFINE_CONST_FUN_OBJ_3(t_inflate_o, t_inflate);
#endif
mp_obj_t arch84_part(size_t, const mp_obj_t *);
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(t_part_o, 0, 3, arch84_part);
extern int arch84_again;        /* restart(): once Arch84 has ended, the loader starts it anew (a new version, if there is one) */
static mp_obj_t t_restart(void) { arch84_again = 1; return mp_const_none; }
static MP_DEFINE_CONST_FUN_OBJ_0(t_restart_o, t_restart);
mp_obj_t arch84_lz(mp_obj_t), arch84_unlz(size_t, const mp_obj_t *), arch84_adler(mp_obj_t, mp_obj_t, mp_obj_t);
static MP_DEFINE_CONST_FUN_OBJ_1(t_lz_o, arch84_lz);
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(t_unlz_o, 6, 6, arch84_unlz);
static MP_DEFINE_CONST_FUN_OBJ_3(t_adler_o, arch84_adler);

static const mp_rom_map_elem_t t_tab[] = {
    { MP_ROM_QSTR(MP_QSTR_get_key), MP_ROM_PTR(&t_key_o) },
    { MP_ROM_QSTR(MP_QSTR_disp_clr), MP_ROM_PTR(&t_clr_o) },
    { MP_ROM_QSTR(MP_QSTR_power), MP_ROM_PTR(&t_power_o) },
    { MP_ROM_QSTR(MP_QSTR_bar), MP_ROM_PTR(&t_bar_o) },
    { MP_ROM_QSTR(MP_QSTR_store_list), MP_ROM_PTR(&t_store_o) },
    { MP_ROM_QSTR(MP_QSTR_recall_list), MP_ROM_PTR(&t_recall_o) },
    { MP_ROM_QSTR(MP_QSTR_del_list), MP_ROM_PTR(&t_del_o) },
    { MP_ROM_QSTR(MP_QSTR_archive_free), MP_ROM_PTR(&t_free_o) },
    { MP_ROM_QSTR(MP_QSTR_part), MP_ROM_PTR(&t_part_o) },
#ifndef ARCH84_WEB
    { MP_ROM_QSTR(MP_QSTR_crypt), MP_ROM_PTR(&t_crypt_o) },
    { MP_ROM_QSTR(MP_QSTR_lists), MP_ROM_PTR(&t_lists_o) },
    { MP_ROM_QSTR(MP_QSTR_inflate), MP_ROM_PTR(&t_inflate_o) },
#endif
    { MP_ROM_QSTR(MP_QSTR_restart), MP_ROM_PTR(&t_restart_o) },
    { MP_ROM_QSTR(MP_QSTR_usb_frame), MP_ROM_PTR(&t_usb_o) },
    { MP_ROM_QSTR(MP_QSTR_lz), MP_ROM_PTR(&t_lz_o) },
    { MP_ROM_QSTR(MP_QSTR_unlz), MP_ROM_PTR(&t_unlz_o) },
    { MP_ROM_QSTR(MP_QSTR_adler), MP_ROM_PTR(&t_adler_o) },
};
static MP_DEFINE_CONST_DICT(t_dict, t_tab);
const mp_obj_module_t arch84_ti_system = { .base = { &mp_type_module }, .globals = (mp_obj_dict_t *)&t_dict };
