import sys, os, math, collections
sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet/solver'))
import spatial
S=spatial.Spatial(sys.argv[1]); c=collections.Counter(); ex=[]
for pl in S.plans_all:
    t=spatial._obj(S.f[pl.eid]['m_planTopology'])
    for s in t['m_segments']:
        i=s['m_info']; e=spatial._eid(s['m_key']['m_item']['m_linkInstOrHostId']); P=i['m_points']
        if S.cls.get(e)!='SWall': continue
        if len(P)!=2: c['curved']+=1; continue
        w=S.type_width(e)
        if w is None: c['nowidth']+=1; continue
        (x0,y0),(x1,y1)=P[0][:2],P[1][:2]; L=math.hypot(x1-x0,y1-y0); c0=0.5*(x0*y1-x1*y0); h=w/2
        q=h*h; ok=abs(c0+h*L-q-i["m_area"])<1e-6 and abs(c0-h*L+q-i["m_areaOnRight"])<1e-6
        k='ok' if ok else 'MISS'; c[k]+=1
        if not ok and len(ex)<3: ex.append((e,round(L,3),w,round(i['m_area']-c0,4),round(i['m_areaOnRight']-c0,4)))
print(os.path.basename(sys.argv[1]), dict(c), ex)
