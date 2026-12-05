#!/usr/bin/env python3
"""test_beamfit.py YEAR LOGNAME : regenerate each beam12 sample's rec/hdr/item from sample 0's bytes + files/beamfit_<year>.json and count differing bytes vs Revit's (ids/stale values expected)"""
import sys,os,re,json,math,struct; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen
Y=int(sys.argv[1]); log=open(os.path.expanduser('~/rvt-research/write-lab/pipeline/logs/'+sys.argv[2])).read()
import rosetta_features as RF
B=[tuple(float(v) for v in m.split(',')) for m in re.findall(r'new double\[\]\{([^}]*)\}',RF.F['beams12'][1])]
ids=[int(m) for m in re.findall(r' B\d+=(\d+)',[l for l in log.splitlines() if l.startswith('beams12 base created')][0])]
g=rvtgen.Gen(os.path.expanduser('~/rvt-research/rosetta/%d_beams12_base.rte'%Y)); T=[g.template(i) for i in ids]
fit=json.load(open('files/beamfit_%d.json'%Y)); hw=fit['bbox_rule']['hw']
def feats(x,y,dx,dy):
    L=math.hypot(dx,dy); return {'1':1.0,'x0':x,'y0':y,'x1':x+dx,'y1':y+dy,'dx':dx,'dy':dy,'L':L,'adx':abs(dx),'ady':abs(dy),'ux':dx/L,'uy':dy/L,'mx':x+dx/2,'my':y+dy/2,'ang':math.atan2(dy,dx),'hL':L/2,'nL':-L}
def gen(k,s):
    x,y,dx,dy=B[s]; f=feats(x,y,dx,dy); L=math.hypot(dx,dy); ux,uy=abs(dx)/L,abs(dy)/L
    bb=[min(x,x+dx)-hw*uy,min(y,y+dy)-hw*ux,max(x,x+dx)+hw*uy,max(y,y+dy)+hw*ux]; out={}
    for key in ('rec','hdr','item'):
        b=bytearray(T[k][key])
        for off,(fn,co) in (fit[key].get('found') or {}).items(): struct.pack_into('<d',b,int(off),sum(c*f[n] for n,c in zip(fn,co)))
        for j,o in enumerate(fit['bbox_rule'].get(key,[])): struct.pack_into('<d',b,o,bb[j%4])
        out[key]=bytes(b)
    return out
tot=0
for s in range(12):
    o=gen(0,s); d={k:sum(1 for a,b in zip(o[k],T[s][k]) if a!=b) for k in o}; tot+=sum(d.values()); print(s,B[s],d)
print('total differing bytes',tot)
o=gen(0,1)
for k in o: print(k,[i for i,(a,b) in enumerate(zip(o[k],T[1][k])) if a!=b])
