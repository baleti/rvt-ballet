#!/usr/bin/env python3
"""fit_len.py YEAR FEAT1:LEN1a:LEN1b FEAT2:LEN2a:LEN2b ... : linearity check of a one-parameter shape across several rosette pairs.
Each FEAT gives base (length a) and var (length b). For the common elements of all pairs and every 8-byte double offset in rec/item/hdr whose value changes with length,
fit value = c0 + c1*length (least squares over all lengths); report the number of offsets fitted to 1e-7, those not, and records whose size differs."""
import sys,os,struct,numpy as np; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen
y=sys.argv[1]; R=os.path.expanduser('~/rvt-research'); pts=[]
for spec in sys.argv[2:]:
    f,a,b=spec.split(':')
    for tag,L in (('base',float(a)),('var',float(b))): pts.append((L,rvtgen.Gen('%s/rosetta/%s_%s_%s.rte'%(R,y,f,tag)),f,tag))
def ids(f,tag): return {int(l.split('\t')[1]) for l in open('%s/gt_geom/%s_%s_%s.tsv'%(R,y,f,tag),errors='replace') if l.startswith('EL\t')}
common=set.intersection(*[ids(f,t) for L,g,f,t in pts]); print('lengths',[p[0] for p in pts],'common elements',len(common))
fit=bad=lensame=0; coef=[]; lendiff=[]; unexpl=[]
for i in sorted(common):
    try: T=[g.template(i) for L,g,f,t in pts]
    except Exception: continue
    for k in ('rec','item','hdr'):
        bl=[t.get(k) for t in T]
        if any(b is None for b in bl): continue
        if len({len(b) for b in bl})>1: lendiff.append((i,k,[len(b) for b in bl])); continue
        if len({bytes(b) for b in bl})==1: continue   # identical in all pairs: nothing depends on the length
        n=len(bl[0]); L=np.array([p[0] for p in pts])
        for o in range(0,n-7):
            v=np.array([struct.unpack_from('<d',b,o)[0] for b in bl])
            if np.ptp(v)<1e-12 or not np.all(np.isfinite(v)) or np.max(np.abs(v))>1e6 or np.any((np.abs(v)<1e-6)&(v!=0)): continue
            A=np.c_[np.ones(len(L)),L]; s=np.linalg.lstsq(A,v,rcond=None)[0]
            if np.max(np.abs(A@s-v))<1e-7: fit+=1; coef.append((i,k,o,float(s[0]),float(s[1])))
            else: bad+=1; unexpl.append((i,k,o))
print('doubles linear in length:',fit,' not linear:',bad,' records with different sizes:',len(lendiff))
print('not linear (first 12):',unexpl[:12]); print('size differs (first 6):',lendiff[:6])

if os.environ.get('OUT'):
    import json; json.dump({'year':y,'specs':sys.argv[2:],'lengths':[p[0] for p in pts],'linear':coef,'nonlinear':unexpl},open(os.environ['OUT'],'w'))
