/* arch84_cvm.c: the machine that runs what `cc` made (repo/cc/cc.py). ti_graphics.cvm(state, code, memory, steps) -> why it came back.
 * The program has its own memory, addresses begin at 0. Each address that it works out itself is checked, so a wrong pointer ends the
 * program and not Arch84. What the compiler placed (variables of a function, jumps) is not checked: crun looks at the file's sum. The
 * places to return to lie outside of the program's memory.
 *
 * One value, a, and a stack in the program's memory, growing down. An instruction is a word: the low byte says what, the rest is a
 * number with a sign, n. The compiler has the same list. */
#include <stdint.h>
#include <string.h>
#include <math.h>

#define LOW 256                         /* below: nothing, so that NULL is wrong */
enum { EXIT, OUT, TICK, HOST, SEGV = 16, DIV0, STACK, ILL, ABORT };
typedef struct { uint32_t pc, bp; } frame;
typedef struct {
    uint32_t pc, sp, bp, a, brk, table, seed, depth, most, host, nout, heap, skip;
    char out[204];
    frame f[];
} cvm;                                  /* 256 bytes and the frames */

enum { LIT, IMM, LEA, LDL, STL, LDG, STG, PUSH, PUSHL, PUSHI, POP, ADJ, JMP, JEZ, JNZ, CALL, CALLA, RET, ENTER, CASE, SYS, COPY, PUSHS,
       LD, LDB, LDUB, LDH, LDUH, ST, STB, STH, STP,
       NEG, NOT, LNOT, FNEG, EXTB, EXTUB, EXTH, EXTUH, ITOF, UTOF, FTOI, FTOU, BOOL };
/* from 64: the stack's top OP a; 128: a OP n; 192: a OP the variable at n */
enum { ADD, SUB, MUL, DIV, MOD, UDIV, UMOD, AND, OR, XOR, SHL, SAR, SHR, EQ, NE, LT, LE, GT, GE, ULT, ULE, UGT, UGE,
       FADD, FSUB, FMUL, FDIV, FEQ, FNE, FLT, FLE, FGT, FGE };

static inline uint32_t r32(const uint8_t *p) { uint32_t v; memcpy(&v, p, 4); return v; }
static inline uint32_t r16(const uint8_t *p) { uint16_t v; memcpy(&v, p, 2); return v; }
static inline void w32(uint8_t *p, uint32_t v) { memcpy(p, &v, 4); }
static inline float f_(uint32_t v) { float f; memcpy(&f, &v, 4); return f; }
static inline uint32_t u_(float f) { uint32_t v; memcpy(&v, &f, 4); return v; }

typedef struct { cvm *s; uint8_t *m; uint32_t size, to, n; } run_t;     /* to: 0 the screen, else a text in the memory */

/* the length of the text at p; -1: it goes on until the end of the memory */
static int32_t length(run_t *r, uint32_t p) {
    if (p < LOW || p >= r->size) return -1;
    const uint8_t *e = memchr(r->m + p, 0, r->size - p);
    return e ? e - (r->m + p) : -1;
}
static inline int ok(run_t *r, uint32_t p, uint32_t n) { return p >= LOW && p <= r->size && n <= r->size - p; }

/* the screen's text waits in s->out. Whoever writes makes sure that it fits: 0 when it does not */
static int put(run_t *r, int c) {
    if (r->to) {
        if (!ok(r, r->to, 1)) return 0;
        r->m[r->to++] = c;
    } else {
        if (r->s->nout == sizeof(r->s->out)) return 0;
        r->s->out[r->s->nout++] = c;
    }
    r->n++;
    return 1;
}

