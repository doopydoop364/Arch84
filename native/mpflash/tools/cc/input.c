int main() {
    int a, b, n; char w[20], c, line[40]; float f;
    n = scanf("%d %d", &a, &b); printf("%d: %d %d\n", n, a, b);
    n = scanf("%s %f", w, &f); printf("%d: %s %.3f\n", n, w, f);
    n = scanf(" %c,%d", &c, &a); printf("%d: %c %d\n", n, c, a);
    while ((a = getchar()) != '\n');
    while (fgets(line, sizeof line, stdin)) printf("<%s>", line);
    printf("%d\n", getchar());
    return 0;
}
