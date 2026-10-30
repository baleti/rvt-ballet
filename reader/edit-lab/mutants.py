"""mutants.py SRC EDITED [N]: flip one random byte of EDITED N times (seeded) and report how many selfcheck.check refuses.
Aggregate only; undetected offsets are printed as stream-relative classes for analysis."""
import sys,os,random,shutil,tempfile,collections
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import selfcheck
src,ed=sys.argv[1],sys.argv[2]; N=int(sys.argv[3]) if len(sys.argv)>3 else 40
b=bytearray(open(ed,'rb').read()); rnd=random.Random(7); res=collections.Counter(); td=tempfile.mkdtemp()
for k in range(N):
    m=bytearray(b); o=rnd.randrange(len(m)); m[o]^=1<<rnd.randrange(8); p=os.path.join(td,'m.rvt'); open(p,'wb').write(m)
    try: pr=selfcheck.check(src,p)
    except Exception as ex: pr=['exc']
    res['refused' if pr else 'accepted']+=1
    if not pr: print('accepted flip at',o,flush=True)
os.remove(os.path.join(td,'m.rvt')); os.rmdir(td)
print('MUTANTS',dict(res))