/* the digits of f, all of them and exact -> how many are before the point (0.05: -1). d: 160 characters */
static int digits(float f, char *d, int *n) {
    int e;
    uint32_t big[24] = { 0 };           /* 9 digits each, the last one first; the number times 10^(9 * down) */
    uint32_t m = (uint32_t)ldexp(frexp(f, &e), 24);
    int len = 1, down = 0;
    e -= 24;
    big[0] = m;
    for (; e > 0; e--) {
        uint32_t c = 0;
        for (int i = 0; i < len; i++) { uint32_t v = big[i] * 2 + c; c = v >= 1000000000; big[i] = v - (c ? 1000000000 : 0); }
        if (c) big[len++] = c;
    }
    for (; e < 0; e++) {
        if (big[0] & 1) {               /* one group more after the point */
            for (int i = len++; i; i--) big[i] = big[i - 1];
            big[0] = 0;
            down++;
        }
        uint32_t c = 0;
        for (int i = len; i--; ) { uint32_t v = big[i]; big[i] = v / 2 + c; c = v & 1 ? 500000000 : 0; }
        if (len > 1 && !big[len - 1]) len--;
    }
    int k = 0, point = (len - down) * 9;
    for (int i = len; i--; ) {
        uint32_t v = big[i];
        for (int j = 9; j--; v /= 10) d[k + j] = '0' + v % 10;
        k += 9;
    }
    int z = 0;
    while (z < k - 1 && d[z] == '0') z++;
    k -= z; point -= z;
    memmove(d, d + z, k);
    *n = k;
    return d[0] == '0' ? 1 : point;
}

/* only `keep` digits of d, rounded as printf does (exactly half: to the even one) -> 1: one digit more in front */
static int shorten(char *d, int *n, int keep) {
    if (keep >= *n) return 0;
    if (keep < 0) { *n = 0; return 0; }
    int up = d[keep] > '5';
    if (d[keep] == '5') {
        for (int i = keep + 1; i < *n; i++) up |= d[i] != '0';
        if (!up) up = keep && (d[keep - 1] & 1);
    }
    *n = keep;
    if (!up) return 0;
    for (int i = keep; i--; ) {
        if (d[i] != '9') { d[i]++; return 0; }
        d[i] = '0';
    }
    memmove(d + 1, d, keep);
    d[0] = '1';
    *n = keep + 1;
    return 1;
}

/* %f %e %g -> its characters in b (without the sign); at most prec 40 */
static int number(char *b, float f, int kind, int prec, int alt) {
    char d[232];
    int n, k = 0, low = kind | 32;
    if (f != f || f - f != 0) { memcpy(b, f != f ? "nan" : "inf", 3); return 3; }
    int p = digits(f, d, &n), g = low == 'g';
    if (f == 0) { p = 1; n = 1; }
    if (g) {
        if (!prec) prec = 1;
        char t[232];
        int m = n;
        memcpy(t, d, n);
        int x = p + shorten(t, &m, prec) - 1;
        if (x < -4 || x >= prec) { low = 'e'; prec--; } else { low = 'f'; prec -= 1 + x; }
    }
    if (low == 'e') {
        p += shorten(d, &n, prec + 1);
        for (int i = 0; i <= prec; i++) {
            if (i == 1) b[k++] = '.';
            b[k++] = i < n ? d[i] : '0';
        }
        if (!prec && alt) b[k++] = '.';
    } else {
        p += shorten(d, &n, p + prec);
        if (p < 1) b[k++] = '0';
        for (int i = 0; i < p; i++) b[k++] = i < n ? d[i] : '0';
        if (prec || alt) b[k++] = '.';
        for (int i = p; i < p + prec; i++) b[k++] = i >= 0 && i < n ? d[i] : '0';
    }
    if (g && prec && !alt) { while (b[k - 1] == '0') k--; if (b[k - 1] == '.') k--; }
    if (low == 'e') {
        int x = f == 0 ? 0 : p - 1;
        b[k++] = kind - (g ? 2 : 0);
        b[k++] = x < 0 ? '-' : '+';
        if (x < 0) x = -x;
        b[k++] = '0' + x / 10;
        b[k++] = '0' + x % 10;
    }
    return k;
}

/* one character of printf: only those from skip to most count */
typedef struct { run_t *r; uint32_t total, skip, most; } emit_t;
static __attribute__((noinline)) int emit(emit_t *e, int c, int times) {
    for (; times > 0; times--, e->total++)
        if (e->total >= e->skip && e->total < e->most && !put(e->r, c)) return 0;
    return 1;
}

