/* lib.c: what the compiler and lwIP expect of a C library. (The module calls nothing outside but mod_api) */
#include <stddef.h>
#include <stdint.h>
void *memcpy(void *restrict a, const void *restrict b, size_t n) {
    uint8_t *x = a; const uint8_t *y = b;
    if (!(((uintptr_t)x | (uintptr_t)y) & 3)) for (; n >= 4; n -= 4, x += 4, y += 4) *(uint32_t *)x = *(const uint32_t *)y;
    while (n--) *x++ = *y++;
    return a;
}
void *memmove(void *a, const void *b, size_t n) {
    uint8_t *x = a; const uint8_t *y = b;
    if (x <= y || x >= y + n) while (n--) *x++ = *y++;
    else while (n--) x[n] = y[n];
    return a;
}
void *memset(void *a, int c, size_t n) { uint8_t *x = a; while (n--) *x++ = (uint8_t)c; return a; }
int memcmp(const void *a, const void *b, size_t n) { const uint8_t *x = a, *y = b; for (; n--; x++, y++) if (*x != *y) return *x - *y; return 0; }
char *strcpy(char *restrict a, const char *restrict b) { char *x = a; while ((*x++ = *b++)) ; return a; }
size_t strlen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
int strcmp(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return (uint8_t)*a - (uint8_t)*b; }
int strncmp(const char *a, const char *b, size_t n) { for (; n && *a && *a == *b; n--) a++, b++; return n ? (uint8_t)*a - (uint8_t)*b : 0; }
