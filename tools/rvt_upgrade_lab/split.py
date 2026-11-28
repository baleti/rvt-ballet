import struct
import sys,os; sys.path.insert(0,os.path.expanduser("~/rvt-research/write-lab"))
import framegen
LIM=131072
def units(bj,recs,base):
    """section -> list of (start,end,kind) units in joined-section coords: header units then record units; each unit = record minus its A + next A"""
    out=[]
    for i,(q,h) in enumerate(recs):
        q-=base; L=struct.unpack_from('<I',bj,q+h-4)[0]; s=max(q+4,0); e=q+h+L+4
        out.append((s,min(e,len(bj)),h))
    return out
def cuts(bj,recs,base,W=4):
    U=units(bj,recs,base); ones=(1<<(8*W))-1
    term=[i for i,(q,h) in enumerate(recs) if h==12 and int.from_bytes(bj[q-base+4:q-base+4+W],'little')==ones]
    ti=term[0] if term else -1
    res=[]; cur=0; start=0
    DT=None
    for i,(s,e,h) in enumerate(U):
        u=e-s
        q=recs[i][0]-base; L=struct.unpack_from('<I',bj,q+h-4)[0]
        if h==16 and L==2 and DT is None and i>ti:
            DT=bj[q+h:q+h+2]
            if cur>0: res.append(s); cur=0
        if cur+u<=LIM:
            cur+=u
        else:
            if cur>0: res.append(s); cur=0
            # big record
            if u>LIM:
                p=s+(h-4)
                while e-p>LIM: p+=LIM; res.append(p)
                res.append(e); cur=0; continue
            cur=u
        if i==ti: res.append(e); cur=0
    res=[x for x in res if 0<x<len(bj)]
    return sorted(set(res))
if __name__=='__main__':
    import sys
    from walk import parts
    for f in sys.argv[1:]:
        c,S,P=parts(f)
        for n,(pt,raws,gl) in P.items():
            offs=[0]
            for r in raws: offs.append(offs[-1]+len(r))
            ok=bad=0; shown=0
            for a,b in framegen.sections(gl,len(raws)):
                recs,bj=framegen.walk_section2(raws,offs,a,b,4); base=offs[a]
                real=[offs[k]-base for k in range(a+1,b)]
                mine=cuts(bj,recs,base)
                if mine==real: ok+=1
                else:
                    bad+=1
                    if shown<3: shown+=1; print(' sec',a,b,'real',real[:8],'mine',mine[:8],'len',len(bj))
            print(f,n,'sections exact',ok,'differ',bad)