/* the arguments are at ap -> 0: something was wrong with an address. The screen's text goes out in pieces: s->skip counts what is out already */
static int print(run_t *r, uint32_t fmt, uint32_t ap, uint32_t most, uint32_t skip) {
    char b[96];                         /* (39 digits, a point, 40 more) */
    r->n = 0;
    emit_t e = { r, 0, skip, most };
#define EMIT(c, times) if (!emit(&e, c, times)) return 0
    if (length(r, fmt) < 0) return 0;
    for (const uint8_t *p = r->m + fmt; *p; p++) {
        if (*p != '%') { EMIT(*p, 1); continue; }
        int left = 0, zero = 0, plus = 0, alt = 0, width = 0, prec = -1, neg = 0, n = 0;
        for (p++; ; p++) {
            if (*p == '-') left = 1; else if (*p == '0') zero = 1; else if (*p == '+') plus = '+';
            else if (*p == ' ') { if (!plus) plus = ' '; } else if (*p == '#') alt = 1; else break;
        }
#define ARG() (ok(r, ap, 4) ? (ap += 4, r32(r->m + ap - 4)) : 0)
        if (*p == '*') { width = ARG(); if (width < 0) { left = 1; width = -width; } p++; }
        else while (*p >= '0' && *p <= '9') width = width * 10 + *p++ - '0';
        if (*p == '.') {
            prec = 0;
            if (*++p == '*') { prec = ARG(); p++; } else while (*p >= '0' && *p <= '9') prec = prec * 10 + *p++ - '0';
        }
        if (width > 4096) width = 4096;
        while (*p == 'l' || *p == 'h' || *p == 'z') p++;
        const char *t = b, *pre = "";
        int c = *p;
        if (!c) break;
        if (c == '%') { EMIT('%', 1); continue; }
        uint32_t v = ARG();
        int dec = c == 'd' || c == 'i';
        if (dec || c == 'u' || c == 'x' || c == 'X' || c == 'o' || c == 'p') {
            if (dec && (int32_t)v < 0) { neg = '-'; v = -v; } else if (dec) neg = plus;
            unsigned base = c == 'o' ? 8 : dec || c == 'u' ? 10 : 16;
            if (c == 'p' || (alt && v && base == 16)) pre = c == 'X' ? "0X" : "0x";
            t = b + sizeof(b);
            if (prec > 60) prec = 60;
            for (; v || n < (prec < 0 ? 1 : prec); v /= base, n++) *(char *)--t = "0123456789abcdef"[v % base] - (c == 'X' && v % base > 9 ? 32 : 0);
            if (alt && base == 8 && (!n || *t != '0')) { *(char *)--t = '0'; n++; }
            if (prec >= 0) zero = 0;
        } else if (c == 'c') { b[0] = v; n = 1; zero = 0; }
        else if (c == 's') {
            zero = 0;
            if (!v) { t = "(null)"; n = 6; }
            else {
                if (v < LOW || v >= r->size) return 0;
                t = (const char *)r->m + v;
                while ((prec < 0 || n < prec)) { if (v + n >= r->size) return 0; if (!t[n]) break; n++; }
            }
            if (prec >= 0 && n > prec) n = prec;
        } else if ((c | 32) >= 'e' && (c | 32) <= 'g') {
            float f = f_(v);
            neg = v >> 31 ? '-' : plus;
            if (prec < 0) prec = 6;
            n = number(b, v >> 31 ? -f : f, c, prec > 40 ? 40 : prec, alt);
            if (f - f != 0) zero = 0;
        } else { EMIT('%', 1); EMIT(c, 1); ap -= 4; continue; }
        int pad = width - n - (neg != 0) - (int)strlen(pre);
        if (!left && !zero) { EMIT(' ', pad); pad = 0; }
        EMIT(neg, neg != 0);
        for (; *pre; pre++) EMIT(*pre, 1);
        if (!left) { EMIT('0', pad); pad = 0; }
        for (; n--; t++) EMIT(*t, 1);
        EMIT(' ', pad);
    }
    r->n = e.total;
    return 1;
}

