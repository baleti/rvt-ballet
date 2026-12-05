"""semdiff.py SRC OUT [N] [--skip id,id]: semantic untouched check with the reader's own decoder: N random element ids present in both files (minus --skip) are decoded in SRC and OUT and every field (name, value) must be equal.
Prints the number compared and the differing ids; exit 1 on any difference."""
import sys,os,random
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
src,out=sys.argv[1],sys.argv[2]; N=int(sys.argv[3]) if len(sys.argv)>3 and sys.argv[3].isdigit() else 300
skip=set(int(x) for x in sys.argv[sys.argv.index('--skip')+1].split(',')) if '--skip' in sys.argv else set()
a=wledit.Editor(src); b=wledit.Editor(out); ids=sorted((set(a.m.ids)&set(b.m.ids))-skip); random.seed(7); pick=random.sample(ids,min(N,len(ids))); bad=[]; n=0
def rec(e,i):
    try: r=e.trace(i); return [(l[1],str(l[4])) for l in r[3]]
    except Exception as ex: return ['ERR',repr(ex)[:60]]
for i in pick:
    x=rec(a,i); y=rec(b,i); n+=1
    if x!=y: bad.append(i)
print('SEMDIFF compared',n,'differing',len(bad),bad[:10]); sys.exit(1 if bad else 0)
