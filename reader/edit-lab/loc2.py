import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); W=g.W; bj=g.bj
for tid in map(int,sys.argv[2:]):
    L=g.locate(tid); print(tid,'hdr',L['hdr'],'rec',L['rec'],'zone',L['zone'][:3], 'of',len(bj))
# first 6 headers' ids and first 6 records' ids
EHT=g.EHT; q=0; ids=[]
while bj[q+W+4:q+W+6]==EHT and len(ids)<6: ids.append(int.from_bytes(bj[q:q+W],'little')); q+=W+4+struct.unpack_from('<I',bj,q+W)[0]+4
print('first header ids',ids)
