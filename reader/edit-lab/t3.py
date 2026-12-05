import sys,struct,os; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen
src,dst,mode=sys.argv[1:4]; ids=[int(x) for x in sys.argv[4].split(',')]
g=rvtgen.Gen(src); W=g.W; ol=g.locate
def loc(tid):
    L=ol(tid); z=L['zone']
    if mode=='nosmall': z=[(s,l) for s,l in z if l>30]
    elif mode=='none': z=[]
    elif mode=='small': z=[(s,l) for s,l in z if l<=30]
    L['zone']=z; return L
g.locate=loc
for i in ids: g.delete(i)
g.commit(dst); print('saved',mode)
