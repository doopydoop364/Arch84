"""CAS84 for the calculator: CAS84.py (the starter, stays in RAM so the Python App lists it) and CAS84D.py (the program in
pieces that are compiled one after another, in the Archive). python3 build.py OUTDIR"""
import ast, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tools"))
import bundle

STARTER = '''# CAS84: algebra. The program itself is CAS84D, in the Archive
import gc
gc.collect()
if hasattr(gc, "threshold"):
    gc.threshold(8192)
print("CAS84 ...")
import CAS84D
_t = CAS84D._T
CAS84D._T = None
_g = _t.pop(0)
_g["__name__"] = "CAS84D"
while _t:
    exec(_t.pop(), _g)
gc.collect()
_g["App"]().run()
'''


def program():
    text = ""
    for f in ("core.py", "ui.py"):
        with open(os.path.join(HERE, f)) as h:
            text += h.read()
    return bundle.chop(bundle.compact(ast.unparse(bundle.strip(ast.parse(text)))))


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    for n, t in (("CAS84", STARTER), ("CAS84D", program())):
        compile(t, n, "exec")
        with open(os.path.join(out, n + ".py"), "w") as h:
            h.write(t)
        print(n, len(t), "characters")
