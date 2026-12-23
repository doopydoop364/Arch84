# A84AO: awk, the running half (Arch84 module, loaded by A84AK). A84AW has made Python functions of the program; the
# names they use are in run(). Values: numbers, strings, None (never set), and (text,) for what was read: a field
# or a line, which counts as a number when it looks like one.
from A84FS import VFSError


class Next(Exception):
    pass


class Exit(Exception):
    pass


def number(s, whole=False):
    # the number a text begins with; whole: None when there is anything else in it
    s = s.strip(" \t\n\r")
    n = len(s)
    i = 1 if s[:1] == "-" or s[:1] == "+" else 0
    j = i
    while i < n and "0" <= s[i] <= "9":
        i += 1
    if i == n and i > j:
        return int(s)
    k = i - j
    if s[i:i + 1] == ".":
        i += 1
        j = i
        while i < n and "0" <= s[i] <= "9":
            i += 1
        k += i - j
    if k == 0:
        return None if whole else 0
    if s[i:i + 1] in ("e", "E"):
        j = i + 1
        if s[j:j + 1] in ("-", "+"):
            j += 1
        if "0" <= s[j:j + 1] <= "9":
            i = j
            while i < n and "0" <= s[i] <= "9":
                i += 1
    if whole and i < n:
        return None
    return tidy(float(s[:i]))


def tidy(v):
    # 3.0 -> 3
    if isinstance(v, float) and -1e15 < v < 1e15 and v == int(v):
        return int(v)
    return v


class Record:
    # $0 and the fields, each made from the other when it is needed
    def __init__(self, awk):
        self.awk = awk
        self.f = []
        self.s = ("",)
        self.fs = " "

    def split(self):
        if self.f is None:
            a = self.awk
            s = a.text(self.s)
            if a.v["RS"] == "" and self.fs != " ":
                f = []
                for ln in s.split("\n"):
                    f += a.split(ln, self.fs)
            else:
                f = a.split(s, self.fs)
            self.f = [(x,) for x in f]
        return self.f

    def get(self, k):
        if k == 0:
            if self.s is None:
                a = self.awk
                self.s = (a.text(a.v["OFS"]).join([a.text(x) for x in self.f]),)
            return self.s
        f = self.f if self.f is not None else self.split()
        if k == "NF":
            return len(f)
        if k < 0:
            raise ValueError("attempt to access field %d" % k)
        return f[k - 1] if k <= len(f) else None

    def __setitem__(self, k, v):
        if k == 0:
            self.s = v if isinstance(v, tuple) else (self.awk.text(v),)
            self.f = None
            self.fs = self.awk.text(self.awk.v["FS"])
            return
        f = self.split()
        if k == "NF":
            k = int(self.awk.num(v))
            if k < 0:
                raise ValueError("NF set to negative value")
            del f[k:]
            v = f[-1] if k and len(f) == k else ("",)
        elif k < 0:
            raise ValueError("attempt to access field %d" % k)
        while len(f) < k:
            f.append(("",))
        if k:
            f[k - 1] = v
        self.s = None


