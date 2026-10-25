import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]).template(606069)['item']; b=rvtgen.Gen(sys.argv[2]).template(606069)['item']
import difflib
sm=difflib.SequenceMatcher(None,a,b,autojunk=False)
ops=[o for o in sm.get_opcodes() if o[0]!='equal']
print(len(a),len(b),len(ops),'ops')
for tag,i0,i1,j0,j1 in ops[60:200]:
    fa=struct.unpack_from('<d',a,i0)[0] if i0+8<=len(a) else None; fb=struct.unpack_from('<d',b,j0)[0] if j0+8<=len(b) else None
    print(tag,i0,i1-i0,j0,j1-j0,'|',a[i0:i1][:16].hex(),'=>',b[j0:j1][:16].hex(), fa, fb)
