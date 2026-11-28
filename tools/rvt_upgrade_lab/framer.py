import struct,bisect,sys,os
sys.path.insert(0,os.path.expanduser("~/rvt-research/write-lab"))
import framegen
def derive_all(raws,secs,W=4):
    """{member k: (code,X1,X2,f6)} for every member, same formulas as framegen.derive"""
    offs=[0]
    for r in raws: offs.append(offs[-1]+len(r))
    exp={}
    for a,b in secs:
        recs,bj=framegen.walk_section2(raws,offs,a,b,W); starts=[q+4 for q,_ in recs]; base=offs[a]
        ones=(1<<(8*W))-1; term=[q+4 for q,_ in recs if int.from_bytes(bj[q+4-base:q+4-base+W],'little')==ones]
        for k in range(a,b):
            lo,hi=offs[k],offs[k+1]
            i0=bisect.bisect_left(starts,lo); i1=bisect.bisect_left(starts,hi)
            x1=i1-i0; x2=(hi-lo)-sum(h for _,h in recs[i0:i1])
            smid=lo not in starts and k!=a; emid=hi not in starts and k!=b-1
            code=4 if not smid and not emid else 6 if not smid else 7 if emid else 5
            exp[k]=(code,x1,x2+{6:4,5:-4}.get(code,0),101+bisect.bisect_left(term,lo))
    return exp
def put_marker(buf,o,mtag,fields,nextsize):
    code,x1,x2,f6=fields
    struct.pack_into('<HIIIIII',buf,o,mtag,code,x1,nextsize,x2,f6,0)
def frames(hdr,gaps,tail,comps,raws,secs,ctag,mtag,W=4):
    """rewrite every derived frame field; returns (hdr,gaps,tail) new bytearrays"""
    exp=derive_all(raws,secs,W); hdr=bytearray(hdr); gaps=[bytearray(g) for g in gaps]; tail=bytearray(tail)
    first={a for a,b in secs}
    put_marker(hdr,18,mtag,exp[0],comps[0]+8)
    for k in range(1,len(raws)):
        g=gaps[k-1]
        struct.pack_into('<HIH',g,0,ctag,comps[k-1]+8,mtag)
        if len(g)==32: put_marker(g,6,mtag,exp[k],comps[k]+8)
        else: put_marker(g,len(g)-26,mtag,exp[k],comps[k]+8)
    struct.pack_into('<HIH',tail,0,ctag,comps[-1]+8,mtag)
    return hdr,gaps,tail
if __name__=='__main__':
    from walk import parts
    for f in sys.argv[1:]:
        c,S,P=parts(f)
        for n,(pt,raws,gl) in P.items():
            if len(raws)<=3: continue
            comps=[m['end']-m['pos'] for m in pt.mem]; secs=framegen.sections(gl,len(raws))
            ctag=struct.unpack_from('<H',pt.gaps[0],0)[0]; mtag=struct.unpack_from('<H',pt.gaps[0],6)[0]
            h,g,t=frames(pt.hdr,pt.gaps,pt.tail,comps,raws,secs,ctag,mtag)
            bad=[k for k in range(len(g)) if bytes(g[k])!=bytes(pt.gaps[k])]
            print(f,n,'hdr',bytes(h)==bytes(pt.hdr),'gaps differ',len(bad),'of',len(g),'tail',bytes(t)==bytes(pt.tail),bad[:5])
            for k in bad[:2]:
                print('  ',k,len(g[k]),bytes(pt.gaps[k]).hex()[:64],'\n  ',bytes(g[k]).hex()[:64], bytes(pt.gaps[k])[-26:].hex(), bytes(g[k])[-26:].hex())
