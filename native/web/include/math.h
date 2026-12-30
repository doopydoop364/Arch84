/* for WebAssembly: only double, and what the processor has as one instruction (math.c). The rest is MicroPython's lib/libm_dbl */
#ifndef WEB_MATH_H
#define WEB_MATH_H
#include <stdint.h>
typedef float float_t;
typedef double double_t;
#define M_PI 3.14159265358979323846
#define M_E 2.7182818284590452354
#define HUGE_VAL __builtin_inf()
#define INFINITY __builtin_inff()
#define NAN __builtin_nanf("")
#define FP_NAN 0
#define FP_INFINITE 1
#define FP_ZERO 2
#define FP_SUBNORMAL 3
#define FP_NORMAL 4
#define FP_ILOGB0 (-2147483647 - 1)
#define FP_ILOGBNAN FP_ILOGB0
#define isnan(x) __builtin_isnan(x)
#define isinf(x) __builtin_isinf(x)
#define isfinite(x) __builtin_isfinite(x)
#define isnormal(x) __builtin_isnormal(x)
#define signbit(x) __builtin_signbit(x)
#define fpclassify(x) __builtin_fpclassify(FP_NAN, FP_INFINITE, FP_NORMAL, FP_SUBNORMAL, FP_ZERO, x)
double fabs(double), copysign(double, double), nan(const char *), floor(double), ceil(double), trunc(double), rint(double), nearbyint(double), sqrt(double);
double fmod(double, double), pow(double, double), scalbn(double, int), ldexp(double, int), frexp(double, int *), modf(double, double *);
double sin(double), cos(double), tan(double), asin(double), acos(double), atan(double), atan2(double, double), exp(double), expm1(double), log(double), log1p(double);
double sinh(double), cosh(double), tanh(double), asinh(double), acosh(double), atanh(double), log2(double), log10(double), erf(double), erfc(double), tgamma(double), lgamma(double);
float sqrtf(float), fabsf(float), floorf(float), ceilf(float), truncf(float);
#endif
