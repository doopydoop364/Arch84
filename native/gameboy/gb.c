/* Everything around the processor: memory, time, the picture, buttons. */
#include "gb.h"

void gb_run(gb *g);
#define IO(a) g->io[(a) - 0xFF00]
#define IE g->hram[0x7F]
#define LCDC IO(0xFF40)
#define STAT IO(0xFF41)
#define IF IO(0xFF0F)
enum { VBLANK = 1, LCD = 2, TIMER = 4, CABLE = 8, BUTTON = 16 };
#define SENDS ((IO(0xFF02) & 0x81) == 0x81)

static void clear(void *p, uint32_t n) { for (uint8_t *b = p; n--; ) *b++ = 0; }

/* ---- memory */
static void banks(gb *g) {
    uint32_t n = g->bank, last = (g->rom_size >> 14) - 1;
    if (g->mbc == 1) n |= g->bank_hi << 5;
    const uint8_t *p = g->rom + ((n & last) << 14) - 0x4000;
    for (int i = 4; i < 8; i++) g->rd[i] = p;
    if (g->mbc == 1) {                  /* (large ones: the first half can be another one, too) */
        p = g->rom + (((g->mode ? g->bank_hi << 5 : 0) & last) << 14);
        for (int i = 0; i < 4; i++) g->rd[i] = p;
    }
    if (g->mbc == 2) return;            /* its 512 half bytes: by hand */
    uint8_t *r = 0;
    if (g->ram_on && g->ram_size && !(g->mbc == 3 && g->bank_hi > 3)) {
        uint32_t b = g->mbc == 1 && !g->mode ? 0 : g->bank_hi;
        r = g->ram + ((b << 13) & (g->ram_size - 1)) - 0xA000;
    }
    g->rd[10] = g->rd[11] = g->wr[10] = g->wr[11] = r;
}

static void cartridge(gb *g, uint32_t a, uint32_t v) {
    if (!g->mbc) return;
    if (g->mbc == 2) {
        if (a >= 0x4000) return;
        if (a & 256) g->bank = v & 15 ? v & 15 : 1; else g->ram_on = (v & 15) == 10;
        banks(g);
        return;
    }
    if (a < 0x2000) g->ram_on = (v & 15) == 10;
    else if (a < 0x4000) {
        if (g->mbc == 5) g->bank = a < 0x3000 ? (g->bank & 256) | v : (g->bank & 255) | (v & 1) << 8;
        else { v &= g->mbc == 1 ? 31 : g->rom_size > 0x200000 ? 255 : 127; g->bank = v ? v : 1; }
    } else if (a < 0x6000) g->bank_hi = v & (g->mbc == 1 ? 3 : 15);
    else g->mode = v & 1;
    banks(g);
}

/* ---- the timer: TIMA counts every 256, 4, 16 or 64 cycles, when DIV's counter does */
static const uint8_t shift[4] = { 8, 2, 4, 6 };
static void timer(gb *g) {
    if (g->over && g->now != g->tima_at) { g->over = 0; IO(0xFF05) = IO(0xFF06); IF |= TIMER; }
    if (!(IO(0xFF07) & 4)) { g->tima_at = g->now; return; }
    uint32_t s = shift[IO(0xFF07) & 3], n = (((g->now - g->div_at) >> s) - ((g->tima_at - g->div_at) >> s)) & (~0u >> s), t = IO(0xFF05) + n;
    g->tima_at = g->now;
    if (t > 255) {
        uint32_t tma = IO(0xFF06);
        if (t == 256 && !((g->now - g->div_at) & ((1 << s) - 1))) { g->over = 1; t = 0; }     /* (just now: TMA and the interrupt come a cycle later) */
        else { IF |= TIMER; t = tma + (t - 256) % (256 - tma); }
    }
    IO(0xFF05) = t;
}

/* (it counts when a bit of DIV's counter goes from 1 to 0, also when a write does that) */
static uint32_t high(gb *g) { return IO(0xFF07) & 4 && (g->now - g->div_at) >> (shift[IO(0xFF07) & 3] - 1) & 1; }
static void tick(gb *g) { if (!++IO(0xFF05)) g->over = 1; }

static void compare(gb *g) {            /* LY and LYC */
    int same = g->ly == IO(0xFF45);
    if (same && !(STAT & 4) && STAT & 0x40) IF |= LCD;
    STAT = (STAT & ~4) | same << 2;
}