/* ---- malloc: blocks one after the other from s->heap to s->brk, each with its size in front; bit 0: in use */
static uint32_t get_block(run_t *r, uint32_t n, uint32_t sp) {
    cvm *s = r->s;
    if (n > r->size) return 0;
    n = ((n + 7) & ~7u) + 8;
    for (uint32_t p = s->heap; p < s->brk; ) {
        uint32_t h = r32(r->m + p), size = h & ~7u;
        if (size < 8 || size > s->brk - p) return 0;    /* the program wrote over it */
        while (!(h & 1) && p + size < s->brk) {         /* free ones side by side are one */
            uint32_t h2 = r32(r->m + p + size);
            if (h2 & 1 || h2 < 8 || h2 > s->brk - p - size) break;
            size += h2 & ~7u;
            w32(r->m + p, size);
        }
        if (!(h & 1) && size >= n) {
            if (size - n >= 16) { w32(r->m + p + n, size - n); size = n; }
            w32(r->m + p, size | 1);
            return p + 8;
        }
        p += size;
    }
    if (n + 1024 > sp - s->brk || s->brk + n + 1024 > sp) return 0;
    uint32_t p = s->brk;
    w32(r->m + p, n | 1);
    s->brk += n;
    return p + 8;
}
static int is_block(run_t *r, uint32_t p) {
    cvm *s = r->s;
    return p >= s->heap + 8 && p < s->brk && !(p & 7) && (r32(r->m + p - 8) & 7) == 1 && r32(r->m + p - 8) <= s->brk - p + 9;
}

enum { S_PRINTF, S_PUTCHAR, S_PUTS, S_SPRINTF, S_SNPRINTF, S_STRLEN, S_STRCMP, S_STRCPY, S_MEMCPY, S_MEMSET, S_MEMCMP, S_MALLOC, S_CALLOC, S_FREE,
       S_EXIT, S_ABORT, S_RAND, S_SRAND, S_SQRT, S_SIN, S_COS, S_TAN, S_ATAN, S_ATAN2, S_EXP, S_LOG, S_POW, S_FLOOR, S_CEIL, S_FMOD, S_HOST };

