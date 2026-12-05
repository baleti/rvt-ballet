import sys,re,os; sys.path.insert(0,'~/rvt-research/write-lab')
os.environ['PART']=sys.argv[2]
import rvtgen_e as R
g=R.Gen(sys.argv[1])
for tid in map(int,sys.argv[3:]):
    T=g.template(tid); print(tid,T['cls'])
    for n,o,e,v in T['hlog']:
        if n.startswith('ElementParents.m_') and 'EID' in str(v): print('  ',n,sorted(int(x) for x in re.findall(r'EID\((\d+)\)',str(v))))
