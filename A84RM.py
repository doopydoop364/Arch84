# A84RM: runs the small program A84RE makes of a pattern (Arch84 module, lazily loaded). It never looks
# twice at the same place in the same state.


def isword(c):
    return c == "_" or c.isalpha() or c.isdigit()


class Matcher:
    def search(self, s, start=0):
        # -> [start, end, start of group 1, end of group 1 ...] of the first match, or None
        if self.fold:
            s = s.lower()
        p = self.p
        lit = p[0]
        while start <= len(s):
            if lit[0] == "c":                       # jump to where it can begin
                start = s.find(lit[1], start)
                if start < 0:
                    return None
            m = self.at(s, start)
            if m is not None:
                return m
            if lit[0] == "^":
                return None
            start += 1
        return None

    def at(self, s, start):
        p = self.p
        n = len(s)
        size = len(p)
        seen = None if self.refs else {}
        stack = [(0, start, [start, start] + [-1] * (2 * self.n - 2))]
        steps = 0
        best = None
        while stack:
            pc, i, g = stack.pop()
            while True:
                x = p[pc]
                k = x[0]
                if k == "split" or k == "loop":
                    steps += 1
                    if seen is not None:
                        key = pc + size * i
                        if key in seen:
                            break
                        seen[key] = 1
                    elif steps > 5000:
                        break
                    if k == "loop":
                        pc = x[1]
                        continue
                    stack.append((x[2], i, g))
                    pc = x[1]
                    continue
                if k == "end":
                    g = g[:]
                    g[1] = i
                    if best is None or i > best[1]:
                        best = g                    # the longest one, as grep does
                    if i == n or not stack:
                        return best
                    break
                if k == "jmp":
                    pc = x[1]
                    continue
                if k == "save":
                    g = g[:]
                    g[x[1]] = i
                elif k == "^":
                    if i != 0:
                        break
                elif k == "$":
                    if i != n:
                        break
                elif k == "ref":
                    a = g[2 * x[1]]
                    b = g[2 * x[1] + 1]
                    if a < 0 or b < 0 or s[i:i + b - a] != s[a:b]:
                        break
                    i += b - a
                elif k in "bB<>" and len(k) == 1:
                    l = i > 0 and isword(s[i - 1])
                    r = i < n and isword(s[i])
                    if not (l != r if k == "b" else l == r if k == "B" else r and not l if k == "<" else l and not r):
                        break
                else:
                    if i >= n:
                        break
                    c = s[i]
                    if k == "c":
                        if c != x[1]:
                            break
                    elif k == "set":
                        hit = False
                        for a, b in x[2]:
                            if a <= c <= b:
                                hit = True
                                break
                        if hit == x[1]:
                            break
                    i += 1
                pc += 1
        return best
