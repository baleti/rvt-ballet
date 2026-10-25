import sys,struct; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
e=wledit.Editor(sys.argv[1]); nid=int(sys.argv[2]); b=struct.pack('<Q',nid)
for pn,p in e.m.parts.items():
    j=p['joined']; k=-1; c=0
    while True:
        k=j.find(b,k+1)
        if k<0: break
        c+=1
    print(pn,len(j),'occurrences of',nid,c)
print('max table id',max(e.m.ids), 'n ids',len(e.m.ids))
