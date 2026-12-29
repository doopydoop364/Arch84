# A84SR: the shell language, part 2 (Arch84 module): runs the tree A84SL made of if, for, while, until,
# case, functions, { }, ( ), (( )), [[ ]] and !. Plain commands in it are text, run by A84EX.
from A84FS import HOME
from A84PE import ParseError
from A84PW import parse


def run(sh, line, more):
    try:
        tree = sh.helper("A84SL").Reader(line, more).commands(())
    except ParseError as e:
        sh.err("ash: " + str(e))
        sh.status = 2
        return
    each(sh, tree)


def each(sh, tree, cond=False):
    # cond: this is the condition of an if or while. What it runs may fail, however deep; so may what && or || looks at
    k = 0
    calm = sh._calm
    for node, conn in tree:
        k += 1
        if sh._jump:
            return
        if (conn == "&&" and sh.status) or (conn == "||" and not sh.status):
            continue
        last = k == len(tree) or tree[k][1] == ";"
        if cond or not last:
            sh._calm = True
        try:
            step(sh, node)
        finally:
            sh._calm = calm
        if last and not cond and sh.status and not sh._jump and (isinstance(node, str) or (node[0] in "((|[[" and node[1] is not True)):
            sh.failed()             # (not for if, while, case, { }: what failed in them has been here; nor after a !)


def step(sh, node):
    if isinstance(node, str):
        sh.simple(node)
        return
    kind = node[0]
    try:
        FORMS[kind](sh, node)
    except (ParseError, ImportError) as e:
        sh.err("ash: " + str(e))
        sh.status = 1


def do_pipe(sh, node):
    fn = lambda x: step(sh, x)
    calm = sh._calm
    x = node[2][0]
    if node[1] and ("e" in sh.opts or (x[0] == "redir" and x[1][0] in "(([[")):
        sh._calm = True
    try:
        if len(node[2]) > 1:
            sh.pipeline([(fn, x) for x in node[2]])
        else:
            fn(x)                       # only a !, no pipe: `exit` and variables are this shell's
            sh.pipes = [sh.status]
    finally:
        sh._calm = calm
    if node[1] and not sh._jump:
        sh.status = 0 if sh.status else 1


def do_if(sh, node):
    for cond, body in node[1]:
        each(sh, cond, True)
        if sh._jump:
            return
        if sh.status == 0:
            each(sh, body)
            return
    if node[2] is not None:
        each(sh, node[2])
    else:
        sh.status = 0


def again(sh):
    # after one round of a loop: does it go on? (break N and continue N count down in sh._levels)
    sh.poll()
    j = sh._jump
    if j == "break" or j == "continue":
        sh._levels -= 1
        if sh._levels > 0:
            return False
        sh._jump = ""
        return j == "continue"
    return j == ""


def do_while(sh, node):
    want = node[0] == "while"
    st = 0
    sh._loop += 1
    try:
        while True:
            each(sh, node[1], True)
            if sh._jump:
                if not again(sh):
                    break
                continue
            if (sh.status == 0) != want:
                break
            each(sh, node[2])
            st = sh.status
            if not again(sh):
                st = sh.status
                break
    finally:
        sh._loop -= 1
    if sh._jump == "":
        sh.status = st


def do_for(sh, node):
    words = parse("_ " + node[2], sh.vars(), sh.k.env.get("HOME", HOME))[0][0]
    if not words[1:]:
        sh.status = 0
    sh._loop += 1
    try:
        for w in words[1:]:
            sh.setvar(node[1], w)
            each(sh, node[3])
            if not again(sh):
                break
    finally:
        sh._loop -= 1


def do_count(sh, node):
    # for ((a; b; c))
    m = sh.helper("A84SM").arith
    a, b, c = node[1]
    m(sh, a)
    st = 0
    sh._loop += 1
    try:
        while b.strip() == "" or m(sh, b):
            each(sh, node[2])
            st = sh.status
            if not again(sh):
                break
            m(sh, c)
    finally:
        sh._loop -= 1
    if sh._jump == "":
        sh.status = st


def do_case(sh, node):
    x = sh.helper("A84SX")
    s = x.word(sh, node[1])
    on = ran = empty = False        # $? in an arm is still the one from before the case, as in bash
    for pats, body, end in node[2]:
        if not on:
            for p in pats:
                if x.match(x.word(sh, p, True), s):
                    on = ran = True
                    break
        if on:
            each(sh, body)
            if not body and (sh._jump or "&" not in end):
                sh.status = 0                   # the case ends with an empty arm: 0 (a fall-through keeps $?)
            if sh._jump or "&" not in end:
                return
            on = end == ";&"            # the next arm too, whatever it says; ;;& looks for another that fits
            empty = not body
    if not ran or empty:
        sh.status = 0


