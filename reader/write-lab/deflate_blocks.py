"""deflate_blocks.py: raw-deflate block walker (c4x-opusadds 2026-11-23). blocks(data) -> ([(btype, uncompressed_start, bit_offset)], total_out).
final_type(data) -> btype of the last (BFINAL) block. Pure Python, read-only."""
import sys,os; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab'))
import rvtw,cfb
class BR:
    def __init__(s,b): s.b=b; s.p=0
    def bits(s,n):
        v=0
        for i in range(n): v|=((s.b[s.p>>3]>>(s.p&7))&1)<<i; s.p+=1
        return v
def huff(lens):
    code=0; bl={}; mx=max(lens) if lens else 0; cnt=[0]*(mx+1)
    for l in lens:
        if l: cnt[l]+=1
    nxt=[0]*(mx+2); c=0
    for b in range(1,mx+1): c=(c+cnt[b-1])<<1 if b>1 else 0; nxt[b]=c
    t={}
    c=0; codes=[0]*(mx+1)
    for b in range(1,mx+1): c=(c+(cnt[b-1] if b>1 else 0))<<1; codes[b]=c
    for sym,l in enumerate(lens):
        if l: t[(l,codes[l])]=sym; codes[l]+=1
    return t
def dec(br,t):
    c=0; l=0
    while True:
        c=(c<<1)|br.bits(1); l+=1
        if (l,c) in t: return t[(l,c)]
LB=[3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258]; LE=[0]*8+[1]*4+[2]*4+[3]*4+[4]*4+[5]*4+[0]
DB=[1,2,3,4,5,7,9,13,17,25,33,49,65,97,129,193,257,385,513,769,1025,1537,2049,3073,4097,6145,8193,12289,16385,24577]; DE=[0,0,0,0,1,1,2,2,3,3,4,4,5,5,6,6,7,7,8,8,9,9,10,10,11,11,12,12,13,13]
FL=huff([8]*144+[9]*112+[7]*24+[8]*8); FD=huff([5]*30)
def blocks(data):
    br=BR(data); out=0; B=[]
    while True:
        st=br.p; final=br.bits(1); bt=br.bits(2); B.append((bt,out,st))
        if bt==0:
            br.p=(br.p+7)&~7; n=br.bits(16); br.bits(16); br.p+=8*n; out+=n
        else:
            if bt==1: lt,dt=FL,FD
            else:
                hl=br.bits(5)+257; hd=br.bits(5)+1; hc=br.bits(4)+4; o=[16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15]; cl=[0]*19
                for i in range(hc): cl[o[i]]=br.bits(3)
                ct=huff(cl); L=[]
                while len(L)<hl+hd:
                    s=dec(br,ct)
                    if s<16: L.append(s)
                    elif s==16: L+= [L[-1]]*(3+br.bits(2))
                    elif s==17: L+=[0]*(3+br.bits(3))
                    else: L+=[0]*(11+br.bits(7))
                lt=huff(L[:hl]); dt=huff(L[hl:])
            while True:
                s=dec(br,lt)
                if s<256: out+=1
                elif s==256: break
                else:
                    s-=257; out+=LB[s]+br.bits(LE[s]); d=dec(br,dt); br.bits(DE[d])
        if final: return B,out

def final_type(data):
    """btype of the BFINAL block (0 stored, 1 fixed, 2 dynamic); cheap exit: a stream not ending in 00 00 ff ff cannot end in an empty stored block"""
    if not data.endswith(b'\x00\x00\xff\xff'): return None
    B,_=blocks(data); return B[-1][0]
