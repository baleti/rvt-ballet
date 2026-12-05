import sys,struct,os; sys.path.insert(0,'~/rvt-research/write-lab')
os.environ['PART']=sys.argv[2]
import rvtgen_e as R
g=R.Gen(sys.argv[1]); T=g.template(int(sys.argv[3]))
for n,o,e,v in T['log']:
    if n in ('FamilyInstance.m_subInstTable','FamilyInstance.m_refs','InsertableInst.m_hostId','FamilyInstance.m_superInstanceId','FamilyInstance.m_ownerElemId','FamilyInstance.m_pCurveDriver','FamilyInstance.m_posRelToGrid','Element.m_constrInfo','FamilyInstance.m_masterSymbolId'): print(n,str(v)[:100])
print('hdr parents', [ (n,str(v)[:80]) for n,o,e,v in T['hlog'] if 'Parents' in n])
