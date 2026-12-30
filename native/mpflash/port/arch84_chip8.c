/* A CHIP-8 machine (1977): 4 KB, 16 registers, 64 x 32 dots, 16 keys, two timers of 60 Hz. For the command chip8 (A84QC.py).
 *   ti_graphics.chip8(state, steps, frames) -> 0, or why it ended (below)
 * state: a bytearray with the whole machine in it, all zero but the program from 0x200 on and, at 0, four bytes for the dice (not all 0) and
 * one for its ways: 0 as in 1977, 1 as SUPER-CHIP: many games of the 1990s want that. Test: tools/test_chip8_c.py */
#include <stdint.h>
#include <string.h>

enum { ENDED = 1, UNKNOWN, STACK };

typedef struct {
    uint8_t mem[4096];
    uint8_t scr[32][8], shown[32][8];   /* now, and on the calculator's screen */
    uint8_t v[16];
    uint16_t stack[16], i, pc;
    uint8_t sp, dt, st, ways, ready, why, held;  /* held: the key + 1 that Fx0A saw go down */
    uint8_t beep;
    uint32_t dice;
} chip8;

static const uint8_t font[80] = {
    0xF0,0x90,0x90,0x90,0xF0, 0x20,0x60,0x20,0x20,0x70, 0xF0,0x10,0xF0,0x80,0xF0, 0xF0,0x10,0xF0,0x10,0xF0, 0x90,0x90,0xF0,0x10,0x10, 0xF0,0x80,0xF0,0x10,0xF0,
    0xF0,0x80,0xF0,0x90,0xF0, 0xF0,0x10,0x20,0x40,0x40, 0xF0,0x90,0xF0,0x90,0xF0, 0xF0,0x90,0xF0,0x10,0xF0, 0xF0,0x90,0xF0,0x90,0x90, 0xE0,0x90,0xE0,0x90,0xE0,
    0xF0,0x80,0x80,0x80,0xF0, 0xE0,0x90,0x90,0x90,0xE0, 0xF0,0x80,0xF0,0x80,0xF0, 0xF0,0x80,0xF0,0x80,0x80 };

unsigned arch84_chip8_size(void) { return sizeof(chip8); }

static void start(chip8 *c) {
    memcpy(&c->dice, c->mem, 4);
    if (!c->dice) c->dice = 1;
    c->ways = c->mem[4] & 1;
    memset(c->mem, 0, 0x200);
    memcpy(c->mem, font, sizeof(font));
    memset(c->shown, 0xFF, sizeof(c->shown));
    c->pc = 0x200;
    c->ready = 1;
}

static void sprite(chip8 *c, unsigned x, unsigned y, unsigned n) {
    x &= 63; y &= 31;                   /* where it begins goes round, the rest is cut off */
    c->v[15] = 0;
    for (unsigned r = 0; r < n && y + r < 32; r++) {
        unsigned b = c->mem[(c->i + r) & 4095] << 8 >> (x & 7);
        uint8_t *p = c->scr[y + r] + (x >> 3);
        if (p[0] & b >> 8) c->v[15] = 1;
        p[0] ^= b >> 8;
        if (x < 56) {
            if (p[1] & b) c->v[15] = 1;
            p[1] ^= b;
        }
    }
}

