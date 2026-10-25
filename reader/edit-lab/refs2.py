import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); T=g.template(int(sys.argv[2]))
for n,o,e,v in T['log']:
    if n in ('Element.m_assocLevelId','Element.m_createdPhaseId','Element.m_demolishedPhaseId','VWall.m_WallAttributesId','Element.m_workset','Element.m_designOptionId') or 'orkset' in n or 'Phase' in n: print(n,o,struct.unpack_from('<Q',T['rec'],o)[0] if e-o==8 else v)