class Awk:
    def __init__(self, sh):
        self.sh = sh
        self.v = {"FS": " ", "OFS": " ", "ORS": "\n", "RS": "\n", "NR": 0, "FNR": 0, "SUBSEP": "\x1c", "CONVFMT": "%.6g",
                  "OFMT": "%.6g", "RSTART": 0, "RLENGTH": -1, "FILENAME": ""}
        self.r = Record(self)
        self.pats = {}
        self.outs = {}          # name: [">" or "|", file, pieces, characters]
        self.ins = {}           # name: iterator of its lines
        self.main = None        # iterator of the records
        self.arrays = ()
        self.seed = 0
        self.rnd = 42

    def text(self, v, form="CONVFMT"):
        if isinstance(v, str):
            return v
        if isinstance(v, tuple):
            return v[0]
        if v is None:
            return ""
        if isinstance(v, float):
            if v != v or v in (float("inf"), -float("inf")):
                return "-nan" if v != v else "+inf" if v > 0 else "-inf"
            if v == int(v):
                return str(int(v))
            return self.text(self.v[form]) % v
        if isinstance(v, dict):
            raise ValueError("an array is used as a value")
        return str(int(v))

    def num(self, v):
        if isinstance(v, (int, float)):
            return v
        if v is None:
            return 0
        if isinstance(v, dict):
            raise ValueError("an array is used as a value")
        return number(v if isinstance(v, str) else v[0])

    def true(self, v):
        if isinstance(v, tuple):
            n = number(v[0], True)
            return v[0] != "" if n is None else n != 0
        return bool(v)

    def compare(self, a, b):
        x = number(a[0], True) if isinstance(a, tuple) else 0 if a is None else None if isinstance(a, str) else a
        y = number(b[0], True) if isinstance(b, tuple) else 0 if b is None else None if isinstance(b, str) else b
        if x is None or y is None:
            x = self.text(a)
            y = self.text(b)
        return -1 if x < y else 1 if x > y else 0

    def binary(self, a, op, b):
        if op == "*":
            return a * b
        if op == "+":
            return a + b
        if op == "-":
            return a - b
        if op == "^":
            if isinstance(a, int) and isinstance(b, int) and b >= 0:
                return a ** b if b < 2000 else float("inf")
            return tidy(float(a) ** b)
        if b == 0:
            raise ValueError("division by zero" + (" in %" if op == "%" else ""))
        if op == "/":
            return a // b if isinstance(a, int) and isinstance(b, int) and a % b == 0 else a / b
        r = abs(a) % abs(b)
        return -r if a < 0 else r

    def assign(self, d, k, v):
        d[k] = v
        return v

    def update(self, d, k, op, b):
        v = d[k] = self.binary(self.num(d.get(k)), op, b)
        return v

    def step(self, d, k, by, after):
        v = self.num(d.get(k))
        d[k] = v + by
        return v if after else v + by

    def element(self, d, k):
        if k not in d:
            d[k] = None
        return d[k]

    def array(self, d, k):
        v = d.get(k)
        if v is None:
            v = d[k] = {}
        elif not isinstance(v, dict):
            raise ValueError("'" + k + "' is used as an array and as a value")
        return v

    def param(self, d, k, what):
        return self.array(d, k) if what in self.arrays else d.get(k)

    def pattern(self, p):
        x = self.pats.get(p)
        if x is None:
            if len(self.pats) > 11:
                self.pats.clear()
            x = self.pats[p] = self.sh.helper("A84RE").Pattern(p, True)
        return x

    def match(self, s, p):
        return self.pattern(p).search(s) is not None

    def split(self, s, fs):
        if s == "":
            return []
        if fs == " ":
            return s.split()
        if fs == "":
            return list(s)
        if isinstance(fs, str) and len(fs) == 1 and fs != "\\":
            return s.split(fs)
        out = []
        i = at = 0
        p = self.pattern(fs if isinstance(fs, str) else fs[0])
        while at <= len(s):
            m = p.search(s, at)
            if m is None:
                break
            if m[1] == m[0]:
                at = m[0] + 1
                continue
            out.append(s[i:m[0]])
            i = at = m[1]
        out.append(s[i:])
        return out

    def show(self, a, op="", to=""):
        self.write(self.text(self.v["OFS"]).join([self.text(x, "OFMT") for x in a]) + self.text(self.v["ORS"]), op, to)

    def everything(self):
        # the records of all the files named on the command line
        v = self.v
        i = 0
        used = False
        while True:
            i += 1
            last = i >= int(self.num(v["ARGC"]))
            if last and used:
                return
            name = "-" if last else self.text(v["ARGV"].get(str(i)))
            if name == "":
                continue
            j = name.find("=")
            if j > 0 and not name[0].isdigit() and name[:j].replace("_", "a").isalpha():
                self.setvar(name)
                continue
            used = True
            v["FILENAME"] = "" if last else name
            v["FNR"] = 0
            try:
                f = self.sh.lines(name)
            except VFSError as e:
                raise ValueError("cannot open '" + name + "' for reading: " + str(e))
            for x in self.records(f):
                yield x
            if last:
                return

    def setvar(self, a):
        i = a.find("=")
        self.v[a[:i]] = (self.sh.helper("A84SP").unescape(a[i + 1:]),)

    def following(self):
        # the next record, or None
        if self.main is None:
            self.main = self.everything()
        for x in self.main:
            self.v["NR"] = self.num(self.v["NR"]) + 1
            self.v["FNR"] = self.num(self.v["FNR"]) + 1
            return x
        return None

    # ---- A84AU and A84AG are loaded when a program needs them
    def write(self, s, op="", to=""):
        if op == "":
            self.sh.out(s)
        else:
            self.sh.helper("A84AG").write(self, s, op, to)

    def records(self, lines):
        return lines if self.v["RS"] == "\n" else self.sh.helper("A84AG").records(self, lines)

    def getline(self, *a):
        return self.sh.helper("A84AG").getline(self, *a)

    def replace(self, *a):
        return self.sh.helper("A84AU").replace(self, *a)

    def form(self, *a):
        return self.sh.helper("A84AU").form(self, *a)

    def call(self, *a):
        return self.sh.helper("A84AU").call(self, *a)

    def poll(self):
        self.sh.poll(True)

    def run(self, parts):
        ns = {"R": self.r, "V": self.v, "N_": self.num, "S_": self.text, "T_": self.true, "C_": self.compare, "B_": self.binary,
              "A_": self.assign, "U_": self.update, "I_": self.step, "E_": self.element, "D_": self.array, "Y_": self.param,
              "M_": self.match, "Z_": self.replace, "P_": self.show, "O_": self.write, "X_": self.form, "G_": self.getline,
              "H_": self.call, "W_": self.poll, "Q_": {}, "Next_": Next, "Exit_": Exit}
        first = []
        rules = []
        end = []
        for when, code, n in parts:
            exec(code, ns)
            if when != "f":
                (first if when == "BEGIN" else end if when == "END" else rules).append(ns["r%d" % n])
        st = None
        try:
            for f in first:
                f()
            if rules or end:
                r = self.r
                while True:
                    x = self.following()
                    if x is None:
                        break
                    self.sh.poll()
                    r[0] = (x,)
                    try:
                        for f in rules:
                            if f():
                                break
                    except Next:
                        pass
        except Exit as e:
            st = e.args[0]
        try:
            for f in end:
                f()
        except Exit as e:
            st = e.args[0] if e.args[0] is not None else st
        return 0 if st is None else int(self.num(st)) % 256


OWN = (Record, Awk, globals())     # for A84CD.empty
