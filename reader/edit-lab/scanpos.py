import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]); b=rvtgen.Gen(sys.argv[2]); tid=int(sys.argv[3]); ox,oy,nx,ny=map(float,sys.argv[4:8])
A=a.template(tid); B=b.template(tid)
def occ(buf,v): 
    p=struct.pack('<d',v); r=[];k=-1
    while True:
        k=buf.find(p,k+1)
        if k<0: return r
        r.append(k)
for key in ('hdr','rec','item','row'):
    print(key,'old x',occ(A[key],ox),'old y',occ(A[key],oy),'| new x',occ(B[key],nx),'new y',occ(B[key],ny))
# near-equal scan: doubles in item that differ by approx dx/dy
dx,dy=nx-ox,ny-oy; 
for key in ('hdr','item'):
    n=0
    for o in range(0,len(A[key])-7):
        v=struct.unpack_from('<d',A[key],o)[0]
        if abs(v-ox)<400 and v==v and abs(v)>1e-3 and abs(v-ox)<1e-6*0+3: n+=1
    print(key,'doubles within 3ft of old x:',n)
print([ (n,o,e,v) for n,o,e,v in A['hlog'] if 'Box' in n or 'box' in n or 'Outline' in n][:10])
