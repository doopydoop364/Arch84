# cc: C -> a program for the checked machine of Arch84 (crun, native/mpflash/port/arch84_cvm.c). One pass: each statement becomes a
# tree of tuples (kind, type, ...) and then instructions. Types: a letter (c C signed and unsigned char, s S short, i I int, f float, B bool, v void) or
# ("p", to) ("a", of, n) ("F", returns, params, more) ("t", [size, align, {member: (type, at)}, name, order]).
from array import array

OPS = {}
for _i, _n in enumerate("LIT IMM LEA LDL STL LDG STG PUSH PUSHL PUSHI POP ADJ JMP JEZ JNZ CALL CALLA RET ENTER CASE SYS COPY PUSHS LD LDB LDUB LDH LDUH ST STB STH STP NEG NOT LNOT FNEG EXTB EXTUB EXTH EXTUH ITOF UTOF FTOI FTOU BOOL".split()):
    OPS[_n] = _i
ALU = {}
for _i, _n in enumerate("+ - * / % u/ u% & | ^ << >> u>> == != < <= > >= u< u<= u> u>= f+ f- f* f/ f== f!= f< f<= f> f>=".split()):
    ALU[_n] = _i
SIZE = {"c": 1, "C": 1, "B": 1, "s": 2, "S": 2, "i": 4, "I": 4, "f": 4, "v": 1}
LOADS = {"c": "LDB", "C": "LDUB", "B": "LDUB", "s": "LDH", "S": "LDUH"}
STORES = {"c": "STB", "C": "STB", "B": "STB", "s": "STH", "S": "STH"}
EXTS = {"c": "EXTB", "C": "EXTUB", "s": "EXTH", "S": "EXTUH"}
PREC = {}
for _i, _n in enumerate(("||", "&&", "|", "^", "&", "== !=", "< > <= >=", "<< >>", "+ -", "* / %")):
    for _n in _n.split():
        PREC[_n] = _i + 1
CS = ("p", "c")

# what the machine does by itself: number, returns, parameters (s char *, p void *; a dot: any more)
SYS = {}
for _n in """printf 0 i s.|putchar 1 i i|puts 2 i s|sprintf 3 i ss.|snprintf 4 i sIs.|strlen 5 I s|strcmp 6 i ss|strcpy 7 s ss|memcpy 8 p ppI|memmove 8 p ppI|memset 9 p piI
memcmp 10 i ppI|malloc 11 p I|calloc 12 p II|free 13 v p|exit 14 v i|abort 15 v -|rand 16 i -|srand 17 v I|sqrt 18 f f|sin 19 f f|cos 20 f f|tan 21 f f|atan 22 f f
atan2 23 f ff|exp 24 f f|log 25 f f|pow 26 f ff|floor 27 f f|ceil 28 f f|fmod 29 f ff|getchar 30 i -|msleep 31 v i|millis 32 i -|key 33 i -|color 34 v iii|rect 35 v iiii
pixel 36 v ii|line 37 v iiii|text 38 v iis|cls 39 v -|time 40 i p""".replace("\n", "|").split("|"):
    _n = _n.split()
    SYS[_n[0]] = _n[1:]

# the rest is in C itself and comes along when a program uses it: returns, parameters, text
LIB = {
    "abs": ("i", "i", "int abs(int x) { return x < 0 ? -x : x; }"),
    "fabs": ("f", "f", "float fabs(float x) { return x < 0 ? -x : x; }"),
    "round": ("f", "f", "float round(float x) { return x < 0 ? -floor(-x + .5) : floor(x + .5); }"),
    "log10": ("f", "f", "float log10(float x) { return log(x) / 2.302585093; }"),
    "asin": ("f", "f", "float asin(float x) { return atan2(x, sqrt(1 - x * x)); }"),
    "acos": ("f", "f", "float acos(float x) { return atan2(sqrt(1 - x * x), x); }"),
    "isdigit": ("i", "i", "int isdigit(int c) { return c >= '0' && c <= '9'; }"),
    "isupper": ("i", "i", "int isupper(int c) { return c >= 'A' && c <= 'Z'; }"),
    "islower": ("i", "i", "int islower(int c) { return c >= 'a' && c <= 'z'; }"),
    "isalpha": ("i", "i", "int isalpha(int c) { c |= 32; return c >= 'a' && c <= 'z'; }"),
    "isalnum": ("i", "i", "int isalnum(int c) { return isalpha(c) || isdigit(c); }"),
    "isspace": ("i", "i", "int isspace(int c) { return c == 32 || c >= 9 && c <= 13; }"),
    "ispunct": ("i", "i", "int ispunct(int c) { return c > 32 && c < 127 && !isalnum(c); }"),
    "toupper": ("i", "i", "int toupper(int c) { return islower(c) ? c - 32 : c; }"),
    "tolower": ("i", "i", "int tolower(int c) { return isupper(c) ? c + 32 : c; }"),
    "strcat": ("s", "ss", "char *strcat(char *d, char *s) { strcpy(d + strlen(d), s); return d; }"),
    "strncat": ("s", "ssI", "char *strncat(char *d, char *s, unsigned n) { char *p = d + strlen(d); while (n-- && *s) *p++ = *s++; *p = 0; return d; }"),
    "strncpy": ("s", "ssI", "char *strncpy(char *d, char *s, unsigned n) { char *p = d; while (n) { n--; if (!(*p++ = *s)) break; s++; } while (n) { n--; *p++ = 0; } return d; }"),
    "strncmp": ("i", "ssI", "int strncmp(unsigned char *a, unsigned char *b, unsigned n) { for (; n; n--, a++, b++) { if (*a != *b) return *a < *b ? -1 : 1; if (!*a) break; } return 0; }"),
    "strchr": ("s", "si", "char *strchr(char *s, int c) { for (; ; s++) { if (*s == (char)c) return s; if (!*s) return NULL; } }"),
    "strrchr": ("s", "si", "char *strrchr(char *s, int c) { char *r = NULL; for (; ; s++) { if (*s == (char)c) r = s; if (!*s) return r; } }"),
    "strstr": ("s", "ss", "char *strstr(char *s, char *t) { int n = strlen(t); for (; ; s++) { if (!strncmp(s, t, n)) return s; if (!*s) return NULL; } }"),
    "strdup": ("s", "s", "char *strdup(char *s) { char *p = malloc(strlen(s) + 1); return p ? strcpy(p, s) : p; }"),
    "atoi": ("i", "s", "int atoi(char *s) { int n = 0, m = 0; while (isspace(*s)) s++; if (*s == '-' || *s == '+') m = *s++ == '-'; while (isdigit(*s)) n = n * 10 + *s++ - '0'; return m ? -n : n; }"),
    "atof": ("f", "s", """float atof(char *s) { float x = 0, k = 1; int e = 0; while (isspace(*s)) s++; if (*s == '-' || *s == '+') if (*s++ == '-') k = -1;
        for (; isdigit(*s); s++) x = x * 10 + *s - '0'; if (*s == '.') for (s++; isdigit(*s); s++) { x = x * 10 + *s - '0'; e--; }
        if (*s == 'e' || *s == 'E') e += atoi(s + 1); return x * k * pow(10, e); }"""),
    "qsort": ("v", "pIIp", """void qsort(void *base, unsigned n, unsigned w, int (*f)(void *, void *)) { char *b = base, t; unsigned g, i, j, k;
        for (g = n / 2; g; g /= 2) for (i = g; i < n; i++) for (j = i; j >= g && f(b + (j - g) * w, b + j * w) > 0; j -= g)
        for (k = 0; k < w; k++) { t = b[j * w + k]; b[j * w + k] = b[(j - g) * w + k]; b[(j - g) * w + k] = t; } }"""),
    "ungetc_": ("i", "i", "int back_ = -1; int ungetc_(int c) { return back_ = c; } int get_() { int c = back_; if (c < 0) return getchar(); back_ = -1; return c; }"),
    "gets_": ("s", "sI", "char *gets_(char *s, unsigned n) { char *p = s; int c = -1; while (n > 1 && (c = getchar()) >= 0) { *p++ = c; n--; if (c == 10) break; } if (p == s) return NULL; *p = 0; return s; }"),
    "scanf": ("i", "s.", """extern int get_(); int scanf(char *f, ...) { va_list ap; int got = 0, c, w, m; char b[40], *s; va_start(ap, f);
        for (; *f; f++) {
            if (isspace(*f)) { while (isspace(c = get_())); ungetc_(c); continue; }
            if (*f != '%') { if ((c = get_()) != *f) { ungetc_(c); return got; } continue; }
            for (f++, w = 0; isdigit(*f); f++) w = w * 10 + *f - '0';
            while (*f == 'l' || *f == 'h') f++;
            if (*f == 'c') { if ((c = get_()) < 0) return got ? got : -1; *va_arg(ap, char *) = c; got++; continue; }
            while (isspace(c = get_()));
            if (c < 0) return got ? got : -1;
            if (*f == 's') { s = va_arg(ap, char *); if (!w) w = 1 << 30; for (; c >= 0 && !isspace(c) && w; w--) { *s++ = c; c = get_(); } *s = 0; ungetc_(c); got++; continue; }
            for (s = b, m = *f != 'd' && *f != 'u'; s < b + 39 && (isdigit(c) || (c == '-' || c == '+') && (s == b || m && (s[-1] | 32) == 'e') || m && (c == '.' || (c | 32) == 'e')); c = get_()) *s++ = c;
            *s = 0; ungetc_(c); if (s == b || s == b + 1 && !isdigit(*b)) return got;
            if (m) *va_arg(ap, float *) = atof(b); else *va_arg(ap, int *) = atoi(b);
            got++;
        } return got; }"""),
}
NAMED = {"NULL": "((void*)0)", "EOF": "(-1)", "RAND_MAX": "32767", "INT_MAX": "2147483647", "INT_MIN": "(-2147483647-1)", "UINT_MAX": "4294967295u", "CHAR_BIT": "8", "CHAR_MAX": "127",
         "CHAR_MIN": "(-128)", "SHRT_MAX": "32767", "SHRT_MIN": "(-32768)", "true": "1", "false": "0", "M_PI": "3.14159265358979f", "EXIT_SUCCESS": "0", "EXIT_FAILURE": "1", "stdin": "0",
         "KEY_LEFT": "24", "KEY_UP": "25", "KEY_RIGHT": "26", "KEY_DOWN": "34", "KEY_ENTER": "105", "KEY_CLEAR": "45"}