def do_maths(sh, node):
    sh.status = 0 if sh.helper("A84SM").arith(sh, node[1]) else 1


def do_sub(sh, node):
    sh.helper("A84SX").apart(sh, lambda t: each(sh, t), node[1])


class Cond:
    # [[ ... ]]
    def __init__(self, sh, t):
        self.sh = sh
        self.t = t + [""]
        self.i = 0
        self.x = sh.helper("A84SX")

    def any(self):
        v = self.every()
        while self.t[self.i] == "||":
            self.i += 1
            w = self.every()
            v = v or w
        return v

    def every(self):
        v = self.one()
        while self.t[self.i] == "&&":
            self.i += 1
            w = self.one()
            v = v and w
        return v

    def one(self):
        a = self.t[self.i]
        self.i += 1
        if a == "!":
            return not self.one()
        if a == "(":
            v = self.any()
            if self.t[self.i] != ")":
                raise ParseError("syntax error in [[")
            self.i += 1
            return v
        if a in ("", "&&", "||", ")"):
            raise ParseError("syntax error in [[")
        op = self.t[self.i]
        w = self.x.word
        if op in ("", "&&", "||", ")"):
            return w(self.sh, a) != ""
        self.i += 1
        if len(a) == 2 and a[0] == "-":
            return self.sh.find_command("test")(self.sh, [a, w(self.sh, op)]) == 0
        b = self.t[self.i]
        self.i += 1
        a = w(self.sh, a)
        if op in ("=", "==", "!="):
            return self.x.match(w(self.sh, b, True), a) == (op != "!=")
        if op == "=~":
            RE = self.sh.helper("A84RE")
            try:
                m = RE.Pattern(w(self.sh, b, 2), True).search(a)
            except RE.PatternError as e:
                raise ParseError("[[: " + str(e))
            self.sh.rematch = [] if m is None else [a[m[k]:m[k + 1]] if m[k] >= 0 else "" for k in range(0, len(m), 2)]
            return m is not None
        b = w(self.sh, b)
        if op == "<" or op == ">":
            return a < b if op == "<" else a > b
        st = self.sh.find_command("test")(self.sh, [a, op, b])
        if st == 2:
            raise ParseError("bad test in [[: " + op)
        return st == 0


def do_cond(sh, node):
    c = Cond(sh, node[1])
    v = c.any()
    if c.t[c.i] != "":
        raise ParseError("syntax error in [[")
    sh.status = 0 if v else 1


def do_job(sh, node):
    sh.helper("A84PJ").start(sh, lambda c: each(c, node[1]), node[2])


def do_def(sh, node):
    sh.funcs[node[1]] = node[2]
    sh.status = 0


def do_redir(sh, node):
    w, out, infile, err, asg = parse("_ " + node[2], sh.vars(), sh.k.env.get("HOME", HOME))[0]
    if len(w) > 1:
        raise ParseError("syntax error near " + w[1])
    went = []
    sh.redirected(out, infile, err, lambda x: went.append(step(sh, x)), node[1])
    if sh.status and (not went or (node[1][0] in "(([[")):
        sh.failed()


FORMS = {"|": do_pipe, "if": do_if, "while": do_while, "until": do_while, "for": do_for, "for((": do_count,
         "case": do_case, "((": do_maths, "[[": do_cond, "(": do_sub, "{": lambda sh, n: each(sh, n[1]), "def": do_def,
         "redir": do_redir, "&": do_job}


def caller(sh, name):
    # the function `name` as a command
    body = sh.funcs[name]

    def call(sh, args):
        if sh._loop > 12:
            sh.err("ash: " + name + ": functions nested too deeply")
            return 1
        keep = (sh.args, sh.locals)
        trap = sh.traps.pop("ERR", None)        # (a function has none, but may set one that stays)
        sh.args = [sh.args[0]] + args
        sh.locals = {}
        sh._loop += 1
        try:
            if body[0] == "{":
                each(sh, body[1])
            else:
                step(sh, body)
            if sh._jump == "return":
                sh._jump = ""
            return sh.status
        finally:
            sh._loop -= 1
            if trap is not None:
                sh.traps.setdefault("ERR", trap)
            for n in sh.locals:
                if sh.locals[n] is None:
                    sh.k.env.pop(n, None)
                else:
                    sh.k.env[n] = sh.locals[n]
            sh.args, sh.locals = keep
    return call
