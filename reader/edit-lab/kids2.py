import sys,struct,os; sys.path.insert(0,'~/rvt-research/write-lab')
os.environ['PART']=sys.argv[2]
import rvtgen_e as R
g=R.Gen(sys.argv[1]); inst=int(sys.argv[3])
for tid in map(int,sys.argv[4:]):
    T=g.template(tid)
    for n,o,e,v in T['hlog']:
        if n.startswith('ElementParents.m_') and 'EID' in str(v):
            ids=[int(x) for x in __import__('re').findall(r'EID\((\d+)\)',str(v))]; print(tid,T['cls'],n,len(ids),'contains instance' if inst in ids else '')
