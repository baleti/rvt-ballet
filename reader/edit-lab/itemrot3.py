import sys,struct,math; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]).template(606069)['item']; b=rvtgen.Gen(sys.argv[2]).template(606069)['item']
SH=-357; o=8104; out=[]
while o+8<=len(a) and o+SH+8<=len(b):
    p=struct.unpack_from('<d',a,o)[0]; q=struct.unpack_from('<d',b,o+SH)[0]
    if p==p and q==q and abs(p)<1e4 and abs(q)<1e4 and abs(p-q)>1e-9: out.append((o,round(p,5),round(q,5)))
    o+=8
print(len(out)); 
for r in out: print(r)
