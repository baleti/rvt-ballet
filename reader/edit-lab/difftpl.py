import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]); b=rvtgen.Gen(sys.argv[2])
for tid in map(int,sys.argv[3:]):
    A=a.template(tid); B=b.template(tid); print('== id',tid,A['cls'])
    for key in ('hdr','rec','item','row'):
        x,y=A[key],B[key]; print(key,len(x),len(y),'EQ' if x==y else 'DIFF')
        if len(x)!=len(y): continue
        i=0
        while i<len(x):
            if x[i]!=y[i]:
                j=i
                while j<len(x) and (x[j]!=y[j] or j-i<8 and j<len(x)): 
                    if x[j]==y[j] and j-i>=8: break
                    j+=1
                o=i&~7 if False else i
                s=''
                if i+8<=len(x):
                    dx=struct.unpack_from('<d',x,i)[0]; dy=struct.unpack_from('<d',y,i)[0]; s=' as double %r -> %r (d=%r)'%(dx,dy,dy-dx)
                print('  off',i,x[i:i+8].hex(),'->',y[i:i+8].hex(),s); i+=8
            else: i+=1
