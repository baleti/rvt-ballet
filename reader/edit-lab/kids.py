import sys,struct,os; sys.path.insert(0,'~/rvt-research/write-lab')
os.environ['PART']=sys.argv[2]
import rvtgen_e as R
g=R.Gen(sys.argv[1])
for tid in map(int,sys.argv[3:]):
    T=g.template(tid); print(tid,T['cls'],len(T['rec']),len(T['hdr']))
    for n,o,e,v in T['hlog']:
        if 'Parents' in n and 'EID' in str(v): print('  hdr',n,str(v)[:100])
    ids=[(n,struct.unpack_from('<Q',T['rec'],o)[0]) for n,o,e,v in T['log'] if e-o==8 and n.endswith(('m_ownerElemId','m_superInstanceId','m_hostId','m_masterSymbolId'))]
    print('  rec refs',ids)
