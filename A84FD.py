# A84FD: find (Arch84 module, lazily loaded). The expression becomes nested tuples, (function, argument ...), and is
# worked out for every file: f(p, name, node, depth) -> true or false.
from A84FS import LINK, VFSError, basename, dlen, usual
from A84PE import mark
from A84CD import COMMANDS, fail, join


class Find:
    def __init__(self, sh, args):
        self.sh = sh
        self.a = args
        self.i = 0
        self.low = 0            # -mindepth
        self.high = 9999
        self.deep = False       # -depth, -delete: what is in a directory before it
        self.quiet = False      # an action of its own: no -print at the end
        self.more = []          # [command, files] of -exec ... +
        self.st = 0
        self.stop = False
        self.pruned = False
        self.now = None

    def word(self, opt):
        if self.i >= len(self.a):
            raise ValueError("missing argument to '" + opt + "'")
        self.i += 1
        return self.a[self.i - 1]

    def any(self):
        x = self.all()
        while self.i < len(self.a) and self.a[self.i] in ("-o", "-or"):
            self.i += 1
            x = (self.either, x, self.all())
        return x

    def all(self):
        x = self.one()
        while self.i < len(self.a) and self.a[self.i] not in ("-o", "-or", ")"):
            if self.a[self.i] in ("-a", "-and"):
                self.i += 1
            x = (self.both, x, self.one())
        return x

    def one(self):
        if self.i >= len(self.a):
            raise ValueError("expected an expression")
        o = self.word("")
        if o == "!" or o == "-not":
            return (self.negate, self.one())
        if o == "(":
            x = self.any()
            if self.i >= len(self.a):
                raise ValueError("missing ')'")
            self.i += 1
            return x
        f = getattr(self, "t_" + o[1:], None) if o[:1] == "-" else None
        if f is not None:
            return (f, self.word(o))
        f = getattr(self, "a_" + o[1:], None) if o[:1] == "-" else None
        if f is not None:
            if o not in ("-true", "-false", "-empty", "-prune"):
                self.quiet = self.quiet or o != "-quit"
            if o == "-delete":
                self.deep = True
            return (f, None)
        if o == "-maxdepth" or o == "-mindepth":
            v = self.word(o)
            if not v.isdigit():
                raise ValueError("Expected a positive decimal integer argument to " + o + ", but got '" + v + "'")
            if o == "-maxdepth":
                self.high = int(v)
            else:
                self.low = int(v)
            return (self.a_true, None)
        if o == "-depth":
            self.deep = True
            return (self.a_true, None)
        if o == "-exec":
            return self.command()
        raise ValueError(("unknown predicate '" if o[:1] == "-" else "paths must precede expression: '") + o + "'")

    def command(self):
        self.quiet = True
        c = []
        while True:
            w = self.word("-exec")
            if w == ";":
                return (self.do, c)
            if w == "+" and c[-1:] == ["{}"]:
                self.more.append([c[:-1], []])
                return (self.gather, self.more[-1])
            c.append(w)

    # ---- called with (tuple, path shown, path, node)
    def ok(self, x, p, q, n):
        return x[0](x, p, q, n)

    def either(self, x, p, q, n):
        return x[1][0](x[1], p, q, n) or x[2][0](x[2], p, q, n)

    def both(self, x, p, q, n):
        return x[1][0](x[1], p, q, n) and x[2][0](x[2], p, q, n)

    def negate(self, x, p, q, n):
        return not x[1][0](x[1], p, q, n)

    def do(self, x, p, q, n):
        return self.sh.call([w.replace("{}", p) for w in x[1]]) == 0

    def gather(self, x, p, q, n):
        x[1][1].append(p)
        return True

    def match(self, pat, s):
        h = self.sh.helper("A84SX")
        i = pat.find("\\")
        while 0 <= i < len(pat) - 1:            # \* means a star
            c = mark(pat[i + 1])
            pat = pat[:i] + c + pat[i + 2:]
            i = pat.find("\\", i + len(c))
        return h.match(pat, s)

    def t_name(self, x, p, q, n):
        return self.match(x[1], basename(p.rstrip("/")) or "/")

    def t_iname(self, x, p, q, n):
        return self.match(x[1].lower(), basename(p.rstrip("/")).lower() or "/")

    def t_path(self, x, p, q, n):
        return self.match(x[1], p)

    def t_type(self, x, p, q, n):
        if x[1] not in ("f", "d", "l"):
            raise ValueError("Unknown argument to -type: " + x[1])
        return x[1] == ("d" if n.is_dir else "l" if n.m == LINK else "f")

    def compare(self, s, v, opt):
        # +N more than, -N less than, N exactly
        d = s.lstrip("+-")
        if not d.isdigit():
            raise ValueError("invalid argument '" + s + "' to '" + opt + "'")
        d = int(d)
        return v > d if s[0] == "+" else v < d if s[0] == "-" else v == d

    def t_size(self, x, p, q, n):
        s = x[1]
        u = {"c": 1, "w": 2, "b": 512, "k": 1024, "M": 1048576}.get(s[-1:])
        v = 0 if n.is_dir else dlen(n.data)
        return self.compare(s[:-1] if u else s, (v + (u or 512) - 1) // (u or 512), "-size")

    def t_mmin(self, x, p, q, n):
        return self.compare(x[1], self.age(n), "-mmin")

    def t_mtime(self, x, p, q, n):
        return self.compare(x[1], self.age(n) // 1440, "-mtime")

    def age(self, n):
        if self.now is None:
            v = self.sh.vfs
            if v.clk is None:
                raise ValueError("the clock is not set (date -s)")
            from A84FS import mono_s
            self.now = (v.clk + mono_s()) // 60
        return self.now - n.t

    def t_newer(self, x, p, q, n):
        r = self.sh.vfs.get(self.sh.resolve(x[1]), False)
        if r is None:
            raise ValueError("'" + x[1] + "': No such file or directory")
        return n.t > r.t

    def t_perm(self, x, p, q, n):
        s = x[1]
        k = s[:1]
        if k == "-" or k == "/":
            s = s[1:]
        if not s.isdigit() or "8" in s or "9" in s:
            raise ValueError("invalid mode '" + x[1] + "'")
        w = int(s, 8)
        m = 0o777 if n.m == LINK else (usual(q, n.is_dir) if n.m is None else n.m) % 4096
        return m & w == w if k == "-" else m & w != 0 or w == 0 if k == "/" else m == w

    def a_empty(self, x, p, q, n):
        return not n.children if n.is_dir else n.m != LINK and dlen(n.data) == 0

    def a_true(self, x, p, q, n):
        return True

    def a_false(self, x, p, q, n):
        return False

    def a_print(self, x, p, q, n):
        self.sh.out(p + "\n")
        return True

    def a_prune(self, x, p, q, n):
        self.pruned = True
        return True

    def a_quit(self, x, p, q, n):
        self.stop = True
        return True

    def a_delete(self, x, p, q, n):
        if p == ".":
            return True
        try:
            if (self.sh.vfs.real(self.sh.cwd) + "/").startswith(self.sh.vfs.real(q, False) + "/"):
                raise VFSError("is the current directory")
            self.sh.vfs.remove(q)
            return True
        except VFSError as e:
            self.st = fail(self.sh, "find", "cannot delete '" + p + "'", e)
            return False

    def walk(self, x, start, root):
        # (level, shown, path, 1: what was in it is done). Never through a link
        v = self.sh.vfs
        todo = [(0, start, root, 0)]
        while todo and not self.stop:
            self.sh.poll()
            d, p, q, done = todo.pop()
            n = v.get(q, False)
            if n is None:
                continue                # (-exec rm)
            self.pruned = False
            if d >= self.low and (done or not self.deep or not n.is_dir or d >= self.high):
                if x[0](x, p, q, n) and not self.quiet:
                    self.sh.out(p + "\n")
                n = v.get(q, False)
            if done or n is None or not n.is_dir or d >= self.high or self.pruned and not self.deep:
                continue
            if self.deep:
                todo.append((d, p, q, 1))
            names = v.listdir(q)
            for j in range(len(names) - 1, -1, -1):
                todo.append((d + 1, join(p, names[j]), join(q, names[j]), 0))


def cmd_find(sh, args):
    k = 0
    while k < len(args) and args[k][:1] != "-" and args[k] not in ("(", "!"):
        k += 1
    f = Find(sh, args[k:])
    try:
        x = f.any() if args[k:] else (f.a_true, None)
        if f.i < len(f.a):
            raise ValueError("unexpected ')'")
        for s in args[:k] or ["."]:
            q = sh.resolve(s)
            if s == "" or sh.vfs.get(q, False) is None:
                sh.err("find: '" + s + "': No such file or directory")
                f.st = 1
                continue
            f.walk(x, s, q)
        for c, names in f.more:
            if names and sh.call(c + names):
                f.st = 1
    except ValueError as e:
        sh.err("find: " + str(e))
        return 1
    return f.st


COMMANDS["find"] = cmd_find
