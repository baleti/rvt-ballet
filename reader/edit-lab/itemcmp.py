import sys,struct,collections; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]).template(int(sys.argv[2]))['item']; b=rvtgen.Gen(sys.argv[3]).template(int(sys.argv[4]))['item']
print(len(a),len(b))
def dbls(x):
    out=collections.Counter()
    for o in range(0,len(x)-7):
        v=struct.unpack_from('<d',x,o)[0]
        if v==v and 1e-4<abs(v)<1e4: out[round(v,6)]+=1
    return out
A,B=dbls(a),dbls(b)
print('only in Revit',sorted([(v,n) for v,n in (B-A).items()])[:60])
print('only in mine',sorted([(v,n) for v,n in (A-B).items()])[:60])
