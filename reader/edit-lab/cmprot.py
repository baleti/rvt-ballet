import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]).template(606069); b=rvtgen.Gen(sys.argv[2]).template(606069)
for n,o,e,v in a['log']:
    if n in('FamilyInstance.m_RefDir','FamilyInstance.m_zAxis','Trf.m_3x3','Trf.m_or','FamilyInstance.m_instOrigin'):
        o2=[x for x in b['log'] if x[0]==n][0]; print(n,[round(x,6) for x in struct.unpack_from('<%dd'%((e-o)//8),a['rec'],o)],'|',[round(x,6) for x in struct.unpack_from('<%dd'%((o2[2]-o2[1])//8),b["rec"],o2[1])])
ha={n:(o,e) for n,o,e,_ in a['hlog']}['Outline.m_minmax']; hb={n:(o,e) for n,o,e,_ in b['hlog']}['Outline.m_minmax']
print('outline',[round(x,4) for x in struct.unpack_from('<6d',a['hdr'],ha[0])],'|',[round(x,4) for x in struct.unpack_from('<6d',b['hdr'],hb[0])])