/* -> 0 done, -1 the text on the screen first and then once more, else why it ended */
static int call(run_t *r, uint32_t n, uint32_t sp) {
    cvm *s = r->s;
    uint8_t *m = r->m;
    uint32_t v[4];
    for (int i = 0; i < 4; i++) v[i] = sp + 4 * i + 4 <= r->size ? r32(m + sp + 4 * i) : 0;
    r->to = 0;
    switch (n) {
    case S_PRINTF: {
        uint32_t room = sizeof(s->out) - s->nout;
        if (!print(r, v[0], sp + 4, s->skip + room, s->skip)) return SEGV;
        if (r->n > s->skip + room) { s->skip += room; return -1; }      /* the rest next time */
        s->skip = 0;
        s->a = r->n;
        return 0;
    }
    case S_PUTCHAR:
        if (s->nout == sizeof(s->out)) return -1;
        s->out[s->nout++] = s->a = v[0] & 255;
        return 0;
    case S_PUTS: {
        int32_t k = length(r, v[0]);
        if (k < 0) return SEGV;
        for (;;) {
            if (s->nout == sizeof(s->out)) return -1;
            if ((int32_t)s->skip >= k) break;
            s->out[s->nout++] = m[v[0] + s->skip++];
        }
        s->out[s->nout++] = '\n';
        s->skip = 0;
        s->a = k + 1;
        return 0;
    }
    case S_SPRINTF: case S_SNPRINTF: {
        uint32_t sn = n == S_SNPRINTF, most = sn ? v[1] ? v[1] - 1 : 0 : ~0u;
        r->to = v[0] ? v[0] : LOW;
        uint32_t from = r->to;
        if (!print(r, v[1 + sn], sp + 8 + 4 * sn, most, 0)) return SEGV;
        uint32_t end = from + (r->n < most ? r->n : most);
        if (!sn || v[1]) { if (!ok(r, end, 1)) return SEGV; m[end] = 0; }
        s->a = r->n;
        return 0;
    }
    case S_STRLEN: { int32_t k = length(r, v[0]); if (k < 0) return SEGV; s->a = k; return 0; }
    case S_STRCMP: {
        int32_t k = length(r, v[0]), l = length(r, v[1]);
        if (k < 0 || l < 0) return SEGV;
        int c = strcmp((char *)m + v[0], (char *)m + v[1]);
        s->a = (c > 0) - (c < 0);
        return 0;
    }
    case S_STRCPY: { int32_t k = length(r, v[1]); if (k < 0) return SEGV; v[2] = k + 1; }  /* fall through */
    case S_MEMCPY:
        if (v[2] && (!ok(r, v[0], v[2]) || !ok(r, v[1], v[2]))) return SEGV;
        if (v[2]) memmove(m + v[0], m + v[1], v[2]);
        s->a = v[0];
        return 0;
    case S_MEMSET:
        if (v[2] && !ok(r, v[0], v[2])) return SEGV;
        if (v[2]) memset(m + v[0], v[1], v[2]);
        s->a = v[0];
        return 0;
    case S_MEMCMP: {
        if (v[2] && (!ok(r, v[0], v[2]) || !ok(r, v[1], v[2]))) return SEGV;
        int c = v[2] ? memcmp(m + v[0], m + v[1], v[2]) : 0;
        s->a = (c > 0) - (c < 0);
        return 0;
    }
    case S_CALLOC:
        if (v[1] && v[0] > r->size / v[1]) { s->a = 0; return 0; }
        v[0] *= v[1];
        s->a = get_block(r, v[0], sp);
        if (s->a) memset(m + s->a, 0, v[0]);
        return 0;
    case S_MALLOC: s->a = get_block(r, v[0], sp); return 0;
    case S_FREE:
        if (!v[0]) return 0;
        if (!is_block(r, v[0])) return ABORT;
        w32(m + v[0] - 8, r32(m + v[0] - 8) & ~7u);
        return 0;
    case S_EXIT: s->a = v[0]; return 99;
    case S_ABORT: return ABORT;
    case S_RAND: s->seed = s->seed * 1103515245 + 12345; s->a = s->seed >> 16 & 0x7FFF; return 0;
    case S_SRAND: s->seed = v[0]; return 0;
    default:
        if (n >= S_HOST) return HOST;
    }
    double x = f_(v[0]), y = f_(v[1]);
    switch (n) {
    case S_SQRT: x = sqrt(x); break;
    case S_SIN: x = sin(x); break;
    case S_COS: x = cos(x); break;
    case S_TAN: x = tan(x); break;
    case S_ATAN: x = atan(x); break;
    case S_ATAN2: x = atan2(x, y); break;
    case S_EXP: x = exp(x); break;
    case S_LOG: x = log(x); break;
    case S_POW: x = pow(x, y); break;
    case S_FLOOR: x = floor(x); break;
    case S_CEIL: x = ceil(x); break;
    default: x = y == 0 ? NAN : fmod(x, y);
    }
    s->a = u_((float)x);
    return 0;
}