/* bits that read as 1. NR52 says that no channel plays: a game that waits for the end of a sound goes on */
static const uint8_t none[48] = { [2] = 0x7E, 255, [8] = 255, 255, 255, 255, 255, 255, 255,
    [16] = 0x80, 0x3F, 0, 255, 0xBF, 255, 0x3F, 0, 255, 0xBF, 0x7F, 255, 0x9F, 255, 0xBF, 255, 255, 0, 0, 0xBF, 0, 0, 0x70, 255, 255, 255, 255, 255, 255, 255, 255, 255 };

uint8_t gb_io_read(gb *g, uint16_t a) {
    if (a < 0xF000) return g->mbc == 2 && g->ram_on ? g->ram[a & 511] | 0xF0 : 255;      /* cartridge RAM that is off */
    if (a < 0xFE00) return g->wram[a & 0x1FFF];
    if (a < 0xFEA0) return g->oam[a - 0xFE00];
    if (a < 0xFF00) return 255;
    if (a >= 0xFF80) return g->hram[a - 0xFF80];
    switch (a & 127) {
    case 0x00: {
        uint32_t k = 15, p = IO(0xFF00);
        if (!(p & 16)) k &= ~g->keys;
        if (!(p & 32)) k &= ~(g->keys >> 4);
        return 0xC0 | (p & 0x30) | (k & 15);
    }
    case 0x04: return (g->now - g->div_at) >> 6;
    case 0x05: timer(g); return IO(0xFF05);
    case 0x07: return IO(0xFF07) | 0xF8;
    case 0x0F: timer(g); return IF | 0xE0;
    case 0x41: {
        uint32_t t = g->now - g->line_at, m = 0;
        if (LCDC & 0x80) m = g->ly >= 144 ? 1 : t < 20 ? 2 : t < 63 ? 3 : 0;
        return 0x80 | (STAT & 0x7C) | m;
    }
    case 0x44: return g->ly;
    default: return IO(a) | (a < 0xFF30 ? none[a & 63] : a < 0xFF4C ? 0 : 255);
    }
}

void gb_io_write(gb *g, uint16_t a, uint8_t v) {
    if (a < 0x8000) { cartridge(g, a, v); return; }
    if (a < 0xF000) { if (g->mbc == 2 && g->ram_on) g->ram[a & 511] = v & 15; return; }
    if (a < 0xFE00) { g->wram[a & 0x1FFF] = v; return; }
    if (a < 0xFEA0) { g->oam[a - 0xFE00] = v; return; }
    if (a < 0xFF00) return;
    g->stop = g->now;                   /* (the next thing to happen can be another one now) */
    if (a >= 0xFF80) { g->hram[a - 0xFF80] = v; return; }
    switch (a & 127) {
    case 0x02:                          /* the cable, with nobody at the other end: a byte of ones comes in */
        IO(0xFF02) = v;
        g->sent_at = g->now + 1024;
        break;
    case 0x04:
        timer(g);
        if (high(g)) tick(g);
        g->div_at = g->tima_at = g->now;
        break;
    case 0x05: timer(g); g->over = 0; IO(a) = v; break;
    case 0x06: timer(g); IO(a) = v; break;
    case 0x07: {
        timer(g);
        uint32_t old = high(g);
        IO(0xFF07) = v;
        if (old && !high(g)) tick(g);
        break;
    }
    case 0x40:
        if ((LCDC ^ v) & 0x80) { g->ly = 0; g->wline = g->window = 0; g->again = v >> 7; }
        LCDC = v;
        break;
    case 0x41: STAT = (STAT & 7) | (v & 0x78); break;
    case 0x26: IO(0xFF26) = v & 0x80; break;
    case 0x44: break;
    case 0x45: IO(0xFF45) = v; if (LCDC & 0x80) compare(g); break;
    case 0x46:
        IO(0xFF46) = v;
        for (uint32_t i = 0, s = v << 8; i < 0xA0; i++, s++) { if (s >= 0xE000) s -= 0x2000; g->oam[i] = g->rd[s >> 12] ? g->rd[s >> 12][s] : gb_io_read(g, s); }
        break;
    default: IO(a) = v;
    }
}

/* ---- one line of the picture */
/* A dot is the background's number (two bits); a sprite on it adds 4 and its shade times 8. So what shade it has stands in g->shade, and the
 * background's palette is looked at once in a line, not for each dot. Four dots at a time: a byte each */
