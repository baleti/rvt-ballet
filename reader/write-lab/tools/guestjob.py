#!/usr/bin/env python3
"""tools/guestjob.py YEAR GUESTFILE JOB.cs OUTDIR [KEY=VAL ...] : run a read-only job on a file that already exists in the guest (e.g. Revit Samples); extra KEY=VAL replace __KEY__ in the job; fetches C:/wl/out/<tag>/ into OUTDIR"""
import sys,os,re; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
year,gf,cs,out=int(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4]; kv=dict(a.split('=',1) for a in sys.argv[5:])
tag='gj_'+re.sub(r'\W','_',os.path.basename(cs))[:24]+'_'+str(year)
src=open(cs).read().replace('__FILE__',gf).replace('__TAG__',tag)
for k,v in kv.items(): src=src.replace('__%s__'%k,v)
os.makedirs(out,exist_ok=True)
with guest.vmlock():
    p=guest.fresh(year); o=guest.run_job(year,p,src,tag,2400); print(o[-1500:]); open(out+'/job.log','w').write(o)
    guest.get('C:/wl/out/'+tag,out); guest.down(year)
