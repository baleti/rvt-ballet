import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
ga=rvtgen.Gen(sys.argv[1]); gb=rvtgen.Gen(sys.argv[3]); A=ga.template(int(sys.argv[2])); B=gb.template(int(sys.argv[4]))
for key,lk in (('hdr','hlog'),('rec','log')):
    la=[(n,bytes(A[key][o:e])) for n,o,e,v in A[lk]]; lb=[(n,bytes(B[key][o:e])) for n,o,e,v in B[lk]]
    import difflib
    sm=difflib.SequenceMatcher(None,[x[0] for x in la],[x[0] for x in lb],autojunk=False)
    print(key,len(la),len(lb))
    for tag,i0,i1,j0,j1 in sm.get_opcodes():
        if tag!='equal': print('  ',tag,[x[0] for x in la[i0:i1]][:8],'=>',[x[0] for x in lb[j0:j1]][:8])
        else:
            for k in range(i1-i0):
                if la[i0+k][1]!=lb[j0+k][1] and len(la[i0+k][1])<=16: print('   val',la[i0+k][0],la[i0+k][1].hex(),lb[j0+k][1].hex())
