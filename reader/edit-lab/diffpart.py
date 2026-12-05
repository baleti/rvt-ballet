import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit,adiff
A=wledit.Editor(sys.argv[1]).m; B=wledit.Editor(sys.argv[2]).m
pa=list(A.parts.values())[0]['joined']; pb=list(B.parts.values())[0]['joined']; print(len(pa),len(pb),flush=True)
o=adiff.ops(pa,pb,maxda=3000,maxdb=20000)
print(len(o),'diffs')
for i0,i1,j0,j1 in o:
    da=pa[i0:i1] if i1 else pa[i0:i0+30]; db=pb[j0:j1] if j1 else pb[j0:j0+30]
    print(i0,(i1-i0) if i1 else None,j0,(j1-j0) if j1 else None,da.hex()[:100],'=>',db.hex()[:100])
