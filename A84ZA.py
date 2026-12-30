# A84ZA: cas - algebra: solves, differentiates, integrates, with the steps (Arch84 module, lazily loaded). The algebra itself is
# cas84/core.py, which the flash build has as the module CAS84C (native/mpflash/tools/build_flash.sh)
from A84CD import COMMANDS
from A84FS import VFSError
USAGE = "usage: cas [-s] [QUESTION] | cas -n FILE"


def show(sh, C, q):
    bad = 0
    for t in C.answer(q):
        if t[:1] == C.WORK:
            t = "  " + t[1:]
        elif t[:1] == C.NOTE:
            t = t[1:]
        elif t[:2] == "? ":
            bad = 1
            sh.err("cas: " + t[2:])
            continue
        sh.out(t + "\n")
    return bad


def talk(sh, C):
    sh.out("d(x^3)  int(x e^x)  x^2-9=0  x^2<4\nans is the last answer. steps, quit\n")
    while True:
        q = sh.ask("cas> ")
        if q is None or q.strip() in ("quit", "exit"):
            return 0
        q = q.strip()
        if q == "steps":
            C.STEPS[0] = not C.STEPS[0]
            sh.out("steps " + ("on" if C.STEPS[0] else "off") + "\n")
        elif q:
            show(sh, C, q)


def screen(sh, C):
    # the app: what to do, the expression, the answer with its steps on a page
    if not hasattr(sh.term, "translate"):
        return False
    from A84TK import App
    ui = App(sh, "Algebra")
    if not ui.ok():
        return False
    K = (("solve", "", "", "x^2-9=0, x^2<4, x+y=3; x-y=1"), ("differentiate", "d(", ")", "x^3 sin(x)"), ("integrate", "int(", ")", "x e^x"),
         ("area from 0 to 1...", "int(", ")", "x^2, 0, 1"), ("limit", "lim(", ")", "sin(x)/x, x, 0"), ("simplify, factor, anything", "", "", "x^2-9"))
    was = [""] * len(K)
    C.STEPS[0] = True
    i = 0
    while True:
        k, i = ui.choose([x[0] for x in K] + ["steps       " + ("yes" if C.STEPS[0] else "no")], i, "ENTER opens  CLEAR quit")
        if k == "clear":
            break
        if i == len(K):
            C.STEPS[0] = not C.STEPS[0]
            continue
        n, a, b, like = K[i]
        q = (ui.ask("Like " + like + "\n" + (a or "> "), was[i]) or "").strip()
        if not q:
            continue
        was[i] = q
        ui.paint(["", "One moment..."])
        rows = []
        for t in C.answer(a + q + b):
            c = "w"
            if t[:1] == C.WORK:
                t = "  " + t[1:]
                c = "d"
            elif t[:1] == C.NOTE:
                t = t[1:]
            elif t[:2] == "? ":
                t = t[2:]
                c = "r"
            while t:
                rows.append((t[:ui.w - 2], c))
                t = t[ui.w - 2:]
        ui.choose(rows, 0, "CLEAR back", "clear left")
    ui.close()
    return True


def cmd_cas(sh, args):
    import sys
    steps = args[:1] == ["-s"]
    if steps:
        args = args[1:]
    if args and args[0] in ("-h", "--help"):
        sh.err(USAGE)
        return 2
    try:
        C = sh.helper("CAS84C")
    except ImportError:
        from A84FS import TI
        sh.err("cas is not installed: pacman -S cas" if hasattr(TI, "part") else "cas: only in the native build")
        return 1
    try:
        if args[:1] == ["-n"] and len(args) == 2:
            a = list(sh.lines(args[1]))
            b = sh.helper("A84QA").Note(C).answers(a)
            for i in range(len(a)):
                sh.out(a[i] + ("  " + b[i] if b[i] else "") + "\n")
            return 0
        C.STEPS[0] = steps
        if args:
            return show(sh, C, " ".join(args))
        if sh.stdin is None:
            return 0 if screen(sh, C) else talk(sh, C)
        bad = 0
        for q in sh.lines("-"):
            if q.strip():
                bad = show(sh, C, q) or bad
        return bad
    except VFSError as e:
        sh.err("cas: " + args[1] + ": " + str(e))
        return 1
    finally:
        sys.modules.pop("CAS84C", None)         # (60 KB with EVOKER 1 is not much: nothing of it stays)


COMMANDS["cas"] = cmd_cas
