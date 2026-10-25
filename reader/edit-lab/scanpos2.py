import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]); b=rvtgen.Gen(sys.argv[2]); tid=int(sys.argv[3]); ox,oy=map(float,sys.argv[4:6])
A=a.template(tid); B=b.template(tid)
for key,lo in (('item',3),('hdr',3)):
    print(key,len(A[key]),len(B[key]))
    for o in range(0,len(A[key])-7):
        v=struct.unpack_from('<d',A[key],o)[0]
        if v==v and abs(v-ox)<3 and abs(v)>1e-3: print(' A',o,v,[round(struct.unpack_from('<d',A[key],o+8*k)[0],4) for k in range(-1,4) if o+8*k>=0])
    for o in range(0,len(B[key])-7):
        v=struct.unpack_from('<d',B[key],o)[0]
        if v==v and abs(v-(ox+10))<3 and abs(v)>1e-3: print(' B',o,v,[round(struct.unpack_from('<d',B[key],o+8*k)[0],4) for k in range(-1,4) if o+8*k>=0])
