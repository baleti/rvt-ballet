import sys,struct,difflib; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
a=rvtgen.Gen(sys.argv[1]); b=rvtgen.Gen(sys.argv[2])
def show(v): s=repr(v); return s if len(s)<110 else s[:110]+'..'
for tid in map(int,sys.argv[3:]):
    A=a.template(tid); B=b.template(tid); print('== id',tid,A['cls'])
    for key,lk in (('rec','log'),('hdr','hlog')):
        la,lb=A[lk],B[lk]; na=[l[0] for l in la]; nb=[l[0] for l in lb]
        sm=difflib.SequenceMatcher(None,na,nb,autojunk=False)
        print(key,len(la),len(lb))
        for tag,i0,i1,j0,j1 in sm.get_opcodes():
            if tag=='equal':
                for k in range(i1-i0):
                    x,y=la[i0+k],lb[j0+k]
                    if x[3]!=y[3]: print('  CHG',x[0],show(x[3]),'->',show(y[3]))
            else:
                print('  ',tag,[ (l[0],show(l[3])) for l in la[i0:i1]][:6],'=>',[(l[0],show(l[3])) for l in lb[j0:j1]][:6])
