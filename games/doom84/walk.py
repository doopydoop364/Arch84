import os,sys,time; D=os.path.dirname(os.path.abspath(__file__))+'/'; sys.path.insert(0,D)
import mapd as m, engine as eng
from PIL import Image,ImageDraw
im=Image.new('RGB',(320,168)); dr=ImageDraw.Draw(im)
def rect(x,y,w,h,c): dr.rectangle((x,y,x+w-1,y+h-1),fill=m.PAL[c])
e=eng.Eng(m); p=[t for t in m.TH if t[3]==1][0]; x,y,a=p[0],p[1],p[2]*64//360
import math
def blocked(x,y,nx,ny):
    f=m.SEC[e.sector(x,y)]; g=m.SEC[e.sector(nx,ny)]; return g[0]-f[0]>24 or g[1]-max(f[0],g[0])<56
tot=[];shots=[]; path=[('f',10),('r',4),('f',12),('r',5),('f',10),('l',10),('f',12),('l',6),('f',20),('r',8),('f',14)]
for op,n in path:
    for i in range(n):
        if op=='r': a-=2
        elif op=='l': a+=2
        else:
            nx=x+(eng.SIN[(a+16)&63]*28>>10); ny=y+(eng.SIN[a&63]*28>>10)
            if not blocked(x,y,nx,ny): x,y=nx,ny
        t=time.time(); o=e.frame(x,y,a&63); n2=e.draw(o,rect); st=dict(e.stat); st['draws']=n2; st['op']=op; st['ms']=(time.time()-t)*1000; tot.append(st)
        if len(tot) in (1,12,24,40,56,72): shots.append(im.copy())
sheet=Image.new('RGB',(980,350))
for i,s in enumerate(shots): sheet.paste(s,(i%3*330,i//3*178))
sheet.save(D+'walk.png')
for k in ('nodes','segs','proj','colsteps','draws','ms'):
    v=sorted(t[k] for t in tot[1:]); print(k,'median',round(v[len(v)//2],1),'90%',round(v[len(v)*9//10],1),'max',round(v[-1],1))
for op in 'fr': v=sorted(t['draws'] for t in tot[1:] if t['op']==op); print(op,'draws median',v[len(v)//2])
