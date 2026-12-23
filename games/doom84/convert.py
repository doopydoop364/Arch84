"""WAD -> compact map for the calculator. python3 -I conv.py DOOM1.WAD E1M1 out.py"""
import struct,sys
d=open(sys.argv[1],'rb').read(); n,o=struct.unpack('<ii',d[4:12]); L=[]
for i in range(n):
    p,s,nm=struct.unpack('<ii8s',d[o+16*i:o+16*i+16]); L.append((nm.split(b'\0')[0].decode('latin1'),d[p:p+s]))
N=[x[0] for x in L]; first={a:b for a,b in reversed(L)}
m=N.index(sys.argv[2]); M={a:b for a,b in L[m+1:m+11]}
def rows(lump,f):
    k=struct.calcsize(f); return [struct.unpack(f,M[lump][i:i+k]) for i in range(0,len(M[lump]),k)]
pal=first['PLAYPAL'][:768]
def avg(px):
    px=[p for p in px if p is not None]; return tuple(sum(pal[3*p+c] for p in px)//max(1,len(px)) for c in range(3))
def patch(b):
    w,h,lx,ty=struct.unpack('<hhhh',b[:8]); px=[]
    for x in range(w):
        q=struct.unpack('<i',b[8+4*x:12+4*x])[0]
        while b[q]!=255: c=b[q+1]; px+=b[q+3:q+3+c]; q+=c+4
    return px
pn=first['PNAMES']; pn=[pn[4+8*i:12+8*i].split(b'\0')[0].decode().upper() for i in range(struct.unpack('<i',pn[:4])[0])]
tx=first['TEXTURE1']; texc={}
for i in range(struct.unpack('<i',tx[:4])[0]):
    q=struct.unpack('<i',tx[4+4*i:8+4*i])[0]; nm=tx[q:q+8].split(b'\0')[0].decode(); c=struct.unpack('<h',tx[q+20:q+22])[0]; px=[]
    for j in range(c):
        pp=pn[struct.unpack('<h',tx[q+22+10*j+4:q+22+10*j+6])[0]]
        if pp in first: px+=patch(first[pp])
    texc[nm]=avg(px)
nz=lambda b:b.split(b'\0')[0].decode().upper()
V=rows('VERTEXES','<hh'); SE=rows('SECTORS','<hh8s8shhh'); SD=rows('SIDEDEFS','<hh8s8s8sh'); LD=rows('LINEDEFS','<hhhhhhh')
SG=rows('SEGS','<hhhhhh'); SS=rows('SSECTORS','<hh'); ND=rows('NODES','<hhhhhhhhhhhhHH'); TH=rows('THINGS','<hhhhh')
pals=[]
def col(c,light):
    f=min(1.0,0.35+light/255*0.75); c=tuple(int(min(255,x*f*1.35))//12*12 for x in c)
    if c not in pals: pals.append(c)
    return pals.index(c)
sect=[]
for f,c,ft,ct,lt,sp,tg in SE:
    fl=avg(first[nz(ft)]); ce=(70,80,95) if nz(ct)=='F_SKY1' else avg(first[nz(ct)])
    sect.append((f,c,col(fl,lt),col(ce,255 if nz(ct)=='F_SKY1' else lt),lt,int(nz(ct)=='F_SKY1')))
segs=[]
for a,b,ang,ln,side,off in SG:
    l=LD[ln]; sd=SD[l[5+side]]; o2=l[6-side]; front=sd[5]; back=SD[o2][5] if o2!=-1 else -1
    lt=SE[front][4]+(-16 if V[a][1]==V[b][1] else 16 if V[a][0]==V[b][0] else 0); T=[nz(x) for x in sd[2:5]]
    t=lambda x: col(texc.get(x,(90,90,90)),max(0,min(255,lt)))
    if back==-1: segs.append((a,b,front,-1,t(T[2]),0))
    elif SE[front][:2]==SE[back][:2] and SE[front][2:5]==SE[back][2:5]: segs.append((a,b,front,-2,0,0))
    else: segs.append((a,b,front,back,t(T[0]) if T[0]!='-' else 255,t(T[1]) if T[1]!='-' else 255))
open(sys.argv[3],'w').write("V=%r\nSEC=%r\nSEG=%r\nSS=%r\nND=%r\nTH=%r\nPAL=%r\n"%(V,sect,segs,SS,ND,TH,pals))
print(len(pals),'colours', sum(s[3]!=-2 for s in segs),'segs that matter')
