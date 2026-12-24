# runs the app on the PC and saves what the screen shows. sim.py OUT.png KEYS... (numbers = key codes, other words are typed)
import sys, types
from PIL import Image, ImageDraw, ImageFont
F = ImageFont.load_default(15)
im = Image.new("RGB", (320, 240)); dr = ImageDraw.Draw(im); col = [(0, 0, 0)]
d = types.ModuleType("ti_draw"); t = types.ModuleType("ti_system"); calls = [0]
def fr(x, y, w, h):
    assert w > 1 and h > 1 and all(isinstance(v, int) for v in (x, y, w, h)), (x, y, w, h)
    assert x >= -1 and y >= -1 and x + w <= 320, (x, y, w, h); calls[0] += 1
    dr.rectangle((x + 1, y + 1, x + w - 1, y + h - 1), fill=col[0])      # as the calculator: not the first row and column
def tx(x, y, s):
    calls[0] += 1
    for i, c in enumerate(s): dr.text((x + i * 10, y - 21), c, fill=col[0], font=F)
d.set_color = lambda r, g, b: col.__setitem__(0, (r, g, b)); d.fill_rect = fr; d.draw_text = tx
keys = []; t.disp_clr = lambda: None
class End(Exception): pass
def gk(n):
    if not keys: raise End
    return keys.pop(0)
t.get_key = gk; sys.modules["ti_draw"] = d; sys.modules["ti_system"] = t
G = {"__name__": "cas"}; exec("".join(open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), f)).read() for f in ("core.py", "ui.py")), G)
def go(out, seq):
    app = G["App"]()
    def typ(w):
        app.s = app.s[:app.at] + w + app.s[app.at:]; app.at += len(w); app.paint(False)
    app.bar(); app.paint()
    for w in seq:
        if isinstance(w, int):
            keys[:] = [w]
            try: app.key(gk(1))
            except End: pass
        else: typ(w)
    im.resize((640, 480), 0).save(out); return app
if __name__ == "__main__":
    go(sys.argv[1], [int(w) if w.isdigit() and len(w) > 1 else w for w in sys.argv[2:]])
