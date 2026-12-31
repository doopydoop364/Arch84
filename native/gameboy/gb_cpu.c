/* The processor (SM83): runs until g->now reaches g->stop. */
#include "gb.h"

uint8_t gb_io_read(gb *g, uint16_t a);
void gb_io_write(gb *g, uint16_t a, uint8_t v);

#define Z 0x80
#define N 0x40
#define H 0x20
#define C 0x10
#define A g->a
#define F g->f
#define BC g->bc.w
#define DE g->de.w
#define HL g->hl.w

/* (what is not memory looks at the time and can change g->stop) */
static uint8_t slow_read(gb *g, uint32_t a, uint32_t now) {
    if (a >= 0xFF80) return g->hram[a - 0xFF80];
    g->now = now;
    return gb_io_read(g, a);
}
static void slow_write(gb *g, uint32_t a, uint32_t v, uint32_t now) {
    if (a >= 0xFF80 && a != 0xFFFF) { g->hram[a - 0xFF80] = v; return; }
    g->now = now;
    gb_io_write(g, a, v);
}
static inline uint32_t rd(gb *g, uint32_t a, uint32_t now) {
    const uint8_t *p = g->rd[a >> 12];
    return p ? p[a] : slow_read(g, a, now);
}
static inline void wr(gb *g, uint32_t a, uint32_t v, uint32_t now) {
    uint8_t *p = g->wr[a >> 12];
    if (p) p[a] = v; else slow_write(g, a, v, now);
}

/* CB: turn, shift, look at, clear and set bits */
static uint32_t cb(gb *g, uint32_t op, uint32_t v) {
    uint32_t c = 0, b = 1u << (op >> 3 & 7);
    if (op >= 0xC0) return v | b;
    if (op >= 0x80) return v & ~b;
    if (op >= 0x40) { F = (F & C) | H | (v & b ? 0 : Z); return v; }
    switch (op >> 3) {
    case 0: c = v >> 7; v = v << 1 | c; break;
    case 1: c = v & 1; v = v >> 1 | c << 7; break;
    case 2: c = v >> 7; v = v << 1 | (F >> 4 & 1); break;
    case 3: c = v & 1; v = v >> 1 | (F & C) << 3; break;
    case 4: c = v >> 7; v <<= 1; break;
    case 5: c = v & 1; v = v >> 1 | (v & 0x80); break;
    case 6: v = v >> 4 | v << 4; break;
    case 7: c = v & 1; v >>= 1; break;
    }
    v &= 255;
    F = (v ? 0 : Z) | c << 4;
    return v;
}

static void daa(gb *g) {
    uint32_t a = A, k = 0, c = F & C;
    if (F & H || (!(F & N) && (a & 15) > 9)) k = 6;
    if (c || (!(F & N) && a > 0x99)) { k |= 0x60; c = C; }
    a = (F & N ? a - k : a + k) & 255;
    A = a;
    F = (a ? 0 : Z) | (F & N) | c;
}

/* k: in which cycle of the instruction (only what is not memory asks for the time) */
#define RD(a, k) rd(g, a, now + (k))
#define WR(a, v, k) wr(g, a, v, now + (k))
#define IMM (pc++, RD((uint16_t)(pc - 1), 0))
#define T(n) now += (n); break

