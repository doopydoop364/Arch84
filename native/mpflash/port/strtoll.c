/* Minimal strtoll for the XIP build: MICROPY_LONGINT_IMPL_LONGLONG parses int
 * literals with it, and we link -nostdlib. Pure integer code (no .rodata refs),
 * so it is position-independent with no dynamic relocations. Handles leading
 * whitespace, sign, base 0/8/10/16 with 0x/0 prefixes, and sets *endptr. */
typedef long long ll_t;
typedef unsigned long long ull_t;

ll_t strtoll(const char *s, char **endptr, int base) {
    const char *p = s;
    while (*p == ' ' || *p == '\t' || *p == '\n' ||
           *p == '\r' || *p == '\f' || *p == '\v') {
        p++;
    }
    int neg = 0;
    if (*p == '+' || *p == '-') {
        neg = (*p == '-');
        p++;
    }
    if ((base == 0 || base == 16) && p[0] == '0' && (p[1] == 'x' || p[1] == 'X')) {
        p += 2;
        base = 16;
    } else if ((base == 0 || base == 8) && p[0] == '0') {
        base = 8;
    } else if (base == 0) {
        base = 10;
    }
    ull_t acc = 0;
    for (;;) {
        char c = *p;
        int d;
        if (c >= '0' && c <= '9') {
            d = c - '0';
        } else if (c >= 'a' && c <= 'z') {
            d = c - 'a' + 10;
        } else if (c >= 'A' && c <= 'Z') {
            d = c - 'A' + 10;
        } else {
            break;
        }
        if (d >= base) {
            break;
        }
        acc = acc * (ull_t)base + (ull_t)d;
        p++;
    }
    if (endptr) {
        *endptr = (char *)p;
    }
    return neg ? -(ll_t)acc : (ll_t)acc;
}

/* unsigned variant, in case int(x, base) with large magnitude needs it */
ull_t strtoull(const char *s, char **endptr, int base) {
    return (ull_t)strtoll(s, endptr, base);
}