static const uint32_t four[16] = { 0x00000000, 0x01000000, 0x00010000, 0x01010000, 0x00000100, 0x01000100, 0x00010100, 0x01010100,
                                   0x00000001, 0x01000001, 0x00010001, 0x01010001, 0x00000101, 0x01000101, 0x00010101, 0x01010101 };

/* whole tiles from x on, up to the right edge; what sticks out has room in g->line */
static void tiles(gb *g, uint8_t *out, int x, uint32_t map, uint32_t sx, uint32_t sy) {
    const uint8_t *m = g->vram + map + (sy >> 3) * 32, *low = g->vram + (LCDC & 16 ? 0 : 0x1000) + (sy & 7) * 2, *high = g->vram + (sy & 7) * 2;
    uint32_t col = sx >> 3;
    for (x -= sx & 7; x < 160; x += 8) {
        uint32_t t = m[col++ & 31], d[2];
        const uint8_t *p = (t < 128 ? low : high) + t * 16;
        d[0] = four[p[0] >> 4] | four[p[1] >> 4] << 1;
        d[1] = four[p[0] & 15] | four[p[1] & 15] << 1;
        __builtin_memcpy(out + x, d, 8);
    }
}

static const uint8_t *draw(gb *g) {
    uint8_t *out = g->line + 8;
    uint32_t y = g->ly, c = LCDC;
    for (int i = 0; i < 4; i++) g->shade[i] = IO(0xFF47) >> 2 * i & 3;
    if (c & 1) {
        int wx = IO(0xFF4B) - 7, win = (c & 32) && g->window && wx < 160;
        if (!win || wx > 0) tiles(g, out, 0, c & 8 ? 0x1C00 : 0x1800, IO(0xFF43), (y + IO(0xFF42)) & 255);
        if (win) tiles(g, out, wx, c & 64 ? 0x1C00 : 0x1800, 0, g->wline++);
    } else clear(out, 160);
    if (!(c & 2)) return out;
    /* the first ten sprites of the line; of two at one place the one further left is in front, then the earlier one */
    int found = 0, h = c & 4 ? 16 : 8;
    const uint8_t *s[10];
    for (const uint8_t *o = g->oam; o < g->oam + 0xA0 && found < 10; o += 4)
        if (y + 16 - o[0] < (uint32_t)h) {
            int k = found++;
            for (; k && s[k - 1][1] > o[1]; k--) s[k] = s[k - 1];
            s[k] = o;
        }
    while (found--) {                   /* from the back: one in front takes the dot, also when it is behind the background itself */
        const uint8_t *o = s[found];
        uint32_t r = y + 16 - o[0], t = o[2], pal = IO(o[3] & 16 ? 0xFF49 : 0xFF48);
        if (!o[1] || o[1] >= 168) continue;
        if (o[3] & 64) r = h - 1 - r;
        if (h == 16) t &= 254;
        const uint8_t *p = g->vram + t * 16 + r * 2;
        uint32_t lo = p[0], hi = p[1] << 1;
        uint8_t *to = out + o[1] - 8;
        int step = 1;
        if (o[3] & 32) { to += 7; step = -1; }
        for (int i = 7; i >= 0; i--, to += step) {
            uint32_t v = (lo >> i & 1) | (hi >> i & 2);
            if (!v) continue;
            uint32_t b = *to & 3;
            *to = b && o[3] & 128 ? b : b | 4 | (pal >> 2 * v & 3) << 3;
        }
    }
    return out;
}