class CError(Exception):
    pass


def bad(msg):
    raise CError(msg)


# ---- the text into words. A word: a str, ("n", type, value), ("s", bytes) or ("e", macro that ends here)
def escape(s, i):
    # after a backslash -> (value, next place)
    c = s[i]
    k = "abfnrtv".find(c)
    if k >= 0:
        return (7, 8, 12, 10, 13, 9, 11)[k], i + 1
    if c in "01234567":
        j = i
        while j < i + 3 and s[j] in "01234567":
            j += 1
        return int(s[i:j], 8) & 255, j
    if c == "x":
        j = i + 1
        while s[j].lower() in "0123456789abcdef":
            j += 1
        return int(s[i + 1:j], 16) & 255, j
    return ord(c), i + 1


def quoted(s, i, q):
    b = bytearray()
    while s[i] != q:
        if s[i] == "\n":
            bad("missing terminating " + q + " character")
        if s[i] == "\\":
            c, i = escape(s, i + 1)
            b.append(c)
        else:
            b += s[i].encode()
            i += 1
    return b, i + 1


def numeral(s, i):
    j = i
    low = s.lower()
    if low[i:i + 2] == "0x":
        j = i + 2
        while low[j] in "0123456789abcdef":
            j += 1
        v = int(low[i + 2:j], 16) if j > i + 2 else bad("invalid number")
        t = "i" if v < 1 << 31 else "I"
    else:
        while "0" <= low[j] <= "9" or low[j] == "." or low[j] in "+-" and low[j - 1] == "e" or low[j] == "e":
            j += 1
        w = low[i:j]
        if "." in w or "e" in w:
            if low[j] in "fl":
                j += 1
            try:
                return ("n", "f", single(float(w))), j
            except ValueError:
                bad("invalid number " + w)
        if w[0] == "0" and ("8" in w or "9" in w):
            bad("invalid digit in the octal number " + w)
        v = int(w, 8) if w[0] == "0" else int(w)
        t = "i"
        if v >= 1 << 31:
            t = "I"
    while low[j] in "ul":
        if low[j] == "u":
            t = "I"
        j += 1
    if low[j].isalpha() or low[j] == "_" or v >> 32:
        bad("invalid or too large number")
    return ("n", t, wrap(t, v)), j


def single(x):
    try:
        return array("f", [x])[0]
    except OverflowError:
        return x * 1e300 * 1e300


comment = False


def lex(s):
    # one line -> its words
    global comment
    out = []
    i = 0
    s += "\n\n\n"
    while True:
        if comment:
            i = s.find("*/", i)
            if i < 0:
                return out
            comment = False
            i += 2
        c = s[i]
        if c == "\n":
            return out
        if c.isalpha() or c == "_":
            j = i + 1
            while s[j].isalpha() or s[j].isdigit() or s[j] == "_":
                j += 1
            out.append(s[i:j])
            i = j
        elif c in " \t\r":
            i += 1
        elif c.isdigit() or c == "." and s[i + 1].isdigit():
            t, i = numeral(s, i)
            out.append(t)
        elif c == '"':
            b, i = quoted(s, i + 1, c)
            out.append(("s", b))
        elif c == "'":
            b, i = quoted(s, i + 1, c)
            if len(b) != 1:
                bad("a character in ' ' must be one byte")
            out.append(("n", "i", b[0] - (b[0] >> 7 << 8)))
        else:
            c = s[i:i + 2]
            if c == "//":
                return out
            if c == "/*":
                comment = True
                i += 2
                continue
            if s[i:i + 3] in ("<<=", ">>=", "..."):
                c = s[i:i + 3]
            elif c not in ("==", "!=", "<=", ">=", "&&", "||", "<<", ">>", "++", "--", "->", "+=", "-=", "*=", "/=", "%=", "&=", "|=", "^="):
                c = s[i]
                if c not in "+-*/%=<>!~&|^?:;,.()[]{}#":
                    bad("stray '" + c + "' in program")
            out.append(c)
            i += len(c)


source = None           # gives the lines
lineno = 0
infile = True           # (False: a text of LIB)
ahead = []              # words to come, the next one last
macros = {}             # name: (parameters or None, words)
active = []             # macros that are being replaced
ifs = []                # for each #if: 1 on, 0 off, 2 off for good
tok = None
folding = False         # in a #if: unknown names are 0


