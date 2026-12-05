import sys, os, collections
sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet/solver'))
import spatial
S=spatial.Spatial(sys.argv[1]); c=collections.Counter(); ex=[]
for pl in S.plans_all:
    t=spatial._obj(S.f[pl.eid]['m_planTopology'])
    for cc in t['m_circuits']:
        env=cc['m_envelope']['m_corners']; xs=[]; ys=[]; ok=True
        for s in cc['m_sides']:
            it=s['m_item']; e=spatial._eid(it['m_linkInstOrHostId']); si=int(s['m_subIndex']); si=si-(1<<32) if si>=1<<31 else si
            p=pl.seg.get((e,spatial._lref(it),int(s['m_majorIndex']),si if si>=0 else -si-1))
            if p is None: ok=False; break
            xs+=[q[0] for q in p]; ys+=[q[1] for q in p]
        if not ok or not xs: c['unres']+=1; continue
        straight=all(len(pl.seg.get((spatial._eid(s['m_item']['m_linkInstOrHostId']),spatial._lref(s['m_item']),int(s['m_majorIndex']),(lambda v:v if v>=0 else -v-1)(int(s['m_subIndex'])-(1<<32) if int(s['m_subIndex'])>=1<<31 else int(s['m_subIndex']))),[0,0]))==2 for s in cc['m_sides'])
        b=[[min(xs),min(ys)],[max(xs),max(ys)]]
        m=max(abs(b[i][j]-env[i][j]) for i in range(2) for j in range(2))
        k=('ok' if m<1e-9 else 'MISS')+('' if straight else '_curved')
        c[k]+=1
        if m>=1e-9 and len(ex)<4: ex.append((pl.eid,round(m,4),cc['m_area']))
print(os.path.basename(sys.argv[1]), dict(c), ex)
