import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); W=g.W; bj=g.bj; EHT=g.EHT; q=0; hs=[]
while bj[q+W+4:q+W+6]==EHT and len(hs)<int(sys.argv[2]):
    hs.append(int.from_bytes(bj[q:q+W],'little')); q+=W+4+struct.unpack_from('<I',bj,q+W)[0]+4
print([(i,g.e.trace(i)[2]['class']) for i in hs])