def directive(s):
    global folding
    p = s[1:].strip().split(None, 1)
    if not p:
        return
    w = p[0]
    rest = p[1] if len(p) > 1 else ""
    on = 0 not in ifs and 2 not in ifs
    if w in ("ifdef", "ifndef", "if"):
        v = on and (cond_line(rest) if w == "if" else ((rest.split() or [""])[0] in macros) == (w == "ifdef"))
        ifs.append(1 if v else 0 if on else 2)
    elif w in ("else", "elif"):
        if not ifs:
            bad("#" + w + " without #if")
        k = ifs.pop()
        on = 0 not in ifs and 2 not in ifs
        ifs.append(2 if k else 1 if w == "else" or on and cond_line(rest) else 0)
    elif w == "endif":
        if not ifs:
            bad("#endif without #if")
        ifs.pop()
    elif not on:
        pass
    elif w == "define":
        i = 0
        while i < len(rest) and (rest[i].isalpha() or rest[i].isdigit() or rest[i] == "_"):
            i += 1
        names = None
        name = rest[:i]
        if rest[i:i + 1] == "(":
            j = rest.find(")")
            names = [x.strip() for x in rest[i + 1:j].split(",")]
            i = j + 1
        macros[name] = (names, lex(rest[i:]))
    elif w == "undef":
        macros.pop(rest.strip(), None)
    elif w == "error":
        bad("#error " + rest)
    elif w == "include":
        if rest[:1] != "<":
            bad("only #include <...> works here: put everything into one file")
    elif w != "pragma":
        bad("invalid preprocessing directive #" + w)


def cond_line(s):
    global folding, tok
    w = lex(s)
    i = 0
    while i < len(w):
        if w[i] == "defined":
            k = 2 if w[i + 1:i + 2] == ["("] else 1
            w[i:i + 2 * k] = [("n", "i", int(w[i + k] in macros))]
        i += 1
    w.append("\n")
    w.reverse()
    ahead.extend(w)
    folding = True
    advance()
    v = constant()
    folding = False
    if tok != "\n":
        bad("wrong #if")
    return v


def one():
    # the next line, or None (MicroPython 1.13: next() takes no second value)
    for ln in source:
        return ln


def raw():
    global lineno
    while not ahead:
        ln = one()
        if ln is None:
            return None
        lineno += infile
        while ln[-1:] == "\\":
            ln = ln[:-1] + (one() or "")
            lineno += infile
        if not comment and ln.lstrip()[:1] == "#":
            directive(ln.strip())
        elif ifs and (0 in ifs or 2 in ifs):
            pass
        else:
            ahead.extend(lex(ln))
            ahead.reverse()
    return ahead.pop()


def advance():
    # tok: the next word, macros replaced
    global tok
    while True:
        t = raw()
        if isinstance(t, tuple):
            if t[0] == "e":
                active.remove(t[1])
                continue
        elif t in macros and t not in active:
            names, words = macros[t]
            if names is not None:
                k = raw()
                if k != "(":
                    ahead.append(k)
                    tok = t
                    return
                words = arguments(t, names, words)
            active.append(t)
            ahead.append(("e", t))
            ahead.extend(reversed(words))
            continue
        elif t in NAMED:
            ahead.extend(reversed(lex(NAMED[t])))
            continue
        tok = t
        return


def arguments(name, names, words):
    args = [[]]
    deep = 0
    while True:
        advance()
        if tok is None:
            bad("unterminated argument list invoking macro " + name)
        if tok == ")" and not deep:
            break
        if tok == "," and not deep:
            args.append([])
            continue
        deep += (tok in ("(", "[", "{")) - (tok in (")", "]", "}")) if isinstance(tok, str) else 0
        args[-1].append(tok)
    if names != [""] and len(args) != len(names):
        bad("macro " + name + " wants " + str(len(names)) + " arguments")
    out = []
    for w in words:
        if isinstance(w, str) and w in names:
            out.extend(args[names.index(w)])
        else:
            out.append(w)
    return out


def shown(t):
    return "end of file" if t is None else "'" + t + "'" if isinstance(t, str) else "a string" if t[0] == "s" else "a number"


def accept(w):
    if tok == w:
        advance()
        return True
    return False


def expect(w):
    if tok != w:
        bad("expected '" + w + "' before " + shown(tok))
    advance()


def ident():
    t = tok
    if not isinstance(t, str) or not (t[0].isalpha() or t[0] == "_"):
        bad("expected a name before " + shown(t))
    advance()
    return t


# ---- instructions
code = array("I")
data = []               # (address, bytes) of what does not begin as zeros
top = 256               # where the next variable of the whole program goes
funcs = []              # [name, where it begins or None]
deep = most = 0         # what this function has pushed just now, and at most
frame = room = 0        # the bytes of its variables now, and at most
here = -1               # the last place that something jumps to
PUSHED = {"PUSH": 4, "PUSHL": 4, "PUSHI": 4, "POP": -4, "ST": -4, "STB": -4, "STH": -4, "COPY": -4, "STP": -8}


def word(op, n=0):
    if not -0x800000 <= n < 0x800000:
        bad("the program is too large")
    code.append(op | (n & 0xFFFFFF) << 8)


def push(n):
    global deep, most
    deep += n
    if deep > most:
        most = deep


def emit(name, n=0):
    op = OPS[name]
    if name == "LDL" and here != len(code) and code[-1] == (OPS["STL"] | (n & 0xFFFFFF) << 8):
        return                          # it is still in a
    word(op, n)
    k = PUSHED.get(name)
    if k:
        push(k)


def number(v):
    if -0x800000 <= v < 0x800000:
        emit("IMM", v)
    else:
        emit("LIT")
        code.append(v & 0xFFFFFFFF)


def label():
    return [None, []]


def jump(name, lab):
    if lab[0] is None:
        lab[1].append(len(code))
    emit(name, lab[0] or 0)


def place(lab):
    global here
    lab[0] = here = len(code)
    for i in lab[1]:
        code[i] = code[i] & 255 | here << 8


# ---- types
def size(t):
    k = t[0]
    if k == "p":
        return 4
    if k == "a":
        if t[2] is None:
            bad("an array without a size")
        return size(t[1]) * t[2]
    if k == "t":
        if t[1][0] is None:
            bad("struct " + t[1][3] + " is not defined")
        return t[1][0]
    if k == "F":
        bad("a function has no size")
    return SIZE[k]


def align(t):
    k = t[0]
    return align(t[1]) if k == "a" else t[1][1] if k == "t" else size(t)


def isint(t):
    return t[0] in "cCsSiIB"


def isnum(t):
    return t[0] in "cCsSiIBf"


def wrap(t, v):
    n = SIZE.get(t[0], 4) * 8
    v &= (1 << n) - 1
    return v - (1 << n) if t[0] in "csi" and v >> n - 1 else v


def same(a, b):
    if a is b or a == b or isinstance(a, str) and isinstance(b, str) and a.lower() == b.lower():
        return True                     # (char * and unsigned char * go together)
    return a[0] == b[0] and (a[0] == "p" and (same(a[1], b[1]) or "v" in (a[1], b[1])) or a[0] == "F")


# ---- trees
def lvalue(e):
    if e[0] not in "lg*":
        bad("lvalue required")
    return e


def value(e):
    # as it is used in an expression: an array is the address of its first element
    t = e[1]
    if t[0] == "a":
        return ("n", ("p", t[1]), e[2]) if e[0] == "g" else ("ad", ("p", t[1]), e)
    if t[0] == "F" and e[0] in ("fn", "*"):
        return ("fn", ("p", t), e[2]) if e[0] == "fn" else e[2]
    if e[0] == "sys":
        bad("this function can only be called")
    return e


def address(e):
    if e[0] == "fn":
        return ("fn", ("p", e[1]), e[2])
    lvalue(e)
    p = ("p", e[1])
    if e[0] == "g":
        return ("n", p, e[2])
    return retyped(e[2], p) if e[0] == "*" and not e[3] else ("ad", p, e)


def retyped(e, t):
    if e[0] in "lg*" and size(e[1]) != 4:
        return ("c", t, e, ())
    return (e[0], t) + e[2:]


