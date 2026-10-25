import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]); b=rvtgen.Gen(sys.argv[3]); ta,tb=int(sys.argv[2]),int(sys.argv[4]); DX,DY=float(sys.argv[5]),float(sys.argv[6])
A=a.template(ta); B=b.template(tb)
for key in ('hdr','rec','item','row'):
    x,y=A[key],B[key]; print(key,len(x),len(y))
    if len(x)!=len(y): continue
    cx=cy=oth=0; offs=[]
    for o in range(len(x)-7):
        if x[o:o+8]!=y[o:o+8]:
            p=struct.unpack_from('<d',x,o)[0]; q=struct.unpack_from('<d',y,o)[0]
            if p==p and q==q and abs(q-p-DX)<1e-6: cx+=1; offs.append(('x',o))
            elif p==p and q==q and abs(q-p-DY)<1e-6: cy+=1; offs.append(('y',o))
            elif o<8+28 : pass
            else: oth+=1
    print('  x-shifted',cx,'y-shifted',cy,'other differing 8-byte windows',oth)