#define ADD(x, k) { uint32_t v_ = (x), k_ = (k), r_ = A + v_ + k_; F = ((r_ & 255) ? 0 : Z) | ((A ^ v_ ^ r_) & 16) << 1 | (r_ >> 8) << 4; A = r_; }
#define CMP(x, k) uint32_t v_ = (x), k_ = (k), r_ = A - v_ - k_; F = ((r_ & 255) ? 0 : Z) | N | ((A ^ v_ ^ r_) & 16) << 1 | (r_ >> 8 & 1) << 4;
#define SUB(x, k) { CMP(x, k) A = r_; }
#define CP(x) { CMP(x, 0) (void)r_; }
#define AND(x) { A &= (x); F = (A ? 0 : Z) | H; }
#define XOR(x) { A ^= (x); F = A ? 0 : Z; }
#define OR(x) { A |= (x); F = A ? 0 : Z; }
#define INC(r) { uint32_t v_ = ((r) + 1) & 255; F = (F & C) | (v_ ? 0 : Z) | (v_ & 15 ? 0 : H); r = v_; }
#define DEC(r) { uint32_t v_ = ((r) - 1) & 255; F = (F & C) | N | (v_ ? 0 : Z) | ((v_ & 15) == 15 ? H : 0); r = v_; }
#define ADDHL(x) { uint32_t v_ = (x), r_ = HL + v_; F = (F & Z) | ((HL ^ v_ ^ r_) >> 12 & 1) << 5 | (r_ >> 16) << 4; HL = r_; }
#define PUSH(x, k) { uint32_t v_ = (x); WR((uint16_t)(g->sp - 1), v_ >> 8, k); g->sp -= 2; WR(g->sp, v_ & 255, k + 1); }
#define POP(x) { uint32_t v_ = RD(g->sp, 1); v_ |= RD((uint16_t)(g->sp + 1), 2) << 8; g->sp += 2; x = v_; }
#define JR(k) { int8_t d_ = IMM; if (k) { pc += d_; now++; } T(2); }
#define IMM16(x) uint32_t x = IMM; x |= IMM << 8
#define JP(k) { IMM16(t_); if (k) { pc = t_; now++; } T(3); }
#define CALL(k) { IMM16(t_); if (k) { PUSH(pc, 4) pc = t_; now += 3; } T(3); }
#define RET(k) if (k) { now++; POP(pc) now += 2; } T(2)
#define RST(a) PUSH(pc, 2) pc = a; T(4)

/* the eight places an instruction can name, in their order */
#define EACH(M, op) M(op, g->bc.b.h) M(op + 1, g->bc.b.l) M(op + 2, g->de.b.h) M(op + 3, g->de.b.l) M(op + 4, g->hl.b.h) M(op + 5, g->hl.b.l) M(op + 7, A)
#define LD_B(op, r) case op: g->bc.b.h = r; T(1);
#define LD_C(op, r) case op: g->bc.b.l = r; T(1);
#define LD_D(op, r) case op: g->de.b.h = r; T(1);
#define LD_E(op, r) case op: g->de.b.l = r; T(1);
#define LD_H(op, r) case op: g->hl.b.h = r; T(1);
#define LD_L(op, r) case op: g->hl.b.l = r; T(1);
#define LD_A(op, r) case op: A = r; T(1);
#define LD_M(op, r) case op: WR(HL, r, 1); T(2);
#define ADD_(op, r) case op: ADD(r, 0) T(1);
#define ADC_(op, r) case op: ADD(r, F >> 4 & 1) T(1);
#define SUB_(op, r) case op: SUB(r, 0) T(1);
#define SBC_(op, r) case op: SUB(r, F >> 4 & 1) T(1);
#define AND_(op, r) case op: AND(r) T(1);
#define XOR_(op, r) case op: XOR(r) T(1);
#define OR_(op, r) case op: OR(r) T(1);
#define CP_(op, r) case op: CP(r) T(1);
#define ALU(op, M) case op + 6: M(RD(HL, 1)) T(2);
#define INC_(op, r) case op: INC(r) T(1);