int arch84_cvm_run(cvm *s, const uint32_t *code, uint8_t *m, uint32_t size, int32_t steps) {
    run_t r = { s, m, size, 0, 0 };
    uint32_t a = s->a, sp = s->sp, bp = s->bp, x, y;
    const uint32_t *pc = code + s->pc;
    int why;
#define AT(p, n) if ((uint32_t)(p) - LOW > size - LOW - (n)) { why = SEGV; goto out; }
    for (;;) {
        uint32_t w = *pc++;
        int32_t n = (int32_t)w >> 8;
        switch (w & 255) {
        case LIT: a = *pc++; break;
        case IMM: a = n; break;
        case LEA: a = bp + n; break;
        case LDL: a = r32(m + bp + n); break;
        case STL: w32(m + bp + n, a); break;
        case LDG: a = r32(m + n); break;
        case STG: w32(m + n, a); break;
        case PUSH: w32(m + (sp -= 4), a); break;
        case PUSHL: w32(m + (sp -= 4), r32(m + bp + n)); break;
        case PUSHI: w32(m + (sp -= 4), n); break;
        case POP: a = r32(m + sp); sp += 4; break;
        case ADJ: sp += n; break;
        case JNZ: if (!a) break; goto jump;
        case JEZ: if (a) break;                          /* fall through */
        case JMP: jump:
            if (code + n < pc && --steps <= 0) { pc = code + n; why = TICK; goto out; }
            pc = code + n;
            break;
        case CALLA:
            n = a - 0x7F000000;
            if ((uint32_t)n >= code[2]) { why = SEGV; goto out; }       /* fall through */
        case CALL:
            if (s->depth == s->most) { why = STACK; goto out; }
            s->f[s->depth].pc = pc - code;
            s->f[s->depth++].bp = bp;
            pc = code + code[s->table + n];
            if (--steps <= 0) { why = TICK; goto out; }
            break;
        case RET:
            sp = bp;
            if (!s->depth) { why = EXIT; goto out; }
            s->depth--;
            pc = code + s->f[s->depth].pc;
            bp = s->f[s->depth].bp;
            break;
        case ENTER:                     /* n: its variables; the next word: with all that it ever pushes */
            if (sp < s->brk || sp - s->brk < *pc) { why = STACK; goto out; }
            pc++;
            bp = sp;
            sp -= n;
            break;
        case CASE: if (a == *pc++) pc = code + n; break;
        case SYS:
            s->a = a;
            why = call(&r, n, sp);
            a = s->a;
            if (why) {
                if (why == -1) { pc--; why = OUT; }
                if (why == HOST) s->host = n;
                if (why == 99) why = EXIT;
                goto out;
            }
            break;
        case COPY:
            x = r32(m + sp); sp += 4;
            AT(x, n) AT(a, n)
            memmove(m + x, m + a, n);
            a = x;
            break;
        case PUSHS: AT(a, n) memmove(m + sp - ((n + 3) & ~3), m + a, n); sp -= (n + 3) & ~3; break;
        case LD: a += n; AT(a, 4) a = r32(m + a); break;
        case LDB: a += n; AT(a, 1) a = (int8_t)m[a]; break;
        case LDUB: a += n; AT(a, 1) a = m[a]; break;
        case LDH: a += n; AT(a, 2) a = (int16_t)r16(m + a); break;
        case LDUH: a += n; AT(a, 2) a = r16(m + a); break;
        case ST: x = r32(m + sp) + n; sp += 4; AT(x, 4) w32(m + x, a); break;
        case STB: x = r32(m + sp) + n; sp += 4; AT(x, 1) m[x] = a; break;
        case STH: x = r32(m + sp) + n; sp += 4; AT(x, 2) m[x] = a; m[x + 1] = a >> 8; break;
        case STP: x = r32(m + sp + 4) + n; AT(x, 4) w32(m + x, a); a = r32(m + sp); sp += 8; break;     /* (x++: what was there) */
        case NEG: a = -a; break;
        case NOT: a = ~a; break;
        case LNOT: a = !a; break;
        case FNEG: a ^= 0x80000000; break;
        case EXTB: a = (int8_t)a; break;
        case EXTUB: a = (uint8_t)a; break;
        case EXTH: a = (int16_t)a; break;
        case EXTUH: a = (uint16_t)a; break;
        case ITOF: a = u_((float)(int32_t)a); break;
        case UTOF: a = u_((float)a); break;
        case FTOI: { float f = f_(a); a = f > -2147483904.f && f < 2147483648.f ? (uint32_t)(int32_t)f : 0x80000000; break; }
        case FTOU: { float f = f_(a); a = f > -1 && f < 4294967296.f ? (uint32_t)f : 0; break; }
        case BOOL: a = (a & 0x7FFFFFFF) != 0; break;
        default:
            switch (w >> 6 & 3) {
            case 0: why = ILL; goto out;
            case 1: y = a; x = r32(m + sp); sp += 4; break;
            case 2: x = a; y = n; break;
            default: x = a; y = r32(m + bp + n);
            }
            switch (w & 63) {
            case ADD: a = x + y; break;
            case SUB: a = x - y; break;
            case MUL: a = x * y; break;
            case DIV: case MOD: case UDIV: case UMOD:
                if (!y) { why = DIV0; goto out; }
                if ((w & 63) == UDIV) a = x / y;
                else if ((w & 63) == UMOD) a = x % y;
                else if (y == ~0u) a = (w & 63) == DIV ? -x : 0;
                else a = (w & 63) == DIV ? (int32_t)x / (int32_t)y : (int32_t)x % (int32_t)y;
                break;
            case AND: a = x & y; break;
            case OR: a = x | y; break;
            case XOR: a = x ^ y; break;
            case SHL: a = x << (y & 31); break;
            case SAR: a = (int32_t)x >> (y & 31); break;
            case SHR: a = x >> (y & 31); break;
            case EQ: a = x == y; break;
            case NE: a = x != y; break;
            case LT: a = (int32_t)x < (int32_t)y; break;
            case LE: a = (int32_t)x <= (int32_t)y; break;
            case GT: a = (int32_t)x > (int32_t)y; break;
            case GE: a = (int32_t)x >= (int32_t)y; break;
            case ULT: a = x < y; break;
            case ULE: a = x <= y; break;
            case UGT: a = x > y; break;
            case UGE: a = x >= y; break;
            case FADD: a = u_(f_(x) + f_(y)); break;
            case FSUB: a = u_(f_(x) - f_(y)); break;
            case FMUL: a = u_(f_(x) * f_(y)); break;
            case FDIV: a = u_(f_(x) / f_(y)); break;
            case FEQ: a = f_(x) == f_(y); break;
            case FNE: a = f_(x) != f_(y); break;
            case FLT: a = f_(x) < f_(y); break;
            case FLE: a = f_(x) <= f_(y); break;
            case FGT: a = f_(x) > f_(y); break;
            case FGE: a = f_(x) >= f_(y); break;
            default: why = ILL; goto out;
            }
        }
    }
out:
    s->a = a; s->sp = sp; s->bp = bp; s->pc = pc - code;
    return why;
}

