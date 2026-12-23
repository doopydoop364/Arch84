"""The renderer, written as it would be for MicroPython; counts its work."""
import math
COLS=40;CW=8;H=168;MID=84;F=20
SIN=[int(1024*math.sin(i*math.pi/32)) for i in range(64)]
class Eng:
    def __init__(s,m):
        s.m=m; s.prev=[[] for _ in range(COLS)]; s.stat={}
    def sector(s,x,y):
        n=len(s.m.ND)-1
        while not n&32768: n=s.child(n,x,y)
        return s.m.SEG[s.m.SS[n&32767][1]][2]
    def child(s,n,x,y):
        q=s.m.ND[n]; return q[13] if (y-q[1])*q[2]>(x-q[0])*q[3] else q[12]
    def frame(s,px,py,ang,eye=41):
        m=s.m; V=m.V; SEC=m.SEC; SEG=m.SEG; ND=m.ND; SS=m.SS
        sn=SIN[ang&63]; cs=SIN[(ang+16)&63]; vz=SEC[s.sector(px,py)][0]+eye
        top=[0]*COLS; bot=[H]*COLS; out=[[] for _ in range(COLS)]; left=COLS
        st={'nodes':0,'segs':0,'proj':0,'colsteps':0}
        stack=[len(ND)-1]; cache={}
        def tr(v):
            t=cache.get(v)
            if t is None:
                dx=V[v][0]-px; dy=V[v][1]-py
                t=cache[v]=((dx*sn-dy*cs)>>10,(dx*cs+dy*sn)>>10)
            return t
        while stack and left:
            n=stack.pop()
            if not n&32768:
                st['nodes']+=1; q=ND[n]
                r=(py-q[1])*q[2]>(px-q[0])*q[3]
                near,far,o=(q[13],q[12],4) if r else (q[12],q[13],8)
                # the far side only when its box can be seen: one corner in front and a column still open
                b=q[o:o+4]
                if s.seen(b,px,py,sn,cs,top,bot): stack.append(far)
                stack.append(near); continue
            c,f0=SS[n&32767]
            for i in range(f0,f0+c):
                a,b,fs,bs,c1,c2=SEG[i]
                if bs==-2: continue
                st['segs']+=1
                x1,z1=tr(a); x2,z2=tr(b)
                if z1<4 and z2<4: continue
                if z1<4: x1+=(x2-x1)*(4-z1)//(z2-z1); z1=4
                elif z2<4: x2+=(x1-x2)*(4-z2)//(z1-z2); z2=4
                s1=(F<<8)*x1//z1+(COLS<<7); s2=(F<<8)*x2//z2+(COLS<<7)
                if s2<=s1: continue
                k1=max(0,(s1+127)>>8); k2=min(COLS,(s2+127)>>8)
                if k1>=k2: continue
                st['proj']+=1
                S=SEC[fs]; i1=(1<<18)//z1; i2=(1<<18)//z2; di=((i2-i1)<<8)//(s2-s1); iz=i1+((((k1<<8)+128-s1)*di)>>8)
                hc=S[1]-vz; hf=S[0]-vz; B=SEC[bs] if bs>=0 else None
                for k in range(k1,k2):
                    t=top[k]; u=bot[k]
                    if t<u:
                        st['colsteps']+=1
                        j=iz*F*CW>>10          # pixels per unit <<8
                        y1=MID-(hc*j>>8); y2=MID-(hf*j>>8)
                        if y1>t: 
                            y=y1 if y1<u else u; out[k].append((t,y,S[3])); t=y
                        if y2<u:
                            y=y2 if y2>t else t; out[k].append((y,u,S[2])); u=y
                        if B is None:
                            if t<u: out[k].append((t,u,c1))
                            t=u; left-=1
                        else:
                            if B[1]<S[1] and not (B[5] and S[5]):
                                y=MID-((B[1]-vz)*j>>8)
                                if y>t:
                                    y=y if y<u else u; out[k].append((t,y,c1 if c1<255 else S[3])); t=y
                            if B[0]>S[0]:
                                y=MID-((B[0]-vz)*j>>8)
                                if y<u:
                                    y=y if y>t else t; out[k].append((y,u,c2 if c2<255 else S[2])); u=y
                            if t>=u: left-=1
                        top[k]=t; bot[k]=u
                    iz+=di
        s.stat=st; return out
    def seen(s,b,px,py,sn,cs,top,bot):
        t,bo,l,r=b
        if l<=px<=r and bo<=py<=t: return True
        lo=99999;hi=-99999
        for x in (l,r):
            for y in (bo,t):
                dx=x-px;dy=y-py; z=(dx*cs+dy*sn)>>10; X=(dx*sn-dy*cs)>>10
                if z<4:
                    if X<0: lo=-99999
                    else: hi=99999
                    if z<-0: pass
                    continue
                q=F*X//z+COLS//2
                if q<lo: lo=q
                if q+1>hi: hi=q+1
        if hi==-99999 or lo==99999: return False
        for k in range(max(0,lo),min(COLS,hi+1)):
            if top[k]<bot[k]: return True
        return False
    def draw(s,out,rect):
        # only what changed, neighbours with the same piece in one go. -> number of rectangles
        n=0; todo=[]
        for k in range(COLS):
            o=sorted(x for x in out[k] if x[0]<x[1]); q=[]
            for x in o:
                if q and q[-1][2]==x[2]: q[-1]=(q[-1][0],x[1],x[2])
                else: q.append(x)
            old=s.prev[k]; ch=[]
            for a,b,c in q:
                y=a
                for a2,b2,c2 in old:
                    if c2==c and b2>a and a2<b:
                        if a2>y: ch.append((y,a2,c))
                        y=max(y,b2)
                if y<b: ch.append((y,b,c))
            s.prev[k]=q; todo.append(ch)
        for k in range(COLS):
            for r in todo[k]:
                w=1
                while k+w<COLS and r in todo[k+w]: todo[k+w].remove(r); w+=1
                rect(k*CW,r[0],w*CW,max(2,r[1]-r[0]),r[2]); n+=1
        return n
