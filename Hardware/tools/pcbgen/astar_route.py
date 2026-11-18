import pcbnew, math, heapq, sys
f=sys.argv[1]; ref=sys.argv[2]; padn=sys.argv[3]
W=float(sys.argv[4]); CLR=float(sys.argv[5]); VIA=0.8; VDR=0.4
if len(sys.argv)>7: VIA,VDR=float(sys.argv[6]),float(sys.argv[7])   # optional via size and drill (default 0.8/0.4, power)
b=pcbnew.LoadBoard(f)
u=[x for x in b.GetFootprints() if x.GetReference()==ref][0]
pad=[p for p in u.Pads() if p.GetNumber()==padn][0]
net=pad.GetNetCode()
G=0.1
px,py=pcbnew.ToMM(pad.GetPosition().x),pcbnew.ToMM(pad.GetPosition().y)
import os
WIN=float(os.environ.get("ASTAR_WIN","25"))     # search window half size, mm (the other end may be farther)
X0,X1,Y0,Y1=px-WIN,px+WIN,py-WIN,py+WIN
NX,NY=int((X1-X0)/G)+1,int((Y1-Y0)/G)+1
LAY=[pcbnew.F_Cu,pcbnew.B_Cu]
blocked=[[bytearray(NY) for _ in range(NX)] for _ in LAY]
goal=[[bytearray(NY) for _ in range(NX)] for _ in LAY]
def mark(arr,layer_idx,shape_fn,bbox,inflate):
    x0,y0,x1,y1=bbox
    i0=max(0,int((x0-inflate-X0)/G)); i1=min(NX-1,int((x1+inflate-X0)/G)+1)
    j0=max(0,int((y0-inflate-Y0)/G)); j1=min(NY-1,int((y1+inflate-Y0)/G)+1)
    for i in range(i0,i1+1):
        x=X0+i*G
        for j in range(j0,j1+1):
            y=Y0+j*G
            if shape_fn(x,y)<=inflate: arr[layer_idx][i][j]=1
def segdist(ax,ay,bx,by,x,y):
    dx,dy=bx-ax,by-ay; L=dx*dx+dy*dy
    t=0 if L==0 else max(0,min(1,((x-ax)*dx+(y-ay)*dy)/L))
    return math.hypot(x-(ax+t*dx),y-(ay+t*dy))
def boxdist(cx,cy,hw,hh,ang,x,y):
    c,s=math.cos(ang),math.sin(ang); lx=(x-cx)*c+(y-cy)*s; ly=-(x-cx)*s+(y-cy)*c
    return math.hypot(max(abs(lx)-hw,0),max(abs(ly)-hh,0))
for t in b.GetTracks():
    if t.GetClass()=="PCB_TRACK":
        ax,ay,bx,by=[pcbnew.ToMM(v) for v in (t.GetStart().x,t.GetStart().y,t.GetEnd().x,t.GetEnd().y)]
        hw=pcbnew.ToMM(t.GetWidth())/2; li=LAY.index(t.GetLayer()) if t.GetLayer() in LAY else None
        if li is None: continue
        fn=lambda x,y,ax=ax,ay=ay,bx=bx,by=by,hw=hw: segdist(ax,ay,bx,by,x,y)-hw
        arr=goal if t.GetNetCode()==net else blocked
        mark(arr,li,fn,(min(ax,bx)-hw,min(ay,by)-hw,max(ax,bx)+hw,max(ay,by)+hw),(0 if arr is goal else CLR+W/2))
    else:
        vx,vy=pcbnew.ToMM(t.GetPosition().x),pcbnew.ToMM(t.GetPosition().y); r=pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu))/2
        fn=lambda x,y,vx=vx,vy=vy,r=r: math.hypot(x-vx,y-vy)-r
        for li in (0,1):
            arr=goal if t.GetNetCode()==net else blocked
            mark(arr,li,fn,(vx-r,vy-r,vx+r,vy+r),(0 if arr is goal else CLR+W/2))