def cast(e, t, explicit=False):
    e = value(e)
    f = e[1]
    k = t[0]
    if f is t or f == t:
        return e
    if k == "v":
        return ("c", t, e, ())
    if f[0] == "t" or k == "t":
        if f[0] == k and f[1] is t[1]:
            return e
        bad("incompatible types")
    if f[0] == "v":
        bad("void value not ignored as it ought to be")
    if (f[0] == "p" and k == "f") or (f[0] == "f" and k == "p"):
        bad("incompatible types")
    if not explicit:
        if f[0] == "p" and k == "p" and not same(f, t):
            bad("incompatible pointer types (a cast says that you mean it)")
        if (f[0] == "p") != (k == "p") and k != "B" and not (k == "p" and e[0] == "n" and e[2] == 0):
            bad("a pointer and a number mixed without a cast")
    if e[0] == "n":
        v = e[2]
        if k == "f":
            return ("n", t, single(float(v)))
        if k == "B":
            return ("n", t, int(v != 0))
        if f[0] == "f":
            v = int(v) if -4e9 < v < 5e9 else 0
        return ("n", t, wrap(t, v))
    if k == "B":
        return ("c", t, e, ("BOOL",)) if f[0] == "f" else ("b", t, ALU["!="], e, ("n", "i", 0))
    if k == "f":
        return ("c", t, e, ("UTOF" if f[0] in "Ip" else "ITOF",))
    if f[0] == "f":
        return ("c", t, e, ("FTOU",) if k == "I" else ("FTOI",) + ((EXTS[k],) if k in EXTS else ()))
    if k in EXTS and not (size(f) < size(t) and (f[0] in "CB" or k == "s")):
        return ("c", t, e, (EXTS[k],))
    return retyped(e, t)


def promoted(e):
    e = value(e)
    return cast(e, "i") if e[1][0] in "cCsSB" else e


def cond(e):
    e = value(e)
    if e[1][0] in "tv":
        bad("used a struct or void value where a number is required")
    return binary("!=", e, ("n", "f", 0.0)) if e[1] == "f" else e


def fold(op, t, a, b):
    # numbers known now
    if op in ("/", "%"):
        if t == "f":
            return single(a / b) if b else None
        if not b:
            return None
        q = abs(a) // abs(b)
        q = q if (a < 0) == (b < 0) else -q
        return wrap(t, q if op == "/" else a - q * b)
    if op == "+":
        a += b
    elif op == "-":
        a -= b
    elif op == "*":
        a *= b
    elif op == "&":
        a &= b
    elif op == "|":
        a |= b
    elif op == "^":
        a ^= b
    elif op == "<<":
        a <<= b & 31
    elif op == ">>":
        a >>= b & 31
    else:
        return int(a == b if op == "==" else a != b if op == "!=" else a < b if op == "<" else a <= b if op == "<=" else a > b if op == ">" else a >= b)
    return single(a) if t == "f" else wrap(t, a)


def scaled(e, n):
    e = cast(e, "i", True) if e[1] != "I" else e
    return binary("*", e, ("n", "i", n)) if n != 1 else e


def binary(op, x, y):
    x = promoted(x)
    y = promoted(y)
    a = x[1]
    b = y[1]
    test = op in ("==", "!=", "<", ">", "<=", ">=")
    if a[0] in "tv" or b[0] in "tv":
        bad("invalid operands to " + op)
    if a[0] == "p" or b[0] == "p":
        if test:
            if a[0] != b[0] and not ("n", 0) in ((x[0], x[2]), (y[0], y[2])):
                bad("comparison between pointer and integer")
            t = "I"
        elif op == "-" and a[0] == b[0]:
            n = size(a[1])
            d = binary("-", retyped(x, "i"), retyped(y, "i"))
            return binary("/", d, ("n", "i", n)) if n != 1 else d
        elif op == "+" and b[0] == "p" and isint(a):
            return binary(op, y, x)
        elif op in "+-" and isint(b):
            y = scaled(y, size(a[1]))
            if y[0] == "n" and x[0] == "ad" and x[2][0] == "l":        # inside of a variable of this function
                return ("ad", a, ("l", x[2][1], x[2][2] + (y[2] if op == "+" else -y[2])))
            t = a
        else:
            bad("invalid operands to " + op)
        x = retyped(x, "I")
        y = retyped(y, "I")
        calc = "I"
    else:
        if op in ("<<", ">>"):
            t = a
            if "f" in (a, b):
                bad("invalid operands to " + op)
        else:
            t = "f" if "f" in (a, b) else "I" if "I" in (a, b) else "i"
            x = cast(x, t)
            y = cast(y, t)
        calc = t
        if calc == "f" and op in ("%", "&", "|", "^"):
            bad("invalid operands to " + op)
    if test:
        t = "i"
    if x[0] == "n" and y[0] == "n":
        v = fold(op, calc, x[2], y[2])
        if v is not None:
            return ("n", t, v)
    if x[0] == "n" and op in ("+", "*", "&", "|", "^"):
        x, y = y, x
    if y[0] == "n" and calc != "f":
        if op == "+" and x[0] == "b" and x[2] == ALU["+"] and x[4][0] == "n":        # (a + 1) + 2
            y = ("n", calc, wrap(calc, y[2] + x[4][2]))
            x = x[3]
        if y[2] == 0 and op in ("+", "-", "|", "^", "<<", ">>"):
            return retyped(x, t)
        if calc == "I" and op in ("*", "/", "%") and y[2] and not y[2] & y[2] - 1:
            k = 0
            while y[2] >> k + 1:
                k += 1
            op, y = {"*": ("<<", k), "/": (">>", k), "%": ("&", y[2] - 1)}[op]
            y = ("n", "I", y)
    name = "f" + op if calc == "f" else "u" + op if calc == "I" and op in ("/", "%", ">>", "<", "<=", ">", ">=") else op
    return ("b", t, ALU[name], x, y)


def assign_op(lv, op, x, post=False):
    # x op= y, ++ and --: ("A", type) is the value that is in a already
    lvalue(lv)
    new = cast(binary(op, ("A", lv[1]), x), lv[1])
    if post:
        t = lv[1]
        if size(t) == 4:
            return ("post", t, lv, new)
        return cast(binary("+", ("o", t, lv, new), ("n", "i", 1 if op == "-" else -1)), t)
    return ("o", lv[1], lv, new)


# ---- expressions
scopes = [{}]
strings = {}


def lookup(name):
    for s in reversed(scopes):
        if name in s:
            return s[name]
    return None


def letters(s):
    return [] if s == "-" else [CS if c == "s" else ("p", "v") if c == "p" else c for c in s if c != "."]


def outside(name):
    # a function that the program did not make itself
    k = name[:-1] if name[-1:] == "f" and name not in SYS and name not in LIB else name
    d = SYS.get(k)
    if d:
        return ("sys", ("F", letters(d[1])[0], letters(d[2]), "." in d[2]), int(d[0]))
    d = LIB.get(k)
    if d:
        f = ("fn", ("F", letters(d[0])[0], letters(d[1]), "." in d[1]), func(k))
        scopes[0][name] = f
        return f
    return None


def func(name):
    for i in range(len(funcs)):
        if funcs[i][0] == name:
            return i
    funcs.append([name, None])
    return len(funcs) - 1


def new_data(b, a=1):
    global top
    top = (top + a - 1) & -a
    data.append((top, b))
    top += len(b)
    return top - len(b)


def string():
    b = bytearray()
    while isinstance(tok, tuple) and tok[0] == "s":
        b += tok[1]
        advance()
    b.append(0)
    return bytes(b)


