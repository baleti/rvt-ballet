"""learn defaults for every field the translator lacks, over ALL objects of ALL streams (source pass in collect mode, twin pass decode-only)"""
import sys,pickle,collections
from upbuild import Up
from uptrans import walk_values
src,twin,outpk=sys.argv[1:4]
u=Up(src,twin,{}); u.decode_only=True; u.T.collect=True; u.trees=[]; u.build(None)
need={k[1:]:v for k,v in u.T.missing.items()}; kinds={k[1:]:k[0] for k in u.T.missing}
print('source objects',len(u.trees),'missing',len(need))
v=Up(twin,twin,{}); v.decode_only=True; v.trees=[]; v.build(None); print('twin objects',len(v.trees))
vals=collections.defaultdict(collections.Counter); ex={}
for o in v.trees:
    for cn,own,fn,x in walk_values(v.clsB,o):
        if (cn,own,fn) in need: r=repr(x); vals[(cn,own,fn)][r]+=1; ex[((cn,own,fn),r)]=x
Dd={}; multi={}
for key in need:
    c=vals.get(key)
    if c and len(c)==1 and kinds[key]=='add': Dd[key]=ex[(key,next(iter(c)))]
    else: multi[key]=(kinds[key],need[key],c.most_common(3) if c else None)
print('constant',len(Dd),'other',len(multi))
for k,x in sorted(Dd.items()): print('  CONST',k,repr(x)[:100])
for k,x in sorted(multi.items()): print('  NEED',k,x[0],'src',x[1],str(x[2])[:140])
pickle.dump((Dd,multi),open(outpk,'wb'))