for fp in b.GetFootprints():
    for p in fp.Pads():
        cx,cy=pcbnew.ToMM(p.GetPosition().x),pcbnew.ToMM(p.GetPosition().y)
        if abs(cx-px)>WIN+2 or abs(cy-py)>WIN+2: continue
        bb=p.GetBoundingBox(); hw,hh=pcbnew.ToMM(bb.GetWidth())/2,pcbnew.ToMM(bb.GetHeight())/2
        cx,cy=pcbnew.ToMM(bb.GetCenter().x),pcbnew.ToMM(bb.GetCenter().y); ang=0
        th=p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH,pcbnew.PAD_ATTRIB_NPTH)
        lays=[0,1] if th else [li for li,l in enumerate(LAY) if p.IsOnLayer(l)]
        fn=lambda x,y,cx=cx,cy=cy,hw=hw,hh=hh: boxdist(cx,cy,hw,hh,0,x,y)
        r=max(hw,hh)
        for li in lays:
            if fp.GetReference()==ref and p.GetNumber()==padn: continue
            if p.GetNetCode()==net and p.GetNetCode()!=0: mark(goal,li,fn,(cx-r,cy-r,cx+r,cy+r),0)
            else: mark(blocked,li,fn,(cx-r,cy-r,cx+r,cy+r),CLR+W/2)
# edge / keepouts ignored here (area is interior); check later with DRC
start=(int(round((px-X0)/G)),int(round((py-Y0)/G)),1 if pad.IsOnLayer(pcbnew.B_Cu) else 0)
for li in (0,1):
    pass
# allow start cells
sx,sy,sl=start
D={start:0}; prev={}; pq=[(0,start)]
viacost=4.0; viar=VIA/2+CLR
def via_ok(i,j):
    k=int(viar/G)+1
    for di in range(-k,k+1):
        for dj in range(-k,k+1):
            if math.hypot(di*G,dj*G)<=VIA/2+CLR-W/2:
                ii,jj=i+di,j+dj
                if not(0<=ii<NX and 0<=jj<NY): return False
                if blocked[0][ii][jj] or blocked[1][ii][jj]: return False
    return True
found=None
while pq:
    d,(i,j,l)=heapq.heappop(pq)
    if d>D.get((i,j,l),1e9): continue
    if goal[l][i][j] and (i,j,l)!=start and math.hypot((i-sx)*G,(j-sy)*G)>0.8: found=(i,j,l); break
    for di,dj in ((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
        ii,jj=i+di,j+dj
        if not(0<=ii<NX and 0<=jj<NY): continue
        near_start=math.hypot((ii-sx)*G,(jj-sy)*G)<0.9 and l==sl
        if blocked[l][ii][jj] and not near_start: continue
        nd=d+math.hypot(di,dj)*G
        if nd<D.get((ii,jj,l),1e9): D[(ii,jj,l)]=nd; prev[(ii,jj,l)]=(i,j,l); heapq.heappush(pq,(nd,(ii,jj,l)))
    ol=1-l
    if (not blocked[ol][i][j]) and via_ok(i,j):
        nd=d+viacost
        if nd<D.get((i,j,ol),1e9): D[(i,j,ol)]=nd; prev[(i,j,ol)]=(i,j,l); heapq.heappush(pq,(nd,(i,j,ol)))
if not found:
    print("NO PATH, explored",len(D))
    for l in (0,1):
        print("layer",l)
        for jj in range(sy+12,sy-13,-2):
            print("".join(("S" if (ii,jj)==(sx,sy) else ("#" if blocked[l][ii][jj] else ("g" if goal[l][ii][jj] else ("o" if (ii,jj,l) in D else ".")))) for ii in range(sx-30,sx+31,1)))
    sys.exit(1)
path=[found]
while path[-1]!=start: path.append(prev[path[-1]])
path.reverse()
# simplify to corner points
pts=[path[0]]
for k in range(1,len(path)-1):
    a,bq,c=path[k-1],path[k],path[k+1]
    if a[2]!=c[2] or (bq[0]-a[0],bq[1]-a[1])!=(c[0]-bq[0],c[1]-bq[1]): pts.append(bq)
pts.append(path[-1])
print("path len %.2f mm, corners %d"%(D[found],len(pts)))
toV=lambda i,j: pcbnew.VECTOR2I(pcbnew.FromMM(X0+i*G),pcbnew.FromMM(Y0+j*G))
# first point: snap exactly to pad centre
nets=b.FindNet(pad.GetNetname())
prevp=pad.GetPosition(); prevl=start[2]
for (i,j,l) in pts[1:]:
    q=toV(i,j)
    if l!=prevl:
        v=pcbnew.PCB_VIA(b); v.SetPosition(prevp); v.SetWidth(pcbnew.FromMM(VIA)); v.SetDrill(pcbnew.FromMM(VDR)); v.SetNet(nets); b.Add(v)
        prevl=l; 
        if q==prevp: continue
    if q!=prevp:
        t=pcbnew.PCB_TRACK(b); t.SetStart(prevp); t.SetEnd(q); t.SetWidth(pcbnew.FromMM(W)); t.SetLayer(LAY[l]); t.SetNet(nets); b.Add(t)
    prevp=q
b.Save(f); print("saved")