#ifndef HOST_BUILD
#include "py/runtime.h"
static int digit(int c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : -1; }

/* cvm(state, code, memory, steps) runs. cvm(to, at, text, sum) puts a line of hex digits into `to` -> the new sum, or -1 */
static mp_obj_t run(size_t k, const mp_obj_t *o) {
    mp_buffer_info_t s, c, m;
    (void)k;
    mp_get_buffer_raise(o[0], &s, MP_BUFFER_WRITE);
    if (mp_obj_is_small_int(o[1])) {
        uint32_t at = mp_obj_get_int(o[1]), sum = mp_obj_get_int(o[3]);
        mp_get_buffer_raise(o[2], &c, MP_BUFFER_READ);
        const char *t = c.buf;
        if (at > s.len || c.len / 2 > s.len - at || c.len & 1) return MP_OBJ_NEW_SMALL_INT(-1);
        for (size_t i = 0; i < c.len; i += 2) {
            int x = digit(t[i]), y = digit(t[i + 1]);
            if (x < 0 || y < 0) return MP_OBJ_NEW_SMALL_INT(-1);
            ((uint8_t *)s.buf)[at++] = x << 4 | y;
            sum = (sum * 33 + (x << 4 | y)) & 0xFFFFFFF;
        }
        return MP_OBJ_NEW_SMALL_INT(sum);
    }
    mp_get_buffer_raise(o[1], &c, MP_BUFFER_READ);
    mp_get_buffer_raise(o[2], &m, MP_BUFFER_WRITE);
    if (((uintptr_t)s.buf | (uintptr_t)c.buf | (uintptr_t)m.buf) & 3 || s.len < 256 + 8 || m.len < 1024) mp_raise_ValueError(MP_ERROR_TEXT("size"));
    cvm *v = s.buf;
    if (v->most > (s.len - 256) / 8 || v->pc >= c.len / 4) mp_raise_ValueError(MP_ERROR_TEXT("size"));
    return MP_OBJ_NEW_SMALL_INT(arch84_cvm_run(v, c.buf, m.buf, m.len, mp_obj_get_int(o[3])));
}
MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(arch84_cvm_o, 4, 4, run);
#endif
