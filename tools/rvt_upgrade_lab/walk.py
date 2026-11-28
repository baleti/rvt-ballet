import sys,os,struct,collections
sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab')); sys.path.insert(0,os.path.expanduser('~/rvt-research'))
import cfb,rvtw,wlpart,framegen
def parts(path,W=4):
    c=cfb.CFB(open(path,'rb').read()); S=c.streams(); out={}
    for n,e in S.items():
        if n.startswith('Partitions/'):
            pt=wlpart.Partition(rvtw.Stream(e.data),12+W); raws=[bytes(m['raw']) for m in pt.mem]; gl=[len(g) for g in pt.gaps]
            out[n]=(pt,raws,gl)
    return c,S,out
def records(raws,gl,W=4):
    offs=[0]
    for r in raws: offs.append(offs[-1]+len(r))
    res=[]
    for a,b in framegen.sections(gl,len(raws)):
        recs,bj=framegen.walk_section2(raws,offs,a,b,W); base=offs[a]
        res.append((a,b,recs,bj,base))
    return res
if __name__=='__main__':
    c,S,P=parts(sys.argv[1])
    for n,(pt,raws,gl) in P.items():
        secs=records(raws,gl)
        print(n,'members',len(raws),'sections',len(secs),'gaplens',collections.Counter(gl))
        for a,b,recs,bj,base in secs[:2]:
            print(' sec',a,b,'recs',len(recs),'bytes',len(bj))
            for q,h in recs[:12]:
                q-=base; print('  ',q,h,bj[max(q,0):q+h].hex(), bj[q+h:q+h+24].hex())
