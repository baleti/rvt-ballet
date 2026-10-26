#!/usr/bin/env python3
"""tools/viewdxf_run.py YEAR LOCALFILE OUTDIR [VIEWNAMES|ALL] : run jobs/viewdxf.cs (per plan view DXF + elems.tsv) on a corpus file, then fetch every output file singly (directory gets return empty)."""
import sys,os,re; WL=os.path.expanduser('~/rvt-research/write-lab'); sys.path.insert(0,WL+'/campaign')
import guest
year,lf,out=int(sys.argv[1]),sys.argv[2],sys.argv[3]; views=sys.argv[4] if len(sys.argv)>4 else 'ALL'
gf='C:/wl/corp/'+os.path.basename(lf); tag='vd_'+re.sub(r'\W','_',os.path.basename(lf))[:20]+'_'+str(year)
src=open(WL+'/jobs/viewdxf.cs').read().replace('__FILE__',gf.replace('/','\\')).replace('__TAG__',tag).replace('__VIEWS__',views)
os.makedirs(out,exist_ok=True)
with guest.vmlock():
    guest.script('New-Item -ItemType Directory -Force C:/wl/corp | Out-Null; "ok"',60)
    guest.put(lf,gf,600)
    for it in range(8):
        p=guest.fresh(year); o=guest.run_job(year,p,src,tag,900); print(it,o[-300:]); open(out+'/job.log','a').write(o)
        if 'DONE' in o and 'left=0' in o: break
    names=guest.script('Get-ChildItem C:/wl/out/%s -File | ForEach-Object { $_.Name }'%tag,90).split()
    for n in names:
        ok=guest.get('C:/wl/out/%s/%s'%(tag,n),os.path.join(out,n),600); print(n,ok)
    guest.down(year)