/* ---- time */
static void until(gb *g, uint32_t t) {
    while ((int32_t)(g->now - t) < 0 && !g->bad) {
        timer(g);
        if (SENDS && (int32_t)(g->now - g->sent_at) >= 0) { IO(0xFF01) = 255; IO(0xFF02) &= 0x7F; IF |= CABLE; }
        uint32_t want = IE & IF & 31;
        if (want) {
            g->halted = 0;
            if (g->ime) {
                int i = 0;
                while (!(want >> i & 1)) i++;
                IF &= ~(1 << i);
                g->ime = 0;
                g->sp -= 2;
                for (int k = 0; k < 2; k++) {
                    uint16_t a = g->sp + k;
                    uint8_t v = k ? g->pc >> 8 : g->pc, *p = g->wr[a >> 12];
                    if (p) p[a] = v; else gb_io_write(g, a, v);
                }
                g->pc = 0x40 + 8 * i;
                g->now += 5;
                continue;
            }
        }
        g->stop = t;
        if (IO(0xFF07) & 4) {           /* TIMA runs over before that? */
            uint32_t s = shift[IO(0xFF07) & 3], at = g->div_at + ((((g->tima_at - g->div_at) >> s) + 256u - IO(0xFF05)) << s);
            if ((int32_t)(at - t) < 0) g->stop = at;
        }
        if (g->over) g->stop = g->now + 1;
        if (SENDS && (int32_t)(g->sent_at - g->stop) < 0) g->stop = g->sent_at;
        if (g->ei) {
            g->stop = g->now + 1;
            g->halted = 0;
            gb_run(g);
            if (g->ei) { g->ei = 0; g->ime = 1; }
        } else if (g->halted) g->now = g->stop;
        else gb_run(g);
    }
    if (g->bad) g->now = t;
}

void gb_frame(gb *g, gb_line line, void *arg) {
    int more = 1;                       /* (a picture begins anew when the screen is switched on, once in each call) */
    uint32_t p = IO(0xFF00), down = g->keys & ~g->before & ((p & 16 ? 0 : 15) | (p & 32 ? 0 : 0xF0));
    if (down) IF |= BUTTON;
    g->before = g->keys;
    g->wline = g->window = 0;
    for (int y = 0; y < 154; y++) {
        int on = LCDC >> 7;
        g->ly = on ? y : 0;
        if (on) {
            if (y == IO(0xFF4A)) g->window = 1;
            compare(g);
            if (y == 144) IF |= VBLANK | (STAT & 0x30 ? LCD : 0);
            else if (y < 144 && STAT & 32) IF |= LCD;
        }
        if (y < 144) {
            until(g, g->line_at + 63);
            if (LCDC & 0x80) {
                if (line) { const uint8_t *d = draw(g); line(arg, y, d, g->shade); }
                if (STAT & 8) IF |= LCD;
            } else if (line) { clear(g->line, 160); g->shade[0] = 0; line(arg, y, g->line, g->shade); }
        }
        until(g, g->line_at + 114);
        g->line_at += 114;
        if (g->again && more) { more = g->again = 0; y = -1; }
    }
}

uint32_t gb_ram(const uint8_t *rom) {
    if (rom[0x147] == 5 || rom[0x147] == 6) return 512;
    static const uint8_t kb[6] = { 0, 8, 8, 32, 128, 64 };
    return rom[0x149] < 6 ? kb[rom[0x149]] * 1024u : 0;
}

int gb_start(gb *g, const uint8_t *rom, uint32_t size, uint8_t *ram) {
    uint32_t k = size < 0x8000 ? 255 : rom[0x147];
    clear(g, sizeof(gb));
    if (size & (size - 1)) return 1;
    g->mbc = k == 0 || k == 8 || k == 9 ? 0 : k < 4 ? 1 : k == 5 || k == 6 ? 2 : k >= 15 && k <= 19 ? 3 : k >= 25 && k <= 30 ? 5 : 255;
    if (g->mbc == 255) return 1;
    g->rom = rom; g->rom_size = size; g->ram = ram; g->ram_size = gb_ram(rom);
    g->ram_on = !g->mbc;
    g->bank = 1;
    for (int i = 0; i < 4; i++) g->rd[i] = rom;
    g->rd[8] = g->rd[9] = g->wr[8] = g->wr[9] = g->vram - 0x8000;
    g->rd[12] = g->rd[13] = g->wr[12] = g->wr[13] = g->wram - 0xC000;
    g->rd[14] = g->wr[14] = g->wram - 0xE000;
    banks(g);
    /* as the boot ROM leaves it */
    g->a = 0x01; g->f = 0xB0; g->bc.w = 0x0013; g->de.w = 0x00D8; g->hl.w = 0x014D; g->sp = 0xFFFE; g->pc = 0x0100;
    for (int i = 4; i < 32; i++) g->shade[i] = i >> 3;
    LCDC = 0x91; IO(0xFF47) = 0xFC; IO(0xFF48) = IO(0xFF49) = 0xFF; IF = 1; STAT = 4; IO(0xFF00) = 0x30; IO(0xFF26) = 0x80;
    g->div_at = -0x2AF3;
    return 0;
}
