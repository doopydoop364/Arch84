struct S { char c; short s; int i; struct { int in; char t[3]; } sub; unsigned char bits; };
struct S gs = { 'a', -2, 3, { 4, "xy" }, 255 };
int matrix[2][3][2];
typedef int (*op)(int);
int twice(int x) { return x * 2; }
int inc(int x) { return x + 1; }
op pick(int k) { return k ? twice : inc; }
char *name(int k) { switch (k) { case 0: return "zero"; case 1: return "one"; } return "many"; }
void fill(int a[][3], int n) { for (int i = 0; i < n; i++) for (int j = 0; j < 3; j++) a[i][j] = i * 10 + j; }
float avg(float *p, int n) { float s = 0; for (int i = 0; i < n; i++) s += p[i]; return s / n; }
unsigned gcd(unsigned a, unsigned b) { return b ? gcd(b, a % b) : a; }
int side = 0;
int touch(int v) { side = side * 10 + v; return v; }
struct list { struct list *next; int v; } *head;
void add(int v) { struct list *l = malloc(sizeof(struct list)); l->v = v; l->next = head; head = l; }
int main() {
    struct S s = gs, *p = &s, arr[2] = { { 'b' }, { 'c', 1, 2, { 3, "z" }, 4 } };
    p->i += 10; p->sub.in++; p->bits++; p->s--;
    printf("%c %d %d %d %s %d %d\n", p->c, p->s, p->i, p->sub.in, p->sub.t, p->bits, (int)sizeof(struct S));
    printf("%d %c %d %s %d\n", arr[0].i, arr[1].c, arr[1].sub.in, arr[1].sub.t, arr[1].bits);
    arr[0] = arr[1]; arr[0].sub.t[0] = 'Q'; printf("%s %s\n", arr[0].sub.t, arr[1].sub.t);
    for (int i = 0; i < 12; i++) *(&matrix[0][0][0] + i) = i;
    printf("%d %d %d\n", matrix[1][2][1], matrix[0][1][0], (int)sizeof matrix[0]);
    printf("%d %d %s %s\n", pick(1)(21), pick(0)(21), name(1), name(5));
    int a[2][3]; fill(a, 2); printf("%d %d\n", a[1][2], a[0][1]);
    float f[4] = { 1.5, 2.5, 3.5 }; printf("%.3f\n", avg(f, 4));
    printf("%u\n", gcd(1071, 462));
    if (touch(0) && touch(1)) touch(2); if (touch(3) || touch(4)) touch(5); touch(6) ? touch(7) : touch(8);
    printf("%d\n", side);
    for (int i = 0; i < 5; i++) add(i * i);
    int t = 0; for (struct list *l = head; l; l = l->next) t = t * 7 + l->v; printf("%d\n", t);
    while (head) { struct list *n = head->next; free(head); head = n; }
    char *q[3]; for (int i = 0; i < 3; i++) { q[i] = malloc(100); sprintf(q[i], "block %d", i); } free(q[1]); q[1] = calloc(10, 8); printf("%s %d %s\n", q[0], q[1][79], q[2]);
    int i = 5, *ip = &i, **ipp = &ip; **ipp = 6; (*ip)++; printf("%d %d\n", i, *ip-- == 7);
    int v[5] = { 0, 1, 2, 3, 4 }, *w = v; *w++ = 9; *++w = 8; w[1]--; printf("%d %d %d %d %d\n", v[0], v[1], v[2], v[3], v[4]);
    float x = 0.1; float y = x++; x += 2; x *= 3; int k = x; k += 1.7; printf("%.6f %.6f %d\n", x, y, k);
    f[1]++; f[2]--; y = f[1]++; printf("%.2f %.2f %.2f\n", f[1], f[2], y);
    unsigned char uc = 250; int old = uc++; uc += 10; printf("%d %d %d\n", old, uc, (signed char)uc);
    printf("%d %d %d\n", (int)3.99, (int)-3.99, (unsigned)3e9 > 5);
    printf("%d %d %d\n", 5 > 3 == 1, 1 + 2 * 3 - 4 / 2 % 3, (2 | 1 ^ 3 & 2) << 1);
    int big = 2147483647; big++; printf("%d %d\n", big, big / -1);
    int day = 3; char *str = day == 1 ? "mo" : day == 3 ? "we" : "??"; puts(str);
    for (int a = 0, b = 10; a < b; a++, b--) if (a + 1 == b - 1) printf("%d %d\n", a, b);
    { int day = 9; { extern int side; printf("%d %d\n", day, side); } } printf("%d\n", day);
    int c = 0; loop: c++; if (c < 5) goto loop; printf("%d\n", c);
    const char *const cs = "const"; printf("%s %ld %lu %hd\n", cs, 5L, 6UL, 7);
    double d = 1; for (int i = 0; i < 10; i++) d /= 3; printf("%e %d\n", d, d != 0);
    if (!x) puts("no"); else if (!!x) puts("float true"); if (-0.0) puts("wrong");
    int neg = -5; unsigned um = neg; printf("%u %d %u\n", um, um > 100, um >> 28); printf("%d %d\n", neg >> 1, neg & 0xFF);
    printf("%d\n", ((int (*)(int))twice)(4)); int *np = NULL; printf("%d %d\n", np == 0, !np);
    exit(42);
}
