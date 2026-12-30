/* arch84_net.c: ti_graphics.net, a surface over a square, turned and drawn (plot3d, A84QB). Whole numbers only: the processor has no
 * unit for the others.
 *
 * net(heights, n, turn_cos, turn_sin, tilt_cos, tilt_sin): heights are n * n int16 (row by row, x first, y from the front), -1000 to 1000,
 * and -32768 where there is nothing. Sines and cosines are times 1024, the tilt is 0 to 90 degrees. The view is a parallel one, and the
 * cells are painted from the farthest to the nearest: then what is behind is always painted over, without a depth for every dot.
 *
 * What is written to the picture is seen at once, so painting there would flicker. It is painted in a strip of memory instead, and copied when
 * the strip is done; the whole picture would need 122 KB. Rows 30 to 219 are painted, with black where nothing is. */
#include <stdint.h>
#define W 320
#define TOP 30                          /* below the bar */
#define END 220
#define STRIP 38                        /* rows at once: a fifth */
#define NONE (-32768)

typedef struct { int x, y; } dot;
typedef struct { uint16_t *p; int y0, y1; } strip;

static void span(const strip *s, int y, int a, int b, uint16_t c) {
    if (y < s->y0 || y >= s->y1) return;
    if (a > b) { int t = a; a = b; b = t; }
    if (a < 0) a = 0;
    if (b >= W) b = W - 1;
    uint16_t *r = s->p + (y - s->y0) * W;
    for (int i = a; i <= b; i++) r[i] = c;
}

static void tri(const strip *s, dot a, dot b, dot c, uint16_t col) {
    dot t;
    if (a.y > b.y) { t = a; a = b; b = t; }
    if (b.y > c.y) { t = b; b = c; c = t; }
    if (a.y > b.y) { t = a; a = b; b = t; }
    for (int y = a.y > s->y0 ? a.y : s->y0; y <= c.y && y < s->y1; y++) {
        int l = c.y == a.y ? c.x : a.x + (c.x - a.x) * (y - a.y) / (c.y - a.y);
        int r = y < b.y ? a.x + (b.x - a.x) * (y - a.y) / (b.y - a.y) : c.y == b.y ? b.x : b.x + (c.x - b.x) * (y - b.y) / (c.y - b.y);
        span(s, y, l, r, col);
        if (y == b.y) span(s, y, l, b.x, col);
    }
}

static void line(const strip *s, dot a, dot b, uint16_t c) {
    int dx = b.x > a.x ? b.x - a.x : a.x - b.x, dy = b.y > a.y ? a.y - b.y : b.y - a.y, e = dx + dy;
    for (;;) {
        span(s, a.y, a.x, a.x, c);
        if (a.x == b.x && a.y == b.y) return;
        int t = 2 * e;
        if (t >= dy) { e += dy; a.x += a.x < b.x ? 1 : -1; }
        if (t <= dx) { e += dx; a.y += a.y < b.y ? 1 : -1; }
    }
}

/* blue, green, yellow, red: -1000 to 1000; dark: for the edges */
static uint16_t shade(int z, int dark) {
    int t = z < -1000 ? 0 : z > 1000 ? 2000 : z + 1000, r, g, b;
    if (t < 700) { r = 40; g = 60 + t * 160 / 700; b = 230 - t * 150 / 700; }
    else if (t < 1300) { r = 40 + (t - 700) * 195 / 600; g = 220; b = 80 - (t - 700) * 50 / 600; }
    else { r = 235; g = 220 - (t - 1300) * 170 / 700; b = 30; }
    if (dark) { r /= 3; g /= 3; b /= 3; }
    return (uint16_t)((r & 0xF8) << 8 | (g & 0xFC) << 3 | b >> 3);
}

static void paint(const strip *s, const int16_t *z, int n, int ct, int st, int cl, int sl) {
    for (int p = 0; p < n - 1; p++)
        for (int q = 0; q < n - 1; q++) {
            /* far is where x * st + y * ct is large */
            int i = st > 0 ? n - 2 - p : p, j = ct > 0 ? n - 2 - q : q, sum = 0, k;
            dot d[4];
            for (k = 0; k < 4; k++) {
                int a = i + (k == 1 || k == 2), b = j + (k >= 2), h = z[b * n + a];
                if (h == NONE) break;
                if (h < -1500) h = -1500;
                if (h > 1500) h = 1500;
                int x = 2000 * a / (n - 1) - 1000, y = 2000 * b / (n - 1) - 1000;
                int u = (x * ct - y * st) / 1024, v = (x * st + y * ct) / 1024;
                d[k].x = W / 2 + u * 100 / 1000;
                d[k].y = 125 - ((h * 7 / 10 * cl + v * sl) / 1024) * 60 / 1000;
                sum += h;
            }
            if (k < 4) continue;
            int lo = d[0].y, hi = lo;
            for (k = 1; k < 4; k++) { if (d[k].y < lo) lo = d[k].y; if (d[k].y > hi) hi = d[k].y; }
            if (hi < s->y0 || lo >= s->y1) continue;
            tri(s, d[0], d[1], d[2], shade(sum / 4, 0));
            tri(s, d[0], d[2], d[3], shade(sum / 4, 0));
            for (k = 0; k < 4; k++) line(s, d[k], d[(k + 1) & 3], shade(sum / 4, 1));
        }
}

/* buf: rows * W dots */
void arch84_net_draw(uint16_t *fb, uint16_t *buf, int rows, const int16_t *z, int n, int ct, int st, int cl, int sl) {
    for (int y = TOP; y < END; y += rows) {
        strip s = { buf, y, y + rows < END ? y + rows : END };
        int k = (s.y1 - y) * W;
        for (int i = 0; i < k; i++) buf[i] = 0;
        paint(&s, z, n, ct, st, cl, sl);
        for (int i = 0; i < k; i++) fb[y * W + i] = buf[i];
    }
}

#ifndef HOST
#include "py/runtime.h"
void *arch84_api(void);
void arch84_rows(int, int);             /* arch84_gfx.c: these are to be shown */

static mp_obj_t net(size_t k, const mp_obj_t *a) {
    (void)k;
    mp_buffer_info_t b;
    mp_get_buffer_raise(a[0], &b, MP_BUFFER_READ);
    int n = mp_obj_get_int(a[1]), v[4];
    if (n < 2 || n > 99 || b.len < (size_t)(2 * n * n) || (uintptr_t)b.buf & 1) mp_raise_ValueError(MP_ERROR_TEXT("size"));
    for (int i = 0; i < 4; i++) {
        v[i] = mp_obj_get_int(a[2 + i]);
        if (v[i] < -1024 || v[i] > 1024) mp_raise_ValueError(MP_ERROR_TEXT("angle"));
    }
    int rows = STRIP;
    uint16_t *buf;
    while (!(buf = m_new_maybe(uint16_t, rows * W)))
        if ((rows /= 2) < 4) mp_raise_type(&mp_type_MemoryError);
    arch84_net_draw(*(uint16_t **)arch84_api(), buf, rows, b.buf, n, v[0], v[1], v[2], v[3]);
    m_del(uint16_t, buf, rows * W);
    arch84_rows(TOP, END);
    return mp_const_none;
}
MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(arch84_net_o, 6, 6, net);
#endif