def primary():
    t = tok
    if isinstance(t, tuple):
        if t[0] == "s":
            b = string()
            if b not in strings:
                strings[b] = new_data(b)
            return ("g", ("a", "c", len(b)), strings[b])
        advance()
        return t
    if accept("("):
        e = expression()
        expect(")")
        return e
    if t is None or not (t[0].isalpha() or t[0] == "_"):
        bad("expected expression before " + shown(t))
    name = ident()
    if folding:
        return ("n", "i", 0)
    e = lookup(name)
    if e is None and tok == "(":
        if name == "fgets":
            advance()
            a = assignment()
            expect(",")
            b = assignment()
            expect(",")
            assignment()
            expect(")")
            return call(outside("gets_"), [a, b])
        if name in ("va_start", "va_arg", "va_end"):
            advance()
            if name == "va_end":
                e = assignment()
                expect(")")
                return e
            ap = assignment()
            expect(",")
            if name == "va_arg":
                t = typename()
                e = ("*", t, assign_op(ap, "+", ("n", "i", (size(t) + 3) & -4), True), 0)
                e = ("*", t, cast(e[2], ("p", t), True), 0)
            else:
                e = assignment()
                e = ("=", CS, ap, cast(binary("+", cast(address(e), CS, True), ("n", "i", (size(e[1]) + 3) & -4)), CS))
            expect(")")
            return e
        e = outside(name)
    if e is None:
        bad("'" + name + "' undeclared")
    if e[0] == "T":
        bad("unexpected type '" + name + "'")
    return e


def call(f, args):
    if f[0] not in ("fn", "sys"):
        f = value(f)
    t = f[1]
    if t[0] == "p":
        t = t[1]
    if t[0] != "F":
        bad("called object is not a function")
    want = t[2]
    if want is not None:
        if len(args) < len(want) or len(args) > len(want) and not t[3]:
            bad("too " + ("few" if len(args) < len(want) else "many") + " arguments to function")
        for i in range(len(want)):
            args[i] = cast(args[i], want[i])
    for i in range(len(want or ()), len(args)):
        args[i] = promoted(args[i])
    return ("call", t[1], f, args)


def member(e, name):
    t = e[1]
    if t[0] != "t":
        bad("request for member '" + name + "' in something not a structure or union")
    size(t)
    m = t[1][2].get(name)
    if m is None:
        bad("'struct " + t[1][3] + "' has no member named '" + name + "'")
    if e[0] == "*":
        return ("*", m[0], e[2], e[3] + m[1])
    if e[0] not in "lg":                # (a struct value: its address)
        return ("*", m[0], retyped(e, ("p", t)), m[1])
    return (e[0], m[0], e[2] + m[1])


def pointed(e):
    e = value(e)
    t = e[1]
    if t[0] != "p":
        bad("invalid type argument of unary '*'")
    if t[1] == "v":
        bad("dereferencing 'void *' pointer")
    if e[0] == "n":
        return ("g", t[1], e[2]) if 256 <= e[2] < 0x700000 else ("*", t[1], e, 0)
    if e[0] == "ad" and e[2][0] == "l":
        return ("l", t[1], e[2][2])
    if e[0] == "b" and e[2] == ALU["+"] and e[4][0] == "n" and -0x700000 < wrap("i", e[4][2]) < 0x700000:
        return ("*", t[1], e[3], wrap("i", e[4][2]))
    return ("*", t[1], e, 0)


def postfix(e):
    while True:
        if accept("["):
            e = pointed(binary("+", e, expression()))
            expect("]")
        elif accept("("):
            args = []
            while tok != ")":
                args.append(value(assignment()))
                if not accept(","):
                    break
            expect(")")
            e = call(e, args)
        elif accept("."):
            e = member(e, ident())
        elif accept("->"):
            e = member(pointed(e), ident())
        elif accept("++"):
            e = assign_op(e, "+", ("n", "i", 1), True)
        elif accept("--"):
            e = assign_op(e, "-", ("n", "i", 1), True)
        else:
            return e




def unary():
    t = tok
    if t == "(":
        advance()
        if is_type():
            t = typename()
            expect(")")
            if tok == "{":
                bad("compound literals do not work here")
            return cast(unary(), t, True)
        e = expression()
        expect(")")
        return postfix(e)
    if not isinstance(t, str) or t not in ("-", "+", "!", "~", "*", "&", "++", "--", "sizeof"):
        return postfix(primary())
    advance()
    if t == "sizeof":
        if tok == "(":
            advance()
            if is_type():
                t = typename()
                expect(")")
                return ("n", "I", size(t))
            e = expression()
            expect(")")
            e = postfix(e)
        else:
            e = unary()
        return ("n", "I", size(e[1]))
    e = unary()
    if t == "*":
        return e if e[1][0] == "F" else pointed(e)
    if t == "&":
        return address(e)
    if t in ("++", "--"):
        return assign_op(e, t[0], ("n", "i", 1))
    if t == "!":
        e = cond(e)
        return ("n", "i", int(not e[2])) if e[0] == "n" else ("u", "i", "LNOT", e)
    e = promoted(e)
    if not isnum(e[1]) or t == "~" and e[1] == "f":
        bad("wrong type argument to unary " + t)
    if t == "+":
        return e
    if e[0] == "n":
        return ("n", e[1], -e[2] if e[1] == "f" else wrap(e[1], -e[2] if t == "-" else ~e[2]))
    return ("u", e[1], "NOT" if t == "~" else "FNEG" if e[1] == "f" else "NEG", e)


def operators(least):
    x = unary()
    while isinstance(tok, str) and PREC.get(tok, 0) >= least:
        op = tok
        advance()
        y = operators(PREC[op] + 1)
        if op in ("&&", "||"):
            x = cond(x)
            y = cond(y)
            if x[0] == "n" and (y[0] == "n" or (x[2] == 0) == (op == "&&")):
                x = ("n", "i", int(bool(x[2] and y[2]) if op == "&&" else bool(x[2] or y[2])))
            else:
                x = (op, "i", x, y)
        else:
            x = binary(op, x, y)
    return x


def assignment():
    x = operators(1)
    if accept("?"):
        c = cond(x)
        a = value(expression())
        expect(":")
        b = value(assignment())
        t = a[1]
        if isnum(t) and isnum(b[1]):
            t = "f" if "f" in (t, b[1]) else "I" if "I" in (t, b[1]) else "i"
        elif t[0] != "p" and b[1][0] == "p" or b[1][0] == "p" and a[0] == "n" and a[2] == 0:
            t = b[1]
        if t != "v":
            a = cast(a, t)
            b = cast(b, t)
        if c[0] == "n":
            return a if c[2] else b
        return ("?", t, c, a, b)
    if tok == "=":
        advance()
        lvalue(x)
        if x[1][0] == "a":
            bad("assignment to an array")
        return ("=", x[1], x, cast(assignment(), x[1]))
    if isinstance(tok, str) and len(tok) > 1 and tok[-1] == "=" and tok[:-1] in PREC and tok not in ("==", "!=", "<=", ">="):
        op = tok[:-1]
        advance()
        return assign_op(x, op, assignment())
    return x


def expression():
    e = assignment()
    while accept(","):
        y = value(assignment())
        e = (",", y[1], e, y)
    return e


def constant():
    e = value(operators(1) if folding else assignment())
    if e[0] != "n" or not isint(e[1]):
        bad("the value must be a constant integer")
    return e[2]


# ---- trees into instructions: the value ends up in a
def quick(e):
    # a variable that one instruction reads
    return e[0] in "lg" and size(e[1]) == 4 and e[1][0] != "t"


def gen_address(e):
    if e[0] == "l":
        emit("LEA", e[2])
    elif e[0] == "g":
        number(e[2])
    else:
        gen(e[2])
        if e[3]:
            word(128 + ALU["+"], e[3])


def gen_push(e):
    if e[1][0] == "t":
        gen(e)
        n = size(e[1])
        word(OPS["PUSHS"], n)
        push((n + 3) & -4)
    elif e[0] == "n" and e[1] != "f" and -0x800000 <= e[2] < 0x800000:
        emit("PUSHI", e[2])
    elif e[0] == "l" and quick(e):
        emit("PUSHL", e[2])
    else:
        gen(e)
        emit("PUSH")


