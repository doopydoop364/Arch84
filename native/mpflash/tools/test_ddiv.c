/* Host validation for ports/minimal/float_stubs.c __aeabi_ddiv.
 * Compares our pure-integer IEEE-754 division against the host's native `/`
 * bit-exactly (any-NaN treated as equal) over targeted + random values.
 *   cc -O2 -o test_ddiv tools/test_ddiv.c ports/minimal/float_stubs.c && ./test_ddiv
 */
#include <stdio.h>
#include <stdint.h>
#include <math.h>

double __aeabi_ddiv(double, double);
typedef union { double d; uint64_t u; } U;

static int eq(double got, double ref) {
    if (isnan(got) && isnan(ref)) return 1;      /* any NaN acceptable */
    U g, r; g.d = got; r.d = ref;
    return g.u == r.u;
}
static long fails = 0, total = 0;
static void chk(double a, double b) {
    double ref = a / b, got = __aeabi_ddiv(a, b);
    total++;
    if (!eq(got, ref)) {
        if (fails < 12) {
            U ua, ub, ug, ur; ua.d=a; ub.d=b; ug.d=got; ur.d=ref;
            printf("MISMATCH a=%a b=%a -> got=%a(%016lx) ref=%a(%016lx)\n",
                   a, b, got, ug.u, ref, ur.u);
        }
        fails++;
    }
}

int main(void) {
    /* targeted: Arch84 constants + classic edges */
    double T[] = {0.5, 1048576.0, 9.5367431640625e-07, 1.0, 2.0, 3.0, 10.0,
                  0.1, 0.2, 0.3, 100.0, 60.0, 84.0, 1e9, 1e-9,
                  0.0, -0.0, 1.0/0.0, -1.0/0.0, 1e308, 2.2e-308, 4.9e-324};
    int n = sizeof(T)/sizeof(T[0]);
    for (int i = 0; i < n; i++)
        for (int j = 0; j < n; j++) chk(T[i], T[j]);

    /* random bit patterns (covers NaN/Inf/subnormal/zero) */
    uint64_t s = 0x9E3779B97F4A7C15ULL;
    for (long i = 0; i < 30000000L; i++) {
        s ^= s << 13; s ^= s >> 7; s ^= s << 17; U a; a.u = s;
        s ^= s << 13; s ^= s >> 7; s ^= s << 17; U b; b.u = s;
        chk(a.d, b.d);
    }
    printf("total=%ld fails=%ld : %s\n", total, fails, fails ? "FAIL" : "OK");
    return fails ? 1 : 0;
}
