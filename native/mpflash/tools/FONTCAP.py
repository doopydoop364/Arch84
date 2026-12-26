import ti_graphics as g
from ti_system import get_key
g.setColor((0,0,0))
g.fillRect(0,30,320,210)
g.setColor((255,255,255))
for r in range(5):
    s="".join([chr(c) for c in range(32+r*20,min(127,52+r*20))])
    for i in range(len(s)):
        if s[i]!=" ":
            g.drawString(s[i],i*10,30+r*36+3)
g.drawString("Hgjpq|_",220,33)
while get_key(0)!=45:
    pass