def gen_store(lv, x):
    if quick(lv):
        gen(x)
        emit("STL" if lv[0] == "l" else "STG", lv[2])
    elif lv[0] == "*" and lv[1][0] != "t":
        gen_push(lv[2])
        gen(x)
        emit(STORES.get(lv[1][0], "ST"), lv[3])
    else:
        gen_address(lv)
        emit("PUSH")
        gen(x)
        if lv[1][0] == "t":
            emit("COPY", size(lv[1]))
        else:
            emit(STORES.get(lv[1][0], "ST"))


def gen_alu(op, y):
    if y[0] == "n" and y[1] != "f" and -0x800000 <= wrap("i", y[2]) < 0x800000:
        word(128 + op, wrap("i", y[2]))
        return True
    if y[0] == "l" and quick(y):
        word(192 + op, y[2])
        return True
    return False


def gen(e):
    k = e[0]
    if k == "n":
        number(array("I", bytes(array("f", [e[2]])))[0] if e[1] == "f" else wrap("i", e[2]))
    elif k == "A":
        pass
    elif k in "lg*":
        t = e[1][0]
        if t == "t" or t == "a":
            gen_address(e)
        elif quick(e):
            emit("LDL" if k == "l" else "LDG", e[2])
        elif k == "*":
            gen(e[2])
            emit(LOADS.get(t, "LD"), e[3])
        else:
            gen_address(e)
            emit(LOADS[t])
    elif k == "b":
        gen(e[3])
        if not gen_alu(e[2], e[4]):
            emit("PUSH")
            gen(e[4])
            word(64 + e[2])
            push(-4)
    elif k == "c":
        gen(e[2])
        for op in e[3]:
            emit(op)
    elif k == "u":
        gen(e[3])
        emit(e[2])
    elif k == "ad":
        gen_address(e[2])
    elif k == "fn":
        number(0x7F000000 + e[2])
    elif k == "=":
        gen_store(e[2], e[3])
    elif k == "call":
        gen_call(e)
    elif k == "o" or k == "post":
        gen_change(e[2], e[3], k == "post")
    elif k == ",":
        effect(e[2])
        gen(e[3])
    elif k == "?":
        no = label()
        end = label()
        branch(e[2], no, False)
        gen(e[3])
        jump("JMP", end)
        place(no)
        gen(e[4])
        place(end)
    elif k in ("&&", "||"):
        end = label()
        out = label()
        branch(e, out, False)
        emit("IMM", 1)
        jump("JMP", end)
        place(out)
        emit("IMM", 0)
        place(end)
    else:
        bad("internal: " + k)


def gen_change(lv, new, post):
    if quick(lv):
        gen(lv)
        if post:
            emit("PUSH")
        gen(new)
        emit("STL" if lv[0] == "l" else "STG", lv[2])
        if post:
            emit("POP")
        return
    gen_address(lv)
    emit("PUSH")
    t = lv[1][0]
    emit(LOADS.get(t, "LD"))
    if post:
        emit("PUSH")
    gen(new)
    emit("STP" if post else STORES.get(t, "ST"))


def gen_call(e):
    n = deep
    for a in reversed(e[3]):
        gen_push(a)
    f = e[2]
    if f[0] in ("fn", "sys"):
        emit("SYS" if f[0] == "sys" else "CALL", f[2])
    else:
        gen(f)
        emit("CALLA")
    n = deep - n
    if n:
        emit("ADJ", n)
        push(-n)


def effect(e):
    # only what it does counts, not its value
    while e[0] == "c" or e[0] == "b" and e[4][0] == "n":
        e = e[2] if e[0] == "c" else e[3]
    if e[0] == "post":
        e = ("o",) + e[1:]
    if e[0] == ",":
        effect(e[2])
        effect(e[3])
    elif e[0] not in "nlg":
        gen(e)


def branch(e, lab, when):
    # go to lab when e is true (when: True) or false
    k = e[0]
    if k == "n":
        if bool(e[2]) == when:
            jump("JMP", lab)
    elif k == "u" and e[2] == "LNOT":
        branch(e[3], lab, not when)
    elif k in ("&&", "||"):
        if (k == "||") == when:
            branch(e[2], lab, when)
            branch(e[3], lab, when)
        else:
            skip = label()
            branch(e[2], skip, not when)
            branch(e[3], lab, when)
            place(skip)
    else:
        gen(e)
        jump("JNZ" if when else "JEZ", lab)


# ---- declarations
WORDS = ("void", "char", "short", "int", "long", "float", "double", "signed", "unsigned", "struct", "union", "enum", "const", "volatile", "static", "extern", "register", "auto", "inline",
         "typedef", "_Bool", "bool", "restrict", "size_t", "va_list", "uint8_t", "int8_t", "uint16_t", "int16_t", "uint32_t", "int32_t")
SHORT = {"size_t": "I", "va_list": CS, "uint8_t": "C", "int8_t": "c", "uint16_t": "S", "int16_t": "s", "uint32_t": "I", "int32_t": "i", "_Bool": "B", "bool": "B", "float": "f", "double": "f",
         "void": "v"}


def is_type():
    if not isinstance(tok, str):
        return False
    e = lookup(tok) if tok[0].isalpha() or tok[0] == "_" else None
    return e[0] == "T" if e else tok in WORDS


def specifiers():
    # -> (typedef, static or extern; the type)
    store = ""
    t = None
    seen = []
    while is_type():
        w = tok
        if w in ("typedef", "static", "extern"):
            store = w
            advance()
        elif w in ("const", "volatile", "register", "auto", "inline", "restrict"):
            advance()
        elif w in ("struct", "union"):
            advance()
            t = structure(w)
        elif w == "enum":
            advance()
            t = enumeration()
        elif w in ("char", "short", "int", "long", "signed", "unsigned"):
            seen.append(w)
            advance()
        elif t is not None or seen:
            break
        else:
            e = lookup(w)
            t = e[1] if e else SHORT[w]
            advance()
    if seen:
        if seen.count("long") > 1:
            bad("'long long' does not work here: int has 32 bits")
        if t == "f":
            seen = []
        else:
            t = "c" if "char" in seen else "s" if "short" in seen else "i"
            if "unsigned" in seen:
                t = t.upper()
    if t is None:
        bad("expected a type before " + shown(tok))
    return store, t


def structure(word):
    name = ident() if tok != "{" else ""
    key = "struct " + name
    e = (scopes[-1].get(key) if tok in ("{", ";") else lookup(key)) if name else None
    if e is None:
        e = ("t", [None, 1, {}, name, []])
        if name:
            scopes[-1][key] = e
    if not accept("{"):
        return e
    info = e[1]
    if info[0] is not None:
        bad("redefinition of 'struct " + name + "'")
    at = end = 0
    while not accept("}"):
        base = specifiers()[1]
        while True:
            if tok == ";" and base[0] == "t":       # without a name: its members are ours
                n, t = "", base
            else:
                n, t = declarator(base)
            if tok == ":":
                bad("bit-fields do not work here")
            a = align(t)
            if word == "union":
                at = 0
            at = (at + a - 1) & -a
            info[1] = max(info[1], a)
            if n:
                if n in info[2]:
                    bad("duplicate member '" + n + "'")
                info[2][n] = (t, at)
                info[4].append(n)
            else:
                for n in t[1][4]:
                    info[2][n] = (t[1][2][n][0], at + t[1][2][n][1])
                    info[4].append(n)
            at += size(t)
            end = max(end, at)
            if not accept(","):
                break
        expect(";")
    info[0] = (end + info[1] - 1) & -info[1]
    if word == "union":
        info[4] = info[4][:1]
    return e


def enumeration():
    if tok != "{":
        ident()
    if accept("{"):
        v = 0
        while tok != "}":
            n = ident()
            if accept("="):
                v = constant()
            scopes[-1][n] = ("n", "i", v)
            v += 1
            if not accept(","):
                break
        expect("}")
    return "i"


