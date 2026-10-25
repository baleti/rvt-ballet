#!/usr/bin/env python3
"""tools/probe_run.py YEAR LOCALFILE OUTDIR VIEWS ELEMS : push a corpus file to the guest (C:/wl/corp/) and run jobs/elemprobe.cs read-only on it"""
import sys,os,re; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
year,lf,out,views,elems=int(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5]
job=os.environ.get('PROBE_JOB','elemprobe.cs')
gf='C:/wl/corp/'+os.path.basename(lf); tag='ep_'+re.sub(r'\W','_',os.path.basename(lf))[:20]+'_'+str(year)
src=open(WL+'/jobs/'+job).read().replace('__FILE__',gf.replace('/','\\')).replace('__TAG__',tag).replace('__VIEWS__',views).replace('__ELEMS__',elems).replace('__FAMS__',views).replace('__IDS__',elems)
os.makedirs(out,exist_ok=True)
with guest.vmlock():
    guest.script('New-Item -ItemType Directory -Force C:/wl/corp | Out-Null; "ok"',60)
    guest.put(lf,gf,600)
    p=guest.fresh(year); o=guest.run_job(year,p,src,tag,2400); print(o[-1500:]); open(out+'/job.log','w').write(o)
    guest.get('C:/wl/out/'+tag,out); guest.down(year)