void gb_run(gb *g) {
    uint32_t now = g->now;
    uint16_t pc = g->pc;
    while ((int32_t)(now - g->stop) < 0) {
        uint32_t op = IMM;
    again:
        switch (op) {
        case 0x00: T(1);
        case 0x01: { IMM16(t); BC = t; T(3); }
        case 0x11: { IMM16(t); DE = t; T(3); }
        case 0x21: { IMM16(t); HL = t; T(3); }
        case 0x31: { IMM16(t); g->sp = t; T(3); }
        case 0x02: WR(BC, A, 1); T(2);
        case 0x12: WR(DE, A, 1); T(2);
        case 0x22: WR(HL, A, 1); HL++; T(2);
        case 0x32: WR(HL, A, 1); HL--; T(2);
        case 0x0A: A = RD(BC, 1); T(2);
        case 0x1A: A = RD(DE, 1); T(2);
        case 0x2A: A = RD(HL, 1); HL++; T(2);
        case 0x3A: A = RD(HL, 1); HL--; T(2);
        case 0x03: BC++; T(2);
        case 0x13: DE++; T(2);
        case 0x23: HL++; T(2);
        case 0x33: g->sp++; T(2);
        case 0x0B: BC--; T(2);
        case 0x1B: DE--; T(2);
        case 0x2B: HL--; T(2);
        case 0x3B: g->sp--; T(2);
        case 0x09: ADDHL(BC) T(2);
        case 0x19: ADDHL(DE) T(2);
        case 0x29: ADDHL(HL) T(2);
        case 0x39: ADDHL(g->sp) T(2);
        case 0x04: INC(g->bc.b.h) T(1);
        case 0x0C: INC(g->bc.b.l) T(1);
        case 0x14: INC(g->de.b.h) T(1);
        case 0x1C: INC(g->de.b.l) T(1);
        case 0x24: INC(g->hl.b.h) T(1);
        case 0x2C: INC(g->hl.b.l) T(1);
        case 0x3C: INC(A) T(1);
        case 0x34: { uint32_t v = RD(HL, 1); INC(v) WR(HL, v, 2); T(3); }
        case 0x05: DEC(g->bc.b.h) T(1);
        case 0x0D: DEC(g->bc.b.l) T(1);
        case 0x15: DEC(g->de.b.h) T(1);
        case 0x1D: DEC(g->de.b.l) T(1);
        case 0x25: DEC(g->hl.b.h) T(1);
        case 0x2D: DEC(g->hl.b.l) T(1);
        case 0x3D: DEC(A) T(1);
        case 0x35: { uint32_t v = RD(HL, 1); DEC(v) WR(HL, v, 2); T(3); }
        case 0x06: g->bc.b.h = IMM; T(2);
        case 0x0E: g->bc.b.l = IMM; T(2);
        case 0x16: g->de.b.h = IMM; T(2);
        case 0x1E: g->de.b.l = IMM; T(2);
        case 0x26: g->hl.b.h = IMM; T(2);
        case 0x2E: g->hl.b.l = IMM; T(2);
        case 0x3E: A = IMM; T(2);
        case 0x36: { uint32_t v = IMM; WR(HL, v, 2); T(3); }
        case 0x07: F = (A >> 7) << 4; A = A << 1 | A >> 7; T(1);
        case 0x0F: F = (A & 1) << 4; A = A >> 1 | A << 7; T(1);
        case 0x17: { uint32_t c = F >> 4 & 1; F = (A >> 7) << 4; A = A << 1 | c; T(1); }
        case 0x1F: { uint32_t c = (F & C) << 3; F = (A & 1) << 4; A = A >> 1 | c; T(1); }
        case 0x08: { IMM16(t); WR(t, g->sp & 255, 3); WR((uint16_t)(t + 1), g->sp >> 8, 4); T(5); }
        case 0x10: pc++; T(1);                                  /* STOP: the DMG's games do not use it */
        case 0x18: JR(1)
        case 0x20: JR(!(F & Z))
        case 0x28: JR(F & Z)
        case 0x30: JR(!(F & C))
        case 0x38: JR(F & C)
        case 0x27: daa(g); T(1);
        case 0x2F: A = ~A; F |= N | H; T(1);
        case 0x37: F = (F & Z) | C; T(1);
        case 0x3F: F = (F & (Z | C)) ^ C; T(1);

        EACH(LD_B, 0x40) case 0x46: g->bc.b.h = RD(HL, 1); T(2);
        EACH(LD_C, 0x48) case 0x4E: g->bc.b.l = RD(HL, 1); T(2);
        EACH(LD_D, 0x50) case 0x56: g->de.b.h = RD(HL, 1); T(2);
        EACH(LD_E, 0x58) case 0x5E: g->de.b.l = RD(HL, 1); T(2);
        EACH(LD_H, 0x60) case 0x66: g->hl.b.h = RD(HL, 1); T(2);
        EACH(LD_L, 0x68) case 0x6E: g->hl.b.l = RD(HL, 1); T(2);
        EACH(LD_M, 0x70)
        EACH(LD_A, 0x78) case 0x7E: A = RD(HL, 1); T(2);
        case 0x76:
            if (!g->ime && !g->ei && g->io[0x0F] & g->hram[0x7F] & 31) {        /* (its known mistake: the next byte counts twice) */
                op = RD(pc, 0);
                now++;
                goto again;
            }
            g->halted = 1; g->stop = now; T(1);

        EACH(ADD_, 0x80) case 0x86: ADD(RD(HL, 1), 0) T(2);
        EACH(ADC_, 0x88) case 0x8E: ADD(RD(HL, 1), F >> 4 & 1) T(2);
        EACH(SUB_, 0x90) case 0x96: SUB(RD(HL, 1), 0) T(2);
        EACH(SBC_, 0x98) case 0x9E: SUB(RD(HL, 1), F >> 4 & 1) T(2);
        EACH(AND_, 0xA0) ALU(0xA0, AND)
        EACH(XOR_, 0xA8) ALU(0xA8, XOR)
        EACH(OR_, 0xB0) ALU(0xB0, OR)
        EACH(CP_, 0xB8) ALU(0xB8, CP)
        case 0xC6: ADD(IMM, 0) T(2);
        case 0xCE: ADD(IMM, F >> 4 & 1) T(2);
        case 0xD6: SUB(IMM, 0) T(2);
        case 0xDE: SUB(IMM, F >> 4 & 1) T(2);
        case 0xE6: AND(IMM) T(2);
        case 0xEE: XOR(IMM) T(2);
        case 0xF6: OR(IMM) T(2);
        case 0xFE: CP(IMM) T(2);

        case 0xC0: RET(!(F & Z));
        case 0xC8: RET(F & Z);
        case 0xD0: RET(!(F & C));
        case 0xD8: RET(F & C);
        case 0xC9: POP(pc) T(4);
        case 0xD9: POP(pc) g->ime = 1; g->stop = now; T(4);
        case 0xC1: POP(BC) T(3);
        case 0xD1: POP(DE) T(3);
        case 0xE1: POP(HL) T(3);
        case 0xF1: { uint32_t t; POP(t) A = t >> 8; F = t & 0xF0; T(3); }
        case 0xC5: PUSH(BC, 2) T(4);
        case 0xD5: PUSH(DE, 2) T(4);
        case 0xE5: PUSH(HL, 2) T(4);
        case 0xF5: PUSH(A << 8 | F, 2) T(4);
        case 0xC2: JP(!(F & Z))
        case 0xCA: JP(F & Z)
        case 0xD2: JP(!(F & C))
        case 0xDA: JP(F & C)
        case 0xC3: JP(1)
        case 0xE9: pc = HL; T(1);
        case 0xC4: CALL(!(F & Z))
        case 0xCC: CALL(F & Z)
        case 0xD4: CALL(!(F & C))
        case 0xDC: CALL(F & C)
        case 0xCD: CALL(1)
        case 0xC7: RST(0x00);
        case 0xCF: RST(0x08);
        case 0xD7: RST(0x10);
        case 0xDF: RST(0x18);
        case 0xE7: RST(0x20);
        case 0xEF: RST(0x28);
        case 0xF7: RST(0x30);
        case 0xFF: RST(0x38);

        case 0xE0: { uint32_t t = 0xFF00 | IMM; WR(t, A, 2); T(3); }
        case 0xF0: { uint32_t t = 0xFF00 | IMM; A = RD(t, 2); T(3); }
        case 0xE2: WR(0xFF00 | g->bc.b.l, A, 1); T(2);
        case 0xF2: A = RD(0xFF00 | g->bc.b.l, 1); T(2);
        case 0xEA: { IMM16(t); WR(t, A, 3); T(4); }
        case 0xFA: { IMM16(t); A = RD(t, 3); T(4); }
        case 0xE8: case 0xF8: {
            uint32_t v = IMM, s = g->sp, r = s + (int8_t)v;
            F = ((s & 15) + (v & 15) > 15 ? H : 0) | ((s & 255) + v > 255 ? C : 0);
            if (op == 0xE8) { g->sp = r; T(4); }
            HL = r; T(3);
        }
        case 0xF9: g->sp = HL; T(2);
        case 0xF3: g->ime = g->ei = 0; T(1);
        case 0xFB: g->ei = 1; g->stop = now; T(1);              /* (gb.c runs one more instruction, then turns them on) */
        case 0xCB: {
            uint32_t o = IMM, v;
            switch (o & 7) {
            case 0: g->bc.b.h = cb(g, o, g->bc.b.h); T(2);
            case 1: g->bc.b.l = cb(g, o, g->bc.b.l); T(2);
            case 2: g->de.b.h = cb(g, o, g->de.b.h); T(2);
            case 3: g->de.b.l = cb(g, o, g->de.b.l); T(2);
            case 4: g->hl.b.h = cb(g, o, g->hl.b.h); T(2);
            case 5: g->hl.b.l = cb(g, o, g->hl.b.l); T(2);
            case 7: A = cb(g, o, A); T(2);
            case 6:
                v = cb(g, o, RD(HL, 2));
                if (o >= 0x40 && o < 0x80) { T(3); }
                WR(HL, v, 3); T(4);
            }
            break;
        }
        default: g->bad = 1; pc--; now = g->stop;               /* the real one stands still, too */
        }
    }
    g->now = now;
    g->pc = pc;
}