names = []              # of the parameters of the function read last


def declarator(t, need=True):
    # -> (name, type)
    global names
    while accept("*"):
        t = ("p", t)
        while tok in ("const", "volatile", "restrict"):
            advance()
    if tok == "(" and (need or ahead and ahead[-1] == "*"):
        advance()
        name, inner = declarator("?", need)
        expect(")")
        mine = names
        t = suffix(t)
        names = mine if inner != "?" else names
        return name, put_in(inner, t)
    name = ident() if need or isinstance(tok, str) and (tok[0].isalpha() or tok[0] == "_") else ""
    return name, suffix(t)


def put_in(t, real):
    return real if t == "?" else t if isinstance(t, str) or t[0] == "t" else (t[0], put_in(t[1], real)) + t[2:]


def suffix(t):
    global names
    if accept("["):
        n = None if tok == "]" else constant()
        if n is not None and n < 1:
            bad("wrong size of an array")
        expect("]")
        t = suffix(t)
        if t[0] == "F" or t == "v":
            bad("an array of functions or void")
        return ("a", t, n)
    if accept("("):
        found = []
        params = []
        more = False
        while tok != ")":
            if accept("..."):
                more = True
                break
            n, p = declarator(specifiers()[1], False)
            if p == "v" and tok == ")":
                break
            if p[0] in "aF":
                p = ("p", p[1] if p[0] == "a" else p)
            found.append(n)
            params.append(p)
            if not accept(","):
                break
        expect(")")
        t = suffix(t)
        if t[0] in "aFt":
            bad("a function that returns a struct or an array does not work here")
        names = found
        return ("F", t, params, more)
    return t


def typename():
    return declarator(specifiers()[1], False)[1]


def initial(t, at, items, e=None):
    # reads what stands after =; items gets (at, type, tree) or (at, None, bytes) -> how many elements an array has
    if t[0] == "a":
        n = t[2]
        if isinstance(tok, tuple) and tok[0] == "s" and t[1][0] in "cC" and e is None:
            b = string()
            if n is not None:
                if len(b) - 1 > n:
                    bad("the string is too long for the array")
                b = b[:n]
            items.append((at, None, b))
            return len(b)
        brace = e is None and accept("{")
        if not brace and n is None:
            bad("invalid initializer")
        if brace and isinstance(tok, tuple) and tok[0] == "s" and t[1][0] in "cC":
            n = initial(t, at, items)
            accept(",")
            expect("}")
            return n
        i = high = 0
        while tok != "}":
            if brace and accept("["):
                i = constant()
                expect("]")
                expect("=")
            if n is not None and i >= n:
                bad("too many initializers")
            initial(t[1], at + i * size(t[1]), items, e)
            e = None
            i += 1
            high = max(high, i)
            if not brace and i == n:
                return n
            if not accept(","):
                break
        if brace:
            expect("}")
        return high
    if t[0] == "t":
        brace = e is None and accept("{")
        if not brace:
            if e is None:
                e = assignment()
            if e[1][0] == "t":
                items.append((at, t, cast(e, t)))
                return 1
        order = t[1][4]
        i = 0
        while tok != "}" or e is not None:
            if brace and accept("."):
                n = ident()
                if n not in t[1][2]:
                    bad("no member named '" + n + "'")
                i = order.index(n) if n in order else len(order)
                expect("=")
            elif i >= len(order):
                bad("too many initializers")
            else:
                n = order[i]
            m = t[1][2][n]
            initial(m[0], at + m[1], items, e)
            e = None
            i += 1
            if not brace and i == len(order) or not accept(","):
                break
        if brace:
            expect("}")
        return 1
    if e is None:
        if accept("{"):
            e = assignment()
            accept(",")
            expect("}")
        else:
            e = assignment()
    items.append((at, t, cast(e, t)))
    return 1


def global_variable(name, t, store):
    global top
    old = scopes[0].get(name) if len(scopes) == 1 or store == "extern" else None
    items = []
    if accept("="):
        n = initial(t, 0, items)
        if t[0] == "a" and t[2] is None:
            t = ("a", t[1], n)
    elif store == "extern" and old is None and t[0] == "a" and t[2] is None:
        bad("an array without a size")
    if old is not None:
        if old[0] != "g" or old[1] != t and not same(old[1], t):
            bad("conflicting types for '" + name + "'")
        at = old[2]
        scopes[-1][name] = old
    else:
        a = max(align(t), 4 if t[0] in "at" else 1)
        n = size(t)
        top = (top + a - 1) & -a
        at = top
        top += n
        if top > 0x700000:
            bad("the program is too large")
        scopes[-1][name] = ("g", t, at)
        if store == "extern":
            scopes[0][name] = scopes[-1][name]
    if items:
        b = bytearray(size(t))
        for o, k, e in items:
            if k is None:
                b[o:o + len(e)] = e
            elif e[0] == "fn":
                b[o:o + 4] = (0x7F000000 + e[2]).to_bytes(4, "little")
            elif e[0] != "n":
                bad("initializer element is not constant")
            else:
                b[o:o + size(k)] = bytes(array("f", [e[2]])) if k == "f" else (e[2] & 0xFFFFFFFF).to_bytes(4, "little")[:size(k)]
        data.append((at, b))


def local_variable(name, t):
    global frame, room
    items = None
    if t[0] != "a" or t[2] is not None:
        frame = (frame + size(t) + 3) & -4
        scopes[-1][name] = ("l", t, -frame)          # (int x = x; is C)
    if accept("="):
        items = []
        n = initial(t, 0, items)
        if t[0] == "a" and t[2] is None:
            t = ("a", t[1], n)
            frame = (frame + size(t) + 3) & -4
            scopes[-1][name] = ("l", t, -frame)
    elif t[0] == "a" and t[2] is None:
        bad("array size missing in '" + name + "'")
    room = max(room, frame)
    if items is None:
        return
    at = scopes[-1][name][2]
    if t[0] in "at" and not (len(items) == 1 and items[0][1] is t):
        effect(("call", "v", ("sys", "v", 9), [("ad", "I", ("l", "i", at)), ("n", "i", 0), ("n", "I", size(t))]))
    for o, k, e in items:
        if k is None:
            k = ("a", "c", len(e))
            gen_address(("l", k, at + o))
            emit("PUSH")
            number(new_data(e))
            emit("COPY", len(e))
        elif e[0] != "n" or e[2] or t[0] not in "at":
            effect(("=", k, ("l", k, at + o), e))


def declaration():
    # one with its ; inside of a function, or outside -> True: that was a function with its body
    store, base = specifiers()
    if accept(";"):
        return
    while True:
        name, t = declarator(base)
        if store == "typedef":
            scopes[-1][name] = ("T", t)
        elif t[0] == "F":
            old = scopes[0].get(name)
            if old is None or old[0] != "fn":
                if old:
                    bad("conflicting types for '" + name + "'")
                old = ("fn", t, func(name))
            elif t[2] and old[1][2] and (len(t[2]) != len(old[1][2]) or not same(t[1], old[1][1])):
                bad("conflicting types for '" + name + "'")
            scopes[0][name] = ("fn", t if t[2] or not old[1][2] else old[1], old[2])
            if tok == "{":
                if len(scopes) > 1:
                    bad("a function inside of a function")
                function(name, t, old[2])
                return
        elif t == "v":
            bad("variable '" + name + "' declared void")
        elif len(scopes) == 1 or store:
            global_variable(name, t, store)
        else:
            if name in scopes[-1]:
                bad("redefinition of '" + name + "'")
            local_variable(name, t)
        if not accept(","):
            break
    expect(";")


# ---- functions and statements
returns = "v"
breaks = []
nexts = []
labels = {}
cases = []


