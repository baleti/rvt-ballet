import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
g=rvtgen.Gen(sys.argv[1]); W=g.W; bj=g.bj; EHT=g.EHT; q=0; k=0; target=int(sys.argv[2]); hs=[]
while bj[q+W+4:q+W+6]==EHT:
    i=int.from_bytes(bj[q:q+W],'little'); hs.append(i); q+=W+4+struct.unpack_from('<I',bj,q+W)[0]+4
pos=hs.index(target); print('header index',pos,'of',len(hs)); print(hs[max(0,pos-8):pos+8])
# record order
q=len(bj)  # find record ids order via locate for neighbours
cls=lambda i: g.e.trace(i)[2]['class']
print([ (i,cls(i)) for i in hs[max(0,pos-6):pos+7]])
