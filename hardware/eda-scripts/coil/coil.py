import math, sys
def G(z,d): return z*math.asinh(z/d)-math.sqrt(z*z+d*d)
def spiral(W,H,p,N):
    # Start au\u00dferer Ecke (0,0); N Windungen nach innen; Segmentliste [(x1,y1,x2,y2)]
    pts=[(0,0)]; x,y=0,0; w,h=W,H
    dirs=[(1,0),(0,1),(-1,0),(0,-1)]
    lens=[]; 
    # Spirale: Laengen W,H,W-p,H-p,W-2p,H-2p,...
    segs=[]; k=0
    cw,ch=W,H
    for i in range(4*N):
        d=dirs[i%4]
        if i%4==0 and i>0: pass
        L = (W-(i//2)*p) if i%2==0 else (H-((i+1)//2)*p)
        L = (W - ((i+1)//2)*p) if i%2==0 else (H - (i//2)*p)
        if i==0: L=W
        if i==1: L=H
        if i==2: L=W-p
        if i==3: L=H-p
        if i>=4:
            L = (W - ((i+1)//2)*p) if i%2==0 else (H - ((i+1)//2)*p + 0)
        nx,ny=x+d[0]*L,y+d[1]*L
        segs.append((x,y,nx,ny)); x,y=nx,ny
    return segs
def spiral2(W,H,p,N):
    # Rechteck-Spirale: Seitenlaengen W,H,W-p,H-p,W-2p,H-2p ...
    segs=[]; x,y=0.0,0.0
    dirs=[(1,0),(0,1),(-1,0),(0,-1)]
    for i in range(4*N-1):
        d=dirs[i%4]
        if i%2==0: L=W-(i//2)*p       # horizontale Seite
        else: L=H-((i+1)//2)*p+0.0    # vertikale Seite
        if i==0: L=W
        # korrekt: Seitenfolge: W, H, W-p, H-p, W-2p, H-2p ...
        L = (W-(i//2)*p) if i%2==0 else (H-(i//2)*p)
        L = W-(i//2)*p if i%2==0 else H-((i-1)//2)*p
        nx,ny=x+d[0]*L,y+d[1]*L
        segs.append((x,y,nx,ny)); x,y=nx,ny
    return segs
def inductance(segs,w=0.5,t=0.035):
    gmd=0.2235*(w+t)
    # in horizontal/vertikale Gruppen
    n=len(segs); tot=0.0
    for i in range(n):
        x1,y1,x2,y2=segs[i]; hi=abs(y1-y2)<1e-9
        for j in range(n):
            u1,v1,u2,v2=segs[j]; hj=abs(v1-v2)<1e-9
            if hi!=hj: continue
            if hi:
                a1,b1,s1=(x1,x2,1) if x2>=x1 else (x2,x1,-1); a2,b2,s2=(u1,u2,1) if u2>=u1 else (u2,u1,-1); d=abs(y1-v1)
            else:
                a1,b1,s1=(y1,y2,1) if y2>=y1 else (y2,y1,-1); a2,b2,s2=(v1,v2,1) if v2>=v1 else (v2,v1,-1); d=abs(x1-u1)
            if i==j or d<1e-9: d=gmd
            m=G(b1-a2,d)+G(a1-b2,d)-G(a1-a2,d)-G(b1-b2,d)
            tot+=s1*s2*m
    return tot*1e-7*1e-3   # mm -> m: Faktor 1e-3 (Laengen in mm), Ergebnis in H
def length(segs): return sum(abs(a-c)+abs(b-d) for a,b,c,d in segs)
for (W,H) in [(81.0,50.0),(78.0,47.0)]:
  for w,s in [(0.5,0.4),(0.4,0.4),(0.3,0.3)]:
    p=w+s
    for N in range(2,8):
        sg=spiral2(W,H,p,N)
        L=inductance(sg,w)
        ln=length(sg)
        R=1.72e-8*ln*1e-3/(w*1e-3*35e-6)
        print(f"outer {W}x{H} w={w} s={s} N={N}: L={L*1e6:.2f} uH  len={ln:.0f}mm  Rdc={R:.2f} ohm  innerdim={W-(2*N-1)*p+0:.1f}x{H-(2*N-1)*p:.1f}")
