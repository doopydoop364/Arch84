/* Position-independent soft-float routines for the Arch84 XIP build.
 *
 * devkitARM's v6-m libgcc __aeabi_ddiv carries a .text relocation (it references
 * a constant via an absolute address, which `-shared` turns into an R_ARM_RELATIVE
 * in .text). Our XIP image runs .text directly from read-only flash and cannot
 * fix up a .text reloc at load time, so we must provide ddiv ourselves. This
 * implementation is pure integer bit-manipulation: no .rodata reference, hence
 * no reloc. It is validated against the host's native division (tools/test_ddiv.c)
 * over millions of values before being trusted on-device.
 *
 * IEEE-754 binary64 division with round-half-to-even and subnormal support.
 */
#include <stdint.h>

typedef union { double d; uint64_t u; } d64_t;

#define EXP_MASK   0x7FFULL
#define MANT_MASK  0x000FFFFFFFFFFFFFULL
#define IMPLICIT   0x0010000000000000ULL   /* bit 52 */
#define SIGN_BIT   0x8000000000000000ULL
#define QNAN       0x7FF8000000000000ULL
#define INF        0x7FF0000000000000ULL

double __aeabi_ddiv(double da, double db) {
    d64_t A, B, R;
    A.d = da; B.d = db;
    uint64_t sign = (A.u ^ B.u) & SIGN_BIT;
    int ea = (int)((A.u >> 52) & EXP_MASK);
    int eb = (int)((B.u >> 52) & EXP_MASK);
    uint64_t ma = A.u & MANT_MASK;
    uint64_t mb = B.u & MANT_MASK;

    /* --- special values --- */
    if (ea == 0x7FF) {                         /* a is Inf or NaN */
        if (ma) { R.u = A.u | 0x0008000000000000ULL; return R.d; }   /* NaN(a) */
        if (eb == 0x7FF) {                     /* Inf / (Inf or NaN) */
            R.u = mb ? (B.u | 0x0008000000000000ULL) : QNAN; return R.d;
        }
        R.u = sign | INF; return R.d;                                /* Inf/finite */
    }
    if (eb == 0x7FF) {                         /* b is Inf or NaN, a finite */
        if (mb) { R.u = B.u | 0x0008000000000000ULL; return R.d; }   /* NaN(b) */
        R.u = sign; return R.d;                                      /* finite/Inf = 0 */
    }
    if (eb == 0 && mb == 0) {                  /* divide by zero */
        if (ea == 0 && ma == 0) { R.u = QNAN; return R.d; }          /* 0/0 */
        R.u = sign | INF; return R.d;                                /* x/0 = Inf */
    }
    if (ea == 0 && ma == 0) { R.u = sign; return R.d; }              /* 0/x = 0 */

    /* --- normalize operands to [2^52, 2^53) with unbiased exponents --- */
    int expa, expb;
    if (ea == 0) { expa = -1022; while (!(ma & IMPLICIT)) { ma <<= 1; expa--; } }
    else         { ma |= IMPLICIT; expa = ea - 1023; }
    if (eb == 0) { expb = -1022; while (!(mb & IMPLICIT)) { mb <<= 1; expb--; } }
    else         { mb |= IMPLICIT; expb = eb - 1023; }

    /* Q = floor(ma * 2^54 / mb); ma/mb in (0.5, 2) -> Q in (2^53, 2^55).
     * Binary long division, compare-then-shift: after n iterations
     * q = floor(ma * 2^(n-1) / mb), so 55 iterations give the 2^54 scaling.
     * rem stays < mb each step, so rem<<1 < 2^54 never overflows. */
    uint64_t q = 0, rem = ma;
    for (int i = 0; i < 55; i++) {
        q <<= 1;
        if (rem >= mb) { rem -= mb; q |= 1; }
        rem <<= 1;
    }
    uint64_t sticky = (rem != 0);

    /* normalize Q to a 53-bit mantissa (leading 1 at bit 52) */
    int bexp, shift;
    if (q & (1ULL << 54)) { shift = 2; bexp = expa - expb + 1023; }      /* Q 55-bit */
    else                  { shift = 1; bexp = expa - expb - 1 + 1023; }  /* Q 54-bit */

    uint64_t mant = q >> shift;
    uint64_t dropped = q & ((1ULL << shift) - 1);
    uint64_t guard = (dropped >> (shift - 1)) & 1;      /* round bit */
    if (dropped & ((1ULL << (shift - 1)) - 1)) sticky = 1;

    /* --- overflow --- */
    if (bexp >= 0x7FF) { R.u = sign | INF; return R.d; }

    /* --- underflow / subnormal result --- */
    if (bexp <= 0) {
        int rsh = 1 - bexp;                    /* >= 1 */
        if (rsh > 54) { R.u = sign; return R.d; }     /* too small -> signed 0 */
        uint64_t ng, ns, m2;
        if (rsh == 1) {
            ng = mant & 1; ns = guard | sticky; m2 = mant >> 1;
        } else {
            uint64_t low = mant & ((1ULL << rsh) - 1);
            ng = (mant >> (rsh - 1)) & 1;
            ns = guard | sticky | ((low & ((1ULL << (rsh - 1)) - 1)) != 0);
            m2 = mant >> rsh;
        }
        if (ng && (ns || (m2 & 1))) m2++;
        R.u = sign | m2;        /* m2<=2^52: exp field 0 (subnormal) or 1 (min normal) */
        return R.d;
    }

    /* --- round half-to-even (normal case) --- */
    if (guard && (sticky || (mant & 1))) {
        mant++;
        if (mant & (1ULL << 53)) { mant >>= 1; bexp++; }      /* carry out */
        if (bexp >= 0x7FF) { R.u = sign | INF; return R.d; }
    }
    R.u = sign | ((uint64_t)bexp << 52) | (mant & MANT_MASK);
    return R.d;
}
