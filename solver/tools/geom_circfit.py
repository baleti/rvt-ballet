import sys, os, math, collections
sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet/solver'))
import spatial
from shapely.geometry import Polygon
S=spatial.Spatial(sys.argv[1]); c=collections.Counter(); ex=[]
def hw(e):
    k=S.cls.get(e)
    if k=='SWall': w=S.type_width(e); return None if w is None else w/2
    if k=='CurveElem': return 0.0
    return None
for pl in S.plans_all:
    for area,env,sides,cid in pl.circuits:
        if area<=0: continue
        lines=[]; bad=False
        for s in sides:
            it=s['m_item']; e=spatial._eid(it['m_linkInstOrHostId']); si=int(s['m_subIndex']); si=si-(1<<32) if si>=1<<31 else si
            p=pl.seg.get((e,spatial._lref(it),int(s['m_majorIndex']),si if si>=0 else -si-1)); h=hw(e)
            if p is None or h is None or len(p)!=2: bad=True; break
            a,b=(p[0],p[1]) if si>=0 else (p[1],p[0])
            L=math.hypot(b[0]-a[0],b[1]-a[1])
            if L<1e-12: continue
            nx,ny=-(b[1]-a[1])/L,(b[0]-a[0])/L   # left normal; circuit ccw => interior on left
            lines.append(((a[0]+h*nx,a[1]+h*ny),(b[0]+h*nx,b[1]+h*ny)))
        if bad or len(lines)<3: c['skip']+=1; continue
        # merge collinear consecutive, intersect consecutive lines
        pts=[]
        for k in range(len(lines)):
            (p1,p2),(p3,p4)=lines[k-1],lines[k]
            d=(p2[0]-p1[0])*(p4[1]-p3[1])-(p2[1]-p1[1])*(p4[0]-p3[0])
            if abs(d)<1e-12:
                pts.append(p3) if math.hypot(p2[0]-p3[0],p2[1]-p3[1])<1e-9 else (pts.append(p2),pts.append(p3)); continue
            t=((p3[0]-p1[0])*(p4[1]-p3[1])-(p3[1]-p1[1])*(p4[0]-p3[0]))/d
            pts.append((p1[0]+t*(p2[0]-p1[0]),p1[1]+t*(p2[1]-p1[1])))
        A=Polygon(pts).area
        ok=abs(A-area)<1e-6*max(1,area); c['ok' if ok else 'MISS']+=1
        if not ok and len(ex)<6: ex.append((pl.eid,cid,round(area,6),round(A,6)))
print(os.path.basename(sys.argv[1]), dict(c), ex)
