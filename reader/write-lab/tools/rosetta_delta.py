#!/usr/bin/env python3
"""rosetta_delta.py YEAR FEATURE [LEN]: base vs var rosetta of a one-parameter feature: for every element id present in both files (ids come from the gt_geom EL rows)
list the 8-byte doubles that differ in rec/item/hdr with base, var and (var-base)/LEN, and elements whose record length differs. Shows which numbers move with the parameter."""
import sys,os,struct; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
import rvtgen
y,feat=sys.argv[1:3]; LEN=float(sys.argv[3]) if len(sys.argv)>3 else 1.0
R=os.path.expanduser('~/rvt-research'); gb=rvtgen.Gen('%s/rosetta/%s_%s_base.rte'%(R,y,feat)); gv=rvtgen.Gen('%s/rosetta/%s_%s_var.rte'%(R,y,feat))
def ids(tag): return [int(l.split('\t')[1]) for l in open('%s/gt_geom/%s_%s_%s.tsv'%(R,y,feat,tag),errors='replace') if l.startswith('EL\t')]
ib,iv=set(ids('base')),set(ids('var')); new=sorted(ib&iv)
print('elements base %d var %d common %d only_var %s'%(len(ib),len(iv),len(new),sorted(iv-ib)[:10]))
for i in new:
    try: tb=gb.template(i); tv=gv.template(i)
    except Exception as e: continue
    for k in ('rec','item','hdr'):
        a,b=tb.get(k),tv.get(k)
        if a is None or b is None: continue
        if len(a)!=len(b): print(i,k,'LEN',len(a),len(b)); continue
        ch=[]
        for o in range(0,len(a)-7):
            x=struct.unpack_from('<d',a,o)[0]; z=struct.unpack_from('<d',b,o)[0]
            if x!=z and abs(x)<1e6 and abs(z)<1e6 and x==x and z==z and (abs(x)>1e-6 or abs(z)>1e-6) and (x==0 or abs(x)>1e-6) and (z==0 or abs(z)>1e-6): ch.append((o,x,z))   # skip denormal junk from non-double bytes
        if ch: print(i,k,len(ch),'doubles changed; first:',[(o,round(x,4),round(z,4),round((z-x)/LEN,4)) for o,x,z in ch[:6]])
