#!/usr/bin/env python3
"""fit_beams.py YEAR LOGNAME : fit the beam record(s) of rosetta <year>_beams12_base (12 beams, varied length/direction on Level 1, z 10) -> files/beamfit_<year>.json"""
import sys,os,re,json,math; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen,fitgen
Y=int(sys.argv[1]); log=open(os.path.expanduser('~/rvt-research/write-lab/pipeline/logs/'+sys.argv[2])).read()
B0=[(0,200,4,0),(0,210,7.5,0),(0,220,12,0),(0,230,20,0),(0,240,33,0),(0,250,60,0),(100,200,-15,0),(100,210,0,15),(100,230,0,-22),(100,260,9,12),(120,260,-18,24),(140,200,0,40)]
import rosetta_features as RF
B=[tuple(float(v) for v in m.split(',')) for m in re.findall(r'new double\[\]\{([^}]*)\}',RF.F[os.environ.get('BROS','beams12')][1])]
line=[l for l in log.splitlines() if l.startswith(os.environ.get('BROS','beams12')+' base created')][0]
ids=[int(m) for m in re.findall(r' B\d+=(\d+)',line)]
g=rvtgen.Gen(os.path.expanduser('~/rvt-research/rosetta/%d_%s_base.rte'%(Y,os.environ.get('BROS','beams12'))))
Ts=[g.template(i) for i in ids]
print('cls',Ts[0]['cls'],{k:[len(t[k]) for t in Ts] for k in ('rec','hdr','item')})
feats=[]
for x,y,dx,dy in B:
    L=(dx*dx+dy*dy)**.5; feats.append({'1':1.0,'x0':x,'y0':y,'x1':x+dx,'y1':y+dy,'dx':dx,'dy':dy,'L':L,'adx':abs(dx),'ady':abs(dy),'ux':dx/L,'uy':dy/L,'mx':x+dx/2,'my':y+dy/2,'ang':math.atan2(dy,dx),'hL':L/2,'nL':-L})
out={}
for key in ('rec','hdr','item'):
    if len({len(t[key]) for t in Ts})!=1: out[key]={'lens':[len(t[key]) for t in Ts]}; continue
    r=fitgen.fit_samples([t[key] for t in Ts],feats,maxterms=3); out[key]=r
    print(key,len(r['found']) if r else r,'unexpl',len(r['unexpl']) if r else '',flush=True)
import struct
lv=[l for l in log.splitlines() if l.startswith(os.environ.get('BROS','beams12')+' var created')][0]; idv=[int(m) for m in re.findall(r' B\d+=(\d+)',lv)]
gv=rvtgen.Gen(os.path.expanduser('~/rvt-research/rosetta/%d_%s_var.rte'%(Y,os.environ.get('BROS','beams12')))); Tv=gv.template(idv[0]); zs={}
for key in ('rec','hdr','item'):
    a,b=Ts[0][key],Tv[key]
    if len(a)==len(b): zs[key]={o:(struct.unpack_from('<d',b,o)[0]-struct.unpack_from('<d',a,o)[0])/7.0 for o in range(0,len(a)-7) if a[o:o+8]!=b[o:o+8] and abs(struct.unpack_from('<d',b,o)[0]-struct.unpack_from('<d',a,o)[0]-7.0)<1e-6 or (a[o:o+8]!=b[o:o+8] and False)}
    else: zs[key]='len'
out['zslope7']=zs
json.dump(out,open(os.path.expanduser('~/rvt-research/write-lab/files/beamfit_%d%s.json'%(Y,os.environ.get('BSUF',''))),'w'),default=str)
