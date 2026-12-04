"""Partition-level rebuild with size-changing edits (member re-deflate, frame updates, page ECC)."""
import sys, struct, zlib, os
import os as _os; _H=_os.path.dirname(_os.path.abspath(__file__))
for _p in (_H, _os.path.dirname(_H)):
    if _p not in sys.path: sys.path.insert(0,_p)
import numpy as np, rvtw, cfb
class Partition:
    """payload = hdr(44) + sum( member_k + gap_k ), gap_k = frame (32 bytes, [2:6]=own comp+8, [16:20]=next comp+8, [20:24]=X2 of next) [+ section end data]"""
    def __init__(self, stream_obj, hs=16):
        self.hs=hs; self.legacy=False
        self.st=stream_obj; P=stream_obj.payload
        st0=P.find(rvtw.GZ); self.hdr=bytearray(P[:st0]); self.hdr_len=st0
        pos=st0; self.mem=[]; self.gaps=[]
        # c3x-opusdiag 2026-11-28: feed each member to zlib in 64 KB windows of a memoryview. The old do.decompress(P[i+10:]) copied the
        # whole rest of the payload (and again as unused_data) per member: quadratic, 268 s on a 2263-member 2026 partition (now 5.5 s).
        # Same members/ends/gaps proven on 37 streams of 2017/2020/2024/2026 samples (tests/test_wlpart_scan_equiv.py).
        mv=memoryview(P); nP=len(P)
        while True:
            i=P.find(rvtw.GZ,pos)
            if i<0: break
            do=zlib.decompressobj(-15); _out=[]; j=i+10
            try:
                while not do.eof and j<nP:
                    c=mv[j:j+65536]; _out.append(do.decompress(c)); j+=len(c)
                raw=b''.join(_out); ok=do.eof
            except zlib.error: ok=False
            if not ok: pos=i+4; continue
            end=j-len(do.unused_data)+8
            if self.mem: self.gaps.append(bytearray(P[self.mem[-1]['end']:i]))
            self.mem.append(dict(gzhdr=bytes(P[i:i+10]),raw=bytearray(raw),pos=i,end=end,dirty=False,delta=0,orig=bytes(raw)))
            pos=end
        self.tail=bytes(P[self.mem[-1]['end']:])
        big=max(len(m['raw']) for m in self.mem)
        for k,m in enumerate(self.mem):      # c5x-opusdiag 2026-11-20: F1 = piece code of the frame in front of a member (4 ordinary, 6/7/5 first/middle/last piece of a record Revit cut mid-record); it belongs to the MEMBER, so tag it and re-emit it where the member lands
            if k>0 and len(self.gaps[k-1])==32 and struct.unpack_from('<I',self.gaps[k-1],8)[0] in (4,5,6,7): m['f1']=struct.unpack_from('<I',self.gaps[k-1],8)[0]
        if big>131088: self.LIMIT=big     # the file itself holds members above the 2024 limit (2017/2018: up to ~142 KB+): never re-cut them, Revit of that year rejects the re-split partition
        for k,m in enumerate(self.mem):
            g=self.gaps[k-1] if k else self.hdr
            off=12 if k else 24
            if k>0 and len(self.gaps[k-1])<32: m['hs']=self.hs; continue
            x1=struct.unpack_from('<I',g,off)[0]; x2=struct.unpack_from('<I',g,off+8)[0]
            m['hs']=round((len(m['raw'])-x2)/x1) if x1 else self.hs
            m['x1_0']=x1
        # regions: members before the first record-region member (hs == self.hs) are the ElementHeader region (hs = self.hs-4), everything after is the record region
        measured=[m['hs'] for m in self.mem]
        self.legacy = bool(measured) and self.hs not in measured
        if self.legacy: self.n=len(self.mem); return      # no 2024-style record member: keep the per-member sizes read from the file's own frames (2017: 8/12/12)
        firstrec=next((k for k,m in enumerate(self.mem) if m['hs']==self.hs),0)
        for k,m in enumerate(self.mem): m['hs']=self.hs-4 if k<firstrec else self.hs
        self.n=len(self.mem)
    def offs(self):
        o=[0]
        for m in self.mem: o.append(o[-1]+len(m['raw']))
        return o
    def locate(self,off):
        o=self.offs(); k=int(np.searchsorted(o,off,side='right'))-1; return k,off-o[k]
    def replace(self, off, oldlen, new):
        # offsets are in ORIGINAL joined coordinates; earlier size-changing edits at lower offsets shift the data, so translate (a second edit in the same partition used to land at the wrong place and destroy the record after it)
        el=self.__dict__.setdefault('elog',[]); off_o=off; oldlen_o=oldlen
        off=off_o+sum(n-o for (a0,o,n) in el if a0+o<=off_o)
        oldlen=oldlen_o+sum(n-o for (a0,o,n) in el if a0>=off_o and a0+o<=off_o+oldlen_o)
        r=self._replace(off,oldlen,new); el.append((off_o,oldlen_o,len(new))); return r
    def read_cur(self, off_o, n):
        """current bytes at ORIGINAL offset off_o (n bytes), after earlier edits"""
        off=off_o+sum(nn-o for (a0,o,nn) in self.__dict__.get('elog',[]) if a0+o<=off_o)
        return b''.join(bytes(m['raw']) for m in self.mem)[off:off+n]
    def _replace(self, off, oldlen, new):
        k,a=self.locate(off); m=self.mem[k]
        if a+oldlen>len(m['raw']):      # deletion/replacement spanning a member boundary: the new bytes go into the first member, the rest is cut from the following members
            # c6x-rvtread 2026-11-22 (2026 Snowdon Site, same-value rewrite of a record that starts 4 B before a member cut: Revit 2026 CorruptModelException): keep the member boundary where Revit put it. The replacement is split like the old bytes were: the first `first` bytes (or all of it, when shorter) stay in the first member, the remainder replaces the consumed head of the last touched member. Before, ALL new bytes went into the first member and the following members were cut, which moved the cut by the record length.
            new=bytes(new); first=len(m['raw'])-a; rest=oldlen-first; segs=[(m,a,first)]; j=k+1   # (member, start, old bytes consumed)
            while rest>0:
                assert j<self.n, 'edit runs past the last member'
                mj=self.mem[j]; take=min(rest,len(mj['raw'])); segs.append((mj,0,take)); rest-=take; j+=1
            pos=0
            for idx,(mm,st,tk) in enumerate(segs):       # every cut stays: each member gets as many new bytes as it gave old ones, the last touched member takes the size change
                last=idx==len(segs)-1
                chunk=new[pos:] if last else new[pos:pos+tk]; pos+=len(chunk)
                mm['raw'][st:st+tk]=chunk; mm['dirty']=True; mm['delta']+=len(chunk)-tk
            return k
        m['raw'][a:a+oldlen]=new; m['dirty']=True; m['delta']+=len(new)-oldlen
        return k
    LIMIT=131071   # Revit's own members reach 131088 in places; larger ones are left alone
    def rechunk_header_region(self,hsh=16):
        """members 0..h-1 (hs==16, contiguous from 0): re-split their bytes so that every member <= LIMIT, cutting at record starts; recompute X1"""
        h=0
        while h<self.n and self.mem[h]['hs']==hsh and (h==0 or len(self.gaps[h-1])==32): h+=1
        if not any(len(self.mem[k]['raw'])>self.LIMIT for k in range(h)): return
        buf=b''.join(bytes(self.mem[k]['raw']) for k in range(h))
        starts=[]; p=-4
        while p+hsh<=len(buf):
            p+=hsh+struct.unpack_from('<I',buf,p+hsh-4)[0]
            if p<len(buf): starts.append(p)          # position of the A of the next record (counted for X1)
            else: break
        # starts: positions of A fields (records 2..n and the first record of the next region)
        cuts=[0]; 
        import bisect
        while len(buf)-cuts[-1]>self.LIMIT:
            lim=cuts[-1]+self.LIMIT
            c=starts[bisect.bisect_right(starts,lim-4)-1]+4     # Revit cuts right after the A field of a record
            cuts.append(c)
        cuts.append(len(buf))
        assert len(cuts)-1<=h, 'header region needs more members'
        # members beyond len(cuts)-1 within region become empty? keep: put all remaining into the last used member and leave others untouched is not possible
        assert len(cuts)-1==h, 'member count change not supported'
        for k in range(h):
            m=self.mem[k]; m['raw']=bytearray(buf[cuts[k]:cuts[k+1]]); m['dirty']=True
            m['x1set']=sum(1 for s in starts if cuts[k]<=s+0 and s<cuts[k+1] and not (s+4==cuts[k]))
    def _walk_ok(self,m):
        """does the record-chain walk, run on the member's ORIGINAL bytes, give the X1 the file stores for it?"""
        o=m.get('orig'); hs=m['hs']
        if o is None: return False
        p=-4; n=0
        while p+hs<=len(o):
            p+=hs+struct.unpack_from('<I',o,p+hs-4)[0]
            if p<0 or p+4>len(o): break
            if p+4<=len(o): n+=1
        return n==m['x1_0']
    def cascade(self):
        """Re-split dirty members (insertions may overflow LIMIT): every member starts right after an A field; cut after the largest A that fits;
        overflow is prepended to the next member (same region: 32-byte gap, same hs). X1 of every touched member is recomputed from the record chain."""
        import bisect
        j=0
        while j<self.n:
            m=self.mem[j]
            if not m['dirty'] and not m.get('carry'): j+=1; continue
            hs=m['hs']; buf=bytes(m['raw'])
            carried=bool(m.get('carry'))
            resize=bool(m['delta']) or carried or bool(m.get('new')) or len(m['raw'])!=len(m['orig'])   # c6x-rvtread 2026-11-22: a same-size rewrite never needs a re-cut (Revit's own members reach 131088 > LIMIT and were refused)
            if m.get('carry'): buf=m.pop('carry')+buf
            pos=[]; p=-4
            while p+hs<=len(buf)+0:
                p+=hs+struct.unpack_from('<I',buf,p+hs-4)[0]
                if p<0 or p+4>len(buf): break
                pos.append(p)
            if resize and len(buf)>self.LIMIT and (not pos or pos[-1]<len(buf)*0.9):
                # c5x-rvttype 2026-11-13: the record-chain walk stops early (members cut mid-record at 131072, or hs mismatch): cutting at the last walked A would push ~all bytes into the next member and give a >131088 member = CorruptModelException in Revit (vendor Structural 2024)
                raise AssertionError('cannot re-split member %d safely: record walk covers %d of %d bytes (limit %d); refused, nothing written'%(j,pos[-1] if pos else 0,len(buf),self.LIMIT))
            if (resize and pos and pos[0]+4>self.LIMIT and m.get('f1',4)==4 and os.environ.get('WL_PIECES')=='1' and not self.legacy
                    and self.hs in (16,20) and not os.environ.get('WL_NOFRAME') and not os.environ.get('WL_NOFRAMEGEN')):
                # LAB c2x-opusadds 2026-12-04 (q119): a record longer than a member, at the member start, is cut mid-record the way Revit does
                # (measured on 2025 Snowdon samples + Revit's q119 twin, 424 pieces): first piece 131088 B (code 6, X1 1), middle pieces 131072 B
                # (code 7), last piece = the rest up to the record's A field (code 5, X1 0); the following record starts a new member.
                # framegen derives every frame field (code/X1/X2) from the final members. Off by default; UNVERIFIED until a Revit VM open.
                e0=pos[0]+4; big=buf[:e0]; rest=buf[e0:]
                ch=[big[:131088]]; q=131088
                while e0-q>131072: ch.append(big[q:q+131072]); q+=131072
                ch.append(big[q:])
                if len(ch)<2 or not ch[-1]: raise AssertionError('piece cut of member %d gives an empty last piece; refused, nothing written'%j)
                last_gap=self.gaps[j] if j<len(self.gaps) else None
                fr32=next((g for g in self.gaps if len(g)==32),None)
                if fr32 is None: raise AssertionError('piece cut needs a 32-byte frame template; refused, nothing written')
                m['raw']=bytearray(ch[0]); m['dirty']=True; m['f1']=6; m['x1set']=1
                adds=[(c_,7 if k_<len(ch)-2 else 5) for k_,c_ in enumerate(ch[1:])]+([(rest,4)] if rest else [])
                for k_,(c_,code) in enumerate(adds):
                    nm=dict(gzhdr=m['gzhdr'],raw=bytearray(c_),pos=0,end=0,dirty=True,delta=0,hs=hs,new=True,f1=code)
                    if code!=4: nm['x1set']=0
                    self.mem.insert(j+1+k_,nm); self.n+=1
                # frames: member j and every new member but the last get a 32-byte frame; the last one inherits member j's old following gap (section end or tail)
                if last_gap is not None:
                    self.gaps[j]=bytearray(fr32)
                    for k_ in range(len(adds)): self.gaps.insert(j+1+k_,bytearray(fr32) if k_<len(adds)-1 else last_gap)
                else:
                    for k_ in range(len(adds)): self.gaps.insert(j+k_,bytearray(fr32))
                j+=len(ch)      # pieces are final; the rest member (if any) is cut by the normal rule on the next pass
                continue
            if resize and len(buf)>self.LIMIT and pos:
                ones=(1<<(8*(self.hs-12)))-1      # c7x-opusyears 2026-11-23: chain terminators (id all ones, empty body) END their member in every Revit-written file (2017-2026 samples); the overflow of a member that ends at one was carried INTO the next section's member = Revit 2021 CorruptModelException (j51 long4000 RAW)
                tends=[p+hs+4 for p in [-4]+pos if p+4+(self.hs-12)<=len(buf) and p+hs<=len(buf) and int.from_bytes(buf[p+4:p+4+(self.hs-12)],'little')==ones and struct.unpack_from('<I',buf,p+hs-4)[0]==0]
                tin=[t for t in tends if 0<t<=self.LIMIT and t<len(buf)]
                lim_cut=pos[bisect.bisect_right(pos,self.LIMIT-4)-1]+4 if bisect.bisect_right(pos,self.LIMIT-4) else None
                term_in_carry=any(t>(max(tin) if tin else (lim_cut or 0)) for t in tends)
                if not (j+1<self.n and len(self.gaps[j])==32 and self.mem[j+1]['hs']==hs and self.mem[j+1].get('f1',4)==4) or term_in_carry:      # c1x-rvtlink 2026-11-22: never push overflow into a member that is a piece (frame code 5/6/7) of a record cut mid-record: give the overflow its own new member
                    if j>=len(self.gaps) and os.environ.get('WL_GROW_LAST')=='1' and not self.legacy and self.hs in (16,20):
                        # LAB c2x-opusadds 2026-12-04 (q123): the LAST member overflows (a new partition built from a stub: all records land in
                        # its last region). The new member goes after it, before the tail (section-end data stays last); its 32-byte frame is a
                        # copy of one of this partition's frames, every derived field is recomputed by framegen. Default: refused (IndexError).
                        fr32=next((g for g in self.gaps if len(g)==32),None)
                        assert fr32 is not None,'cannot grow the last member: no 32-byte frame to copy'
                        self.mem.append(dict(gzhdr=m['gzhdr'],raw=bytearray(),pos=0,end=0,dirty=True,delta=0,hs=m['hs'],new=True)); self.gaps.append(bytearray(fr32)); self.n+=1
                    else:
                        assert len(self.gaps[j])==32,'cannot add a member after a section end (member %d)'%j
                        self.add_member_after(j)
                if bisect.bisect_right(pos,self.LIMIT-4)==0:      # c6x-corruptdiag 2026-11-20: no record boundary at or below LIMIT (one record longer than a member: Revit cuts it mid-record). Index -1 used to pick the LAST boundary, i.e. no cut and an oversize member (add_fp 261029 B, r23c 204953 B = CorruptModelException). Refuse instead.
                    raise AssertionError('cannot re-split member %d safely: no record boundary below the member limit %d (a record longer than a member is cut mid-record by Revit); refused, nothing written'%(j,self.LIMIT))
                cut=pos[bisect.bisect_right(pos,self.LIMIT-4)-1]+4
                if tin and max(tin)<len(buf): cut=max(tin)      # never leave a terminator inside this member: cut right after the last one that fits
                self.mem[j+1]['carry']=buf[cut:]+self.mem[j+1].get('carry',b''); self.mem[j+1]['dirty']=True
                buf=buf[:cut]
            cut_here=resize and len(buf)>self.LIMIT and bool(pos)
            changed=bool(m['delta']) or carried or len(buf)!=len(m['raw']) or bool(m.get('new'))   # members created by insert_at/add_member_after always need their own X1
            m['raw']=bytearray(buf); m['dirty']=True
            if changed and (carried or cut_here or m.get('new') or not self.legacy or not m.get('x1_0') or self._walk_ok(m)): m['x1set']=sum(1 for q in pos if q+4<=len(buf))   # chain walk only where it reproduces the file's own X1 on the unedited member (2017: it does not)   # same-length edit: keep the file's own X1 (2017/2018 record chains are not the 2024 ones)
            j+=1
    def insert_at(self,pos,data):
        """insert `data` (a complete chain: starts with a record id, ends with the A field of the record that follows) at joined offset `pos`,
        which must be right after an A field (or 0). The member is split at pos and the data becomes new members (<= LIMIT each, cut after an A)."""
        import bisect
        k,off=self.locate(pos); m=self.mem[k]; hs=m['hs']
        if off==0 and k>0: pass
        raw=bytes(m['raw']); left=raw[:off]; right=raw[off:]
        # cut data into chunks
        chunks=[]; buf=data
        while True:
            p=-4; ps=[]
            while p+hs<=len(buf):
                p+=hs+struct.unpack_from('<I',buf,p+hs-4)[0]
                if p+4>len(buf): break
                ps.append(p)
            assert ps and ps[-1]+4==len(buf) or len(buf)==0,'data must end with an A field'
            if len(buf)<=self.LIMIT: chunks.append(buf); break
            cut=ps[bisect.bisect_right(ps,self.LIMIT-4)-1]+4
            chunks.append(buf[:cut]); buf=buf[cut:]
        parts=([left] if left else [])+chunks+([right] if right else [])
        keep_right=(off==0 and k>0)   # c5x-rvttype: insertion exactly at a member boundary: keep the original member untouched (not re-walked, not re-compressed); a mid-record-cut member (vendor 2024) cannot be re-split
        if keep_right: parts=chunks
        if not keep_right and m.get('f1',4)!=4: raise AssertionError('cannot split member %d: it is a piece of a record cut mid-record (frame code %d); refused, nothing written'%(k,m['f1']))
        newm=[]
        for pr in parts:
            nm=dict(gzhdr=m['gzhdr'],raw=bytearray(pr),pos=0,end=0,dirty=True,delta=0,hs=hs,new=True); newm.append(nm)
        if keep_right: newm.append(m)
        tailgap=self.gaps[k] if k<len(self.gaps) else (self.gaps[k-1] if k>0 and self.gaps else None)      # last member has no following frame: new inner boundaries copy the previous one (2020 files: IndexError in rebuild)
        # gaps: inner boundaries get a copy of the frame that followed member k
        if keep_right: tailgap=self.gaps[k-1]      # the frame before old member k holds ITS next-size/X1/X2: the new frame in front of it must copy that, not the frame after k
        frames=[bytearray(tailgap) for _ in range(len(parts)-(0 if keep_right else 1))] if tailgap is not None else []
        self.mem[k:k+1]=newm
        self.gaps[k:k]=frames
        self.n=len(self.mem)
    def add_member_after(self,j):
        """new empty member after member j (same hs); its frame is a copy of the frame that followed j"""
        mj=self.mem[j]
        nm=dict(gzhdr=mj['gzhdr'],raw=bytearray(),pos=0,end=0,dirty=True,delta=0,hs=mj['hs'],new=True)
        self.mem.insert(j+1,nm); self.gaps.insert(j+1,bytearray(self.gaps[j])); self.n+=1
    def drop_member(self,k):
        """remove member k (inverse of add_member_after; c2x-opusadds q74: a delete that empties a member of its own must drop it, Revit refuses
        a 0-byte member). One adjacent frame goes with it: the one after it (k < n-1) or, for the last member, the one before it, so the tail
        (section end data) stays behind the new last member. framegen then derives every size/next/X1/X2/code/f6 field from the remaining
        members; only S and f7 are carried, and those are uniform. Refused when framegen would not run (legacy layout, few members)."""
        if self.legacy or self.n<=4 or self.hs not in (16,20): raise ValueError('drop_member: framegen does not cover this partition layout')
        if os.environ.get('WL_NOFRAME') or os.environ.get('WL_NOFRAMEGEN'): raise ValueError('drop_member needs framegen')
        if self.mem[k].get('f1') in (5,6,7) or (k+1<self.n and self.mem[k+1].get('f1') in (5,7)): raise ValueError('drop_member: member %d is a piece of a record cut across members'%k)
        del self.mem[k]
        del self.gaps[k if k<len(self.gaps) else k-1]
        self.n=len(self.mem)
    def rebuild(self):
        self.cascade()
        P0=self.st.payload
        newmem=[]
        for k,m in enumerate(self.mem):
            if m['dirty']: newmem.append(rvtw.gz_member(bytes(m['raw']),m['gzhdr'],None))
            else: newmem.append(bytes(P0[m['pos']:m['end']]))
        fr=[bytearray(g) for g in self.gaps]+[bytearray(self.tail)]   # frame after member k is fr[k] (last: tail)
        hdr=bytearray(self.hdr)
        if not os.environ.get('WL_NOFRAME') and not self.legacy:      # piece codes follow their members (frames were carried by index before: add_fp / r23c-style rejects)
            for k,m in enumerate(self.mem):
                if k>0 and len(fr[k-1])==32:
                    c=m.get('f1',4 if m.get('new') else None)
                    if c is not None: struct.pack_into('<I',fr[k-1],8,c)
        for k,m in enumerate(self.mem):
            if not m['dirty']: continue
            val=len(newmem[k])+8
            if os.environ.get('WL_NOFRAME'): continue
            struct.pack_into('<I',fr[k],2,val)                      # own size
            # 'next' fields live in the frame before member k when it is inside the same section (frame k-1 is a 32-byte frame preceding this member)
            if k>0:
                struct.pack_into('<I',fr[k-1],16,val)
                x1=m['x1set'] if 'x1set' in m else struct.unpack_from('<I',fr[k-1],12)[0]+m.get('dx1',0); struct.pack_into('<I',fr[k-1],12,x1)
                struct.pack_into('<I',fr[k-1],20,len(m['raw'])-m['hs']*x1)
                if 'x2' in m: struct.pack_into('<I',fr[k-1],20,m['x2'])      # explicit X2 (members cut mid-record at LIMIT: Revit's values differ from len-hs*x1, c4x 2026-11-12)
            else:
                struct.pack_into('<I',hdr,28,val)
                x1=m['x1set'] if 'x1set' in m else struct.unpack_from('<I',hdr,24)[0]+m.get('dx1',0); struct.pack_into('<I',hdr,24,x1)
                struct.pack_into('<I',hdr,32,len(m['raw'])-m['hs']*x1)
        if getattr(self,'hdr_dn',0): struct.pack_into('<I',hdr,14,struct.unpack_from('<I',hdr,14)[0]+self.hdr_dn)
        if not os.environ.get('WL_NOFRAME') and not os.environ.get('WL_NOFRAMEGEN') and not self.legacy and self.n>3 and self.hs in (16,20):      # serializer rule (c5x-opusdiag 2026-11-22): every derived frame field is recomputed from the final members, nothing is carried by index
            import framegen
            self.framegen_changed=framegen.apply(fr,hdr,[len(x) for x in newmem],[m['raw'] for m in self.mem],[len(g) for g in self.gaps],self.hs-12)
        out=bytearray(hdr)
        for k in range(self.n): out+=newmem[k]; out+=fr[k]
        return bytes(out)
