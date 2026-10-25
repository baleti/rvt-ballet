"""recwalk.py FILE [OUT.pkl]: walk each partition's header chain and record chain; {id: {'h':md5 of header,'r':[(len,md5)...]}} and chain stats"""
import sys,struct,hashlib,pickle; sys.path.insert(0,'~/rvt-research/write-lab')
import wledit
def walk(path):
    e=wledit.Editor(path); m=e.m; W=m.IDW; hs=12+W; EHT=struct.pack('<H',m.sch.by['ElementHeader']+12)
    H=lambda b: hashlib.md5(bytes(b)).hexdigest()[:12]
    out={}; stats={}
    for pn,p in m.parts.items():
        bj=p['joined']; n=len(bj); q=0; nh=nr=0
        while q+W+6<=n and bj[q+W+4:q+W+6]==EHT:
            i=int.from_bytes(bj[q:q+W],'little'); Lh=struct.unpack_from('<I',bj,q+W)[0]
            out.setdefault(i,{'h':[], 'r':[]})['h'].append(H(bj[q:q+W+4+Lh])); q+=W+4+Lh+4; nh+=1
        q-=4      # now at A of first record? (trail of last header = A of first record)
        while q+hs<=n:
            L=struct.unpack_from('<I',bj,q+4+W+4)[0]; i=int.from_bytes(bj[q+4:q+4+W],'little')
            if q+hs+L>n+4: break
            out.setdefault(i,{'h':[],'r':[]})['r'].append((hs+L,H(bj[q+4:q+hs+L])))      # skip A
            q+=hs+L; nr+=1
        stats[pn]=(nh,nr,q,n)
    return out,stats
if __name__=='__main__':
    o,s=walk(sys.argv[1]); print(s, len(o))
    if len(sys.argv)>2: pickle.dump(o,open(sys.argv[2],'wb'))