/* one instruction; keys: a bit for each one that is down */
static void step(chip8 *c, unsigned keys) {
    unsigned op = c->mem[c->pc & 4095] << 8 | c->mem[(c->pc + 1) & 4095], x = op >> 8 & 15, a = op & 4095, n = op & 255, t;
    uint8_t *v = c->v, y = v[op >> 4 & 15];
    c->pc = (c->pc + 2) & 4095;
    switch (op >> 12) {
    case 0:
        if (op == 0x00E0) memset(c->scr, 0, sizeof(c->scr));
        else if (op == 0x00EE) { if (!c->sp) c->why = STACK; else c->pc = c->stack[--c->sp]; }
        else if (op == 0x00FD) c->why = ENDED;
        else c->why = UNKNOWN;
        break;
    case 1:
        if (a == ((c->pc - 2) & 4095)) c->why = ENDED;         /* (how most programs stop: a jump to itself) */
        c->pc = a;
        break;
    case 2: if (c->sp > 15) c->why = STACK; else { c->stack[c->sp++] = c->pc; c->pc = a; } break;
    case 3: if (v[x] == n) c->pc += 2; break;
    case 4: if (v[x] != n) c->pc += 2; break;
    case 5: if (op & 15) c->why = UNKNOWN; else if (v[x] == y) c->pc += 2; break;
    case 6: v[x] = n; break;
    case 7: v[x] += n; break;
    case 8:
        if ((op & 15) > 0 && (op & 15) < 4) {
            v[x] = (op & 15) == 1 ? v[x] | y : (op & 15) == 2 ? v[x] & y : v[x] ^ y;
            if (!c->ways) v[15] = 0;
            break;
        }
        if (c->ways) t = v[x]; else t = y;                      /* what is shifted */
        switch (op & 15) {
        case 0: v[x] = y; break;
        case 4: t = v[x] + y; v[x] = t; v[15] = t >> 8; break;
        case 5: t = v[x] >= y; v[x] -= y; v[15] = t; break;
        case 6: v[x] = t >> 1; v[15] = t & 1; break;
        case 7: t = y >= v[x]; v[x] = y - v[x]; v[15] = t; break;
        case 14: v[x] = t << 1; v[15] = t >> 7; break;
        default: c->why = UNKNOWN;
        }
        break;
    case 9: if (op & 15) c->why = UNKNOWN; else if (v[x] != y) c->pc += 2; break;
    case 10: c->i = a; break;
    case 11: c->pc = (a + v[c->ways ? x : 0]) & 4095; break;
    case 12: c->dice ^= c->dice << 13; c->dice ^= c->dice >> 17; c->dice ^= c->dice << 5; v[x] = (c->dice >> 8) & n; break;
    case 13: sprite(c, v[x], y, op & 15); break;
    case 14:
        t = keys >> (v[x] & 15) & 1;
        if (n == 0x9E) { if (t) c->pc += 2; }
        else if (n == 0xA1) { if (!t) c->pc += 2; }
        else c->why = UNKNOWN;
        break;
    case 15:
        switch (n) {
        case 0x07: v[x] = c->dt; break;
        case 0x0A:                                              /* a key: down and up again */
            if (c->held && !(keys >> (c->held - 1) & 1)) { v[x] = c->held - 1; c->held = 0; break; }
            for (t = 0; !c->held && t < 16; t++) if (keys >> t & 1) c->held = t + 1;
            c->pc = (c->pc - 2) & 4095;
            break;
        case 0x15: c->dt = v[x]; break;
        case 0x18: c->st = v[x]; break;
        case 0x1E: c->i = (c->i + v[x]) & 4095; break;
        case 0x29: c->i = 5 * (v[x] & 15); break;
        case 0x33:
            c->mem[c->i] = v[x] / 100; c->mem[(c->i + 1) & 4095] = v[x] / 10 % 10; c->mem[(c->i + 2) & 4095] = v[x] % 10;
            break;
        case 0x55: for (t = 0; t <= x; t++) c->mem[(c->i + t) & 4095] = v[t]; if (!c->ways) c->i = (c->i + x + 1) & 4095; break;
        case 0x65: for (t = 0; t <= x; t++) v[t] = c->mem[(c->i + t) & 4095]; if (!c->ways) c->i = (c->i + x + 1) & 4095; break;
        default: c->why = UNKNOWN;
        }
    }
    c->pc &= 4095;
}

int arch84_chip8_run(chip8 *c, unsigned keys, int steps, int frames) {
    if (!c->ready) start(c);
    for (; frames > 0 && !c->why; frames--) {
        for (int k = 0; k < steps && !c->why; k++) step(c, keys);
        if (c->dt) c->dt--;
        if (c->st) c->st--;
    }
    return c->why;
}

#ifndef HOST
#include "py/runtime.h"
#define W 320
#define TOP 50                          /* 5 x 5 for each dot: 320 x 160 */
#define ON 0x07E8
#define LOUD 0xFD20
void *arch84_api(void);
void arch84_rows(int, int);

static void show(chip8 *c) {
    uint16_t *fb = *(uint16_t **)arch84_api();
    for (int y = 0; y < 32; y++)
        for (int b = 0; b < 8; b++) {
            unsigned s = c->scr[y][b], d = s ^ c->shown[y][b];
            if (!d) continue;
            c->shown[y][b] = s;
            for (int r = 0; r < 5; r++) {
                uint16_t *p = fb + (TOP + 5 * y + r) * W + 40 * b;
                for (int k = 128; k; k >>= 1)
                    for (int i = 0; i < 5; i++) *p++ = s & k ? ON : 0;
            }
            arch84_rows(TOP + 5 * y, TOP + 5 * y + 5);
        }
    if (!c->st != !c->beep) {           /* the calculator cannot beep: a line instead */
        c->beep = c->st != 0;
        for (int i = 0; i < 3 * W; i++) fb[(TOP + 163) * W + i] = c->beep ? LOUD : 0;
        arch84_rows(TOP + 163, TOP + 166);
    }
}

/* the calculator's keys: 0 to 9; A to F where those letters are printed; the arrows are 2 4 6 8, ENTER is 5 */
static const uint8_t pad[21][2] = { {33,0}, {34,1}, {26,2}, {18,3}, {35,4}, {27,5}, {19,6}, {36,7}, {28,8}, {20,9}, {47,10}, {39,11}, {31,12}, {46,13},
    {38,14}, {30,15}, {4,2}, {2,4}, {3,6}, {1,8}, {9,5} };

static mp_obj_t run(mp_obj_t state, mp_obj_t steps, mp_obj_t frames) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(state, &b, MP_BUFFER_WRITE);
    if (b.len < sizeof(chip8) || (uintptr_t)b.buf & 3) mp_raise_ValueError(MP_ERROR_TEXT("size"));
    int (*down)(uint16_t) = *(int (**)(uint16_t))((char *)arch84_api() + 128);
    unsigned keys = 0;
    for (int i = 0; i < 21; i++) if (down(pad[i][0])) keys |= 1u << pad[i][1];
    int why = arch84_chip8_run(b.buf, keys, mp_obj_get_int(steps), mp_obj_get_int(frames));
    show(b.buf);
    return MP_OBJ_NEW_SMALL_INT(why);
}
MP_DEFINE_CONST_FUN_OBJ_3(arch84_chip8_o, run);
#endif
