import sys,os,collections; sys.path.insert(0,'~/rvt-research/edit-lab'); os.environ['PART']=sys.argv[2]
import rvtedit
ed=rvtedit.Edit(sys.argv[1]); d=ed.dependents(int(sys.argv[3]))
c=collections.Counter(); ex={}
for i in d:
    cl=ed.g.e.trace(i)[2]['class']; c[cl]+=1; ex.setdefault(cl,[]).append(i)
print(len(d)); 
for k,v in c.most_common(): print(k,v,ex[k][:8])
