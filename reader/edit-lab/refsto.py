import sys,struct,os; sys.path.insert(0,'~/rvt-research/write-lab')
os.environ['PART']=sys.argv[2]
import rvtgen_e as R
g=R.Gen(sys.argv[1]); tid=int(sys.argv[3]); b=struct.pack('<Q',tid); bj=g.bj; hits=[]; k=-1
while True:
    k=bj.find(b,k+1)
    if k<0: break
    hits.append(k)
print(len(hits),'occurrences of',tid)
import bisect
# which elements' records/headers contain them: map by locating ids of candidates (view 1389016, family 1391413, symbol 1391455)
for cand in map(int,sys.argv[4:]):
    L=g.locate(cand); (hk,hl)=L['hdr']; (ri,rl)=L['rec']
    inh=[h-hk for h in hits if hk<=h<hk+hl]; inr=[h-ri for h in hits if ri<=h<ri+rl]
    print(cand,'in header at',inh,'in record at',inr)