def function(name, t, i):
    global returns, deep, most, frame, room, here
    if funcs[i][1] is not None:
        bad("redefinition of '" + name + "'")
    funcs[i][1] = here = len(code)
    returns = t[1]
    deep = most = frame = room = 0
    labels.clear()
    own = {}
    at = 0
    for n, p in zip(names, t[2]):
        if not n:
            bad("parameter name omitted")
        own[n] = ("l", p, at)
        at += (size(p) + 3) & -4
    scopes.append(own)
    emit("ENTER")
    code.append(0)
    k = len(code)
    advance()
    block()
    if name == "main":
        emit("IMM", 0)
    emit("RET")
    scopes.pop()
    for n in labels:
        if labels[n][0] is None:
            bad("label '" + n + "' used but not defined")
    if room > 0x700000:
        bad("the variables of '" + name + "' are too large")
    code[k - 2] |= room << 8
    code[k - 1] = room + most + 64


def block():
    # after its {
    global frame
    f = frame
    scopes.append({})
    while not accept("}"):
        if tok is None:
            bad("expected '}' at end of file")
        statement()
    scopes.pop()
    frame = f


def loop_body(stop, again):
    breaks.append(stop)
    nexts.append(again)
    statement()
    breaks.pop()
    nexts.pop()


def statement():
    global frame
    t = tok
    if not isinstance(t, str):
        effect(value(expression()))
        expect(";")
        return
    if t == "{":
        advance()
        block()
    elif t == ";":
        advance()
    elif t == "if":
        advance()
        expect("(")
        c = cond(expression())
        expect(")")
        no = label()
        branch(c, no, False)
        c = None
        statement()
        if accept("else"):
            end = label()
            jump("JMP", end)
            place(no)
            statement()
            place(end)
        else:
            place(no)
    elif t in ("while", "for", "do", "switch"):
        advance()
        loop(t)
    elif t in ("break", "continue"):
        advance()
        where = breaks if t == "break" else nexts
        if not where or where[-1] is None:
            bad(t + " statement not within a loop")
        jump("JMP", where[-1])
        expect(";")
    elif t == "return":
        advance()
        if tok != ";":
            e = value(expression())
            if returns == "v":
                bad("'return' with a value, in a function returning void")
            gen(cast(e, returns))
        elif returns != "v":
            bad("'return' with no value")
        emit("RET")
        expect(";")
    elif t in ("case", "default"):
        advance()
        if not cases:
            bad("'" + t + "' label not within a switch")
        v = constant() if t == "case" else None
        expect(":")
        for c in cases[-1]:
            if c[0] == v:
                bad("duplicate case value")
        place([None, []])
        cases[-1].append((v, len(code)))
        if tok != "}":
            statement()
    elif t == "goto":
        advance()
        jump("JMP", labels.setdefault(ident(), label()))
        expect(";")
    elif is_type():
        declaration()
    elif ahead and ahead[-1] == ":" and (t[0].isalpha() or t[0] == "_"):
        advance()
        advance()
        lab = labels.setdefault(t, label())
        if lab[0] is not None:
            bad("duplicate label '" + t + "'")
        place(lab)
        if tok != "}":
            statement()
    else:
        effect(value(expression()))
        expect(";")


def loop(kind):
    global frame
    stop = label()
    again = label()
    start = label()
    if kind == "do":
        place(start)
        loop_body(stop, again)
        place(again)
        if tok != "while":
            bad("expected 'while' before " + shown(tok))
        advance()
        expect("(")
        c = cond(expression())
        expect(")")
        expect(";")
        branch(c, start, True)
        place(stop)
        return
    expect("(")
    if kind == "switch":
        e = promoted(expression())
        if not isint(e[1]):
            bad("switch quantity not an integer")
        expect(")")
        gen(e)
        jump("JMP", start)
        cases.append([])
        loop_body(stop, nexts[-1] if nexts else None)
        jump("JMP", stop)
        place(start)
        other = None
        for v, at in cases.pop():
            if v is None:
                other = at
            else:
                emit("CASE", at)
                code.append(v & 0xFFFFFFFF)
        if other is not None:
            emit("JMP", other)
        place(stop)
        return
    step = None
    if kind == "for":
        f = frame
        scopes.append({})
        if is_type():
            declaration()
        else:
            if tok != ";":
                effect(value(expression()))
            expect(";")
        c = ("n", "i", 1) if tok == ";" else cond(expression())
        expect(";")
        if tok != ")":
            step = value(expression())
    else:
        c = cond(expression())
    expect(")")
    branch(c, stop, False)              # the condition once before, once after: a jump less in each round
    place(start)
    loop_body(stop, again)
    place(again)
    if step:
        effect(step)
    branch(c, start, True)
    place(stop)
    if kind == "for":
        scopes.pop()
        frame = f


def compiled(lines):
    # -> (the file's lines) of the program
    global source, infile, top
    source = lines
    for v in (0x314D5643, 0, 0, 0, OPS["CALL"], OPS["RET"]):
        code.append(v)
    advance()
    while True:
        while tok is not None:
            if accept(";"):
                continue
            if tok == "}" or not is_type():
                bad("expected a declaration before " + shown(tok))
            declaration()
        if ifs:
            bad("unterminated #if")
        if comment:
            bad("unterminated comment")
        need = [n for n, at in funcs if at is None and n in LIB]
        if "get_" in [f[0] for f in funcs if f[1] is None]:
            need.append("ungetc_")
        if not need:
            break
        infile = False
        macros.clear()
        source = iter(LIB[need[0]][2].split("\n"))
        advance()
    for n, at in funcs:
        if at is None:
            bad("undefined reference to '" + n + "'")
    if "main" not in [f[0] for f in funcs]:
        bad("undefined reference to 'main'")
    code[4] |= func("main") << 8
    code[2] = len(funcs)
    code[3] = len(code)
    code[1] = (top + 7) & -8
    for n, at in funcs:
        code.append(at)


def pieces():
    # the program as text: numbers in hex, 32 bytes a line; > ADDRESS: from here on into the memory. The second line has the size of the code, the last one the sum
    b = bytes(code)
    yield "#!/usr/bin/crun\ncvm1 " + str(len(b)) + "\n"
    k = 0
    for at, b in [(None, b)] + data:
        if at is not None:
            yield "> %x\n" % at
        for i in range(0, len(b), 32):
            p = b[i:i + 32]
            for c in p:
                k = (k * 33 + c) & 0xFFFFFFF
            yield "".join(["%02x" % c for c in p]) + "\n"
    yield "= %x\n" % k


def cc(sh, args):
    out = "a.out"
    name = None
    while args:
        a = args.pop(0)
        if a == "-o" and args:
            out = args.pop(0)
        elif a[:2] in ("-O", "-W", "-l", "-g") or a[:5] == "-std=":
            pass
        elif a[:1] == "-" or name:
            name = None
            break
        else:
            name = a
    if not name:
        sh.err("usage: cc [-o OUT] FILE.c")
        return 1
    if name[-2:] != ".c":
        sh.err("cc: " + name + ": the name must end in .c")
        return 1
    try:
        compiled(iter(sh.lines(name)))
    except CError as e:
        sh.err((name + ":" + str(lineno) if infile else "cc") + ": error: " + str(e))
        return 1
    except RuntimeError:            # (the stack is full)
        sh.err(name + ":" + str(lineno) + ": error: nested too deeply")
        return 1
    except MemoryError:
        sh.err("cc: out of memory")
        return 1
    funcs.clear()
    scopes[:] = [{}]
    p = sh.resolve(out)
    sh.vfs.write(p, "".join(pieces()))
    sh.call(["chmod", "+x", out])
    return 0


if __name__ == "__main__":
    raise SystemExit(cc(sh, argv[1:]))
