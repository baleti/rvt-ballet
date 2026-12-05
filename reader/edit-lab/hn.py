import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import os; os.environ['PART']=sys.argv[2]
import rvtgen_e as R
g=R.Gen(sys.argv[1]); T=g.template(int(sys.argv[3]))
for n,o,e,v in T['hlog']:
    if 'Element' in n and 'Parents' not in n or 'art' in n or 'orkset' in n: print(n,o,e,T['hdr'][o:e][:12].hex())
print(len(g.e.m.parts),{k:len(v['joined']) for k,v in g.e.m.parts.items()})
