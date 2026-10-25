import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
e=wledit.Editor(sys.argv[1]); m=e.m; W=m.IDW; pn=list(m.parts)[0]; bj=m.parts[pn]['joined']; EHT=struct.pack('<H',m.sch.by['ElementHeader']+12)
q=0
while bj[q+W+4:q+W+6]==EHT: q+=W+4+struct.unpack_from('<I',bj,q+W)[0]+4
print('hdr end',q); print(bj[q-12:q+100].hex(' '))
for k in range(6):
    A=struct.unpack_from('<I',bj,q-4)[0]; i=int.from_bytes(bj[q:q+8],'little'); L=struct.unpack_from('<I',bj,q+8+4)[0]; print(k,A,i,L,bj[q+16:q+18].hex()); q+=16+L
