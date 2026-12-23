# A84BX: the functions of bc -l (Arch84 module, loaded by A84BC): s, c, a, l, e. Whole numbers all the way: x * 10**w,
# w digits after the point, some more than asked for.
from A84BC import quot, root, scaled


def atan(x, one):
    k = 0
    while abs(x) * 5 > one:             # atan x = 2 atan(x / (1 + sqrt(1 + x*x)))
        x = quot(x * one, one + root(one * one + x * x))
        k += 1
    q = x * x // one
    s = t = x
    n = 1
    while t:
        t = -quot(t * q, one)
        n += 2
        s += quot(t, n)
    return s << k if s >= 0 else -(-s << k)


def sine(x, one):
    x = x - quot(x, 8 * atan(one, one)) * 8 * atan(one, one)
    q = x * x // one
    s = t = x
    n = 1
    while t:
        n += 2
        t = -quot(t * q, one * n * (n - 1))
        s += t
    return s


def exp(x, one):
    k = 0
    while abs(x) > one // 4:
        x = quot(x, 2)
        k += 1
    s = t = one
    n = 0
    while t:
        n += 1
        t = quot(t * x, one * n)
        s += t
    for n in range(k):
        s = s * s // one
    return s


def log(x, one):
    k = 1
    while x > 2 * one or 2 * x < one:
        x = root(x * one)
        k += 1
    x = quot((x - one) * one, x + one)
    q = x * x // one
    s = t = x
    n = 1
    while t:
        t = quot(t * q, one)
        n += 2
        s += quot(t, n)
    return s << k if s >= 0 else -(-s << k)


def run(name, a, n):
    # -> the digits of name(a) with n of them after the point
    if name == "l" and a[0] <= 0:
        return 10 ** n - 10 ** (2 * n)
    whole = scaled(a, 0)
    w = n + 8 + len(str(whole))
    if name == "e":
        if whole > 5000:
            raise ValueError("too large")
        w = n + 10 + max(whole, 0) // 2
    one = 10 ** w
    x = scaled(a, w)
    if name == "e":
        x = exp(x, one)
    elif name == "l":
        x = log(x, one)
    elif name == "a":
        x = atan(x, one)
    else:
        x = sine(x if name == "s" else x + 2 * atan(one, one), one)
    return scaled((x, w), n)
