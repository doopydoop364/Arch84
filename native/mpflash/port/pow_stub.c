/* pow_stub.c - tiny pow() replacement for the Arch84 flash-XIP build.
 *
 * The real lib/libm_dbl/pow.c is ~2.5 KB of mpim (the largest leaf function in
 * the image) and Arch84 uses neither the `**` operator nor float literals with
 * an exponent (scanned: 0 uses). The only paths that statically reference pow()
 * are:
 *   - py/parsenum.c: dec_val *= pow(10, exp_val)   (float literal "NeM")
 *   - py/modbuiltins.c round(): pow(10, ndigits)
 *   - py/objfloat.c: the `**` operator
 * The first two always pass an INTEGER exponent, so a binary-exponentiation
 * implementation is exact enough for them. `**` with a fractional exponent is
 * never used by Arch84; it returns NaN here. If a future command needs real
 * fractional pow, restore lib/libm_dbl/pow.c for libm_pow.o.
 *
 * Pure integer/double arithmetic (no .rodata), so it is PIC with no dynamic
 * relocations -- required for XIP.
 */

double pow(double x, double y) {
    long n = (long)y;
    if ((double)n == y) {                 /* integer exponent: exact-ish */
        double r = 1.0, b = x;
        int neg = (n < 0);
        unsigned long m = neg ? (unsigned long)(-n) : (unsigned long)n;
        while (m) {
            if (m & 1ul) {
                r *= b;
            }
            b *= b;
            m >>= 1ul;
        }
        return neg ? (1.0 / r) : r;
    }
    return __builtin_nan("");             /* fractional exponent: unused */
}
