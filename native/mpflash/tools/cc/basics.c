#include <stdio.h>
#define MAX(a, b) ((a) > (b) ? (a) : (b))
#define N 10
#define SQ(x) ((x) * (x))
#if N > 5 && !defined(FOO)
int chosen = 1;
#else
int chosen = 2;
#endif
#ifdef NOPE
syntax error here
#elif N == 10
int elif = 3;
#endif
enum color { RED, GREEN = 5, BLUE };
typedef struct point { int x, y; char name[8]; } point;
struct node { int v; struct node *next; };
union u { int i; unsigned char b[4]; float f; };
int g[5] = { 1, 2, 3 };
char msg[] = "hello";
char *words[] = { "one", "two", "three", 0 };
int m[3][4] = { { 1, 2 }, { 3, 4, 5, 6 }, 7, 8 };
point pts[] = { { 1, 2, "ab" }, { .y = 9, .name = "zz" } };
int *gp = &g[2];
static short sh = -7;
unsigned char uc = 200;
float pi = 3.25;
int counter(void) { static int n = 3; return n++; }
int fact(int n) { return n < 2 ? 1 : n * fact(n - 1); }
int fib(int n) { if (n < 2) return n; return fib(n - 1) + fib(n - 2); }
int even(int n);
int odd(int n) { return n == 0 ? 0 : even(n - 1); }
int even(int n) { return n == 0 ? 1 : odd(n - 1); }
int add(int a, int b) { return a + b; }
int mul(int a, int b) { return a * b; }
int (*table[2])(int, int) = { add, mul };
int apply(int (*f)(int, int), int a, int b) { return f(a, b) + (*f)(1, 1); }
void swap(int *a, int *b) { int t = *a; *a = *b; *b = t; }
int sum(int n, ...) { va_list ap; int s = 0; va_start(ap, n); while (n--) s += va_arg(ap, int); va_end(ap); return s; }
int area(point p) { p.x *= 2; return p.x * p.y + p.name[0]; }
int cmp(const void *a, const void *b) { return *(int *)a - *(int *)b; }
int main(int argc, char **argv) {
    printf("%d %d %d %d\n", argc, chosen, elif, BLUE);
    printf("%d %d %d %d\n", counter(), fact(10), fib(15), even(10));
    printf("%d\n", counter());
    printf("%d %d %d\n", MAX(MAX(3, 9), 4), SQ(1 + 2), sizeof(point));
    printf("%s %s %c %d\n", msg, words[2], words[1][1], (int)sizeof msg);
    for (int i = 0; words[i]; i++) printf("[%s]", words[i]);
    puts("");
    for (int i = 0; i < 3; i++) for (int j = 0; j < 4; j++) printf("%d%c", m[i][j], j == 3 ? '\n' : ' ');
    printf("%d %d %s %d %s\n", pts[0].x, pts[0].y, pts[0].name, pts[1].y, pts[1].name);
    printf("%d %d %d %.2f %d\n", *gp, sh, uc, pi, table[1](6, 7));
    printf("%d %d\n", apply(add, 3, 4), apply(&mul, 3, 4));
    int a = 3, b = 4;
    swap(&a, &b);
    printf("%d %d %d\n", a, b, sum(4, 1, 2, 3, 4));
    point p = { 3, 4, "q" }, q;
    q = p; q.x++;
    printf("%d %d %d\n", area(q), q.x, p.x);
    struct node n3 = { 3, 0 }, n2 = { 2, &n3 }, n1 = { 1, &n2 };
    for (struct node *k = &n1; k; k = k->next) printf("%d ", k->v);
    puts("");
    union u u; u.f = 1.0f; printf("%x %d\n", u.i, u.b[3]);
    int x = 5;
    x += 3; x -= 1; x *= 4; x /= 3; x %= 5; x <<= 3; x >>= 1; x |= 3; x &= 14; x ^= 9;
    printf("%d ", x); printf("%d ", x++); printf("%d ", --x); printf("%d %d\n", -x, ~x);
    char c = 127; c++; unsigned char d = 255; d += 2; short s = 32767; s++;
    printf("%d %d %d\n", c, d, s);
    char buf[20]; char *z = buf; for (char *w = "copy me"; (*z++ = *w++); ); printf("%s\n", buf);
    unsigned un = 5; printf("%u %d %d %u\n", un - 6, un - 6 > 0, -1 < un, -7 / 2u);
    printf("%d %d %d %d\n", -7 / 2, -7 % 2, -7 >> 1, 1 << 5);
    switch (x) { case 1: puts("1"); case 2: puts("2"); break; case 12: puts("twelve"); default: puts("def"); }
    for (int i = 0; ; i++) { if (i == 3) continue; if (i > 6) break; switch (i) { case 5: continue; default: printf("%d ", i); } }
    puts("");
    int i = 0; do { i += 2; } while (i < 7); while (i-- > 5) printf("%d,", i); puts("");
    goto end; puts("not here");
end:
    printf("%s %d %d\n", 1 ? "yes" : "no", 0 || 2, 3 && 0);
    int arr[] = { 5, 2, 9, -1, 4, 4, 0 }; qsort(arr, 7, sizeof arr[0], cmp);
    for (i = 0; i < 7; i++) printf("%d ", arr[i]);
    puts("");
    int (*pa)[4] = m; pa++; printf("%d %d %d\n", (*pa)[1], pa[1][0], (int)(&arr[5] - &arr[2]));
    int *dyn = malloc(40 * sizeof *dyn); for (i = 0; i < 40; i++) dyn[i] = i * i; printf("%d\n", dyn[39]); free(dyn);
    printf("%d %d\n", sizeof(int[3][5]), sizeof(union u));
    bool t = 0.5; t = 7; printf("%d %d\n", t, (bool)0);
    printf("%d\n", (1, 2, 3));
    return a + b;
}
