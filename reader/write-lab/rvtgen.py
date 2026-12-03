"""rvtgen: add many generated elements (clones of template records) to a Revit-written .rte/.rvt using my own writer (see LOG.md M9-M11).
Seed = a Revit-saved file that already contains ONE element of the wanted kind (its header/record/dummy-item records are the templates)."""
import sys,struct,os,zlib; sys.path.insert(0,'~/rvt-research/write-lab')
os.environ.setdefault('RVT_GEOM','1')
import wledit,wlrec,rvtw,cfb,wlpart
def _spans(pt,base,old,new):
    """apply old->new at partition offset base as the minimal changed spans (back to front), so a record that straddles two gzip
    members is edited inside each member without moving bytes across the boundary"""
    import difflib
    for tag,a0,a1,b0,b1 in reversed(difflib.SequenceMatcher(None,old,new,autojunk=False).get_opcodes()):
        if tag=='insert' and a0==len(old) and a0>0:      # c5x-opusdiag 2026-11-23: an append at the record END is a zero-length insert at the
            pt.replace(base+a0-1,1,old[a0-1:a0]+new[b0:b1])      # NEXT record's offset; a delete of that record in the same commit then corrupted the chain: keep it inside
        elif tag!='equal': pt.replace(base+a0,a1-a0,new[b0:b1])
def row_partitions(path):
    """(triples {id: (f0,f1,f2)}, where {id: 'Partitions/N'}) for every ElemTable row of a file whose element header is found;
    one vectorised header scan per partition (wlrec.Model), about 3 min and < 3 GB on a 40 MB 2025 sample"""
    import numpy as np, rvt_scan as S, wlrec
    m=wlrec.Model(path); W=m.IDW; RW=28 if W==4 else 40
    d=m.c.streams()['Global/ElemTable'].data; P=rvtw.Stream(d).payload; i=P.find(rvtw.GZ); et=zlib.decompressobj(-15).decompress(P[i+10:])
    n=struct.unpack_from('<I',et,2)[0]; trip={}
    for k in range(n): trip.setdefault(int.from_bytes(et[6+RW*k:6+RW*k+W],'little'),struct.unpack_from('<3I',et,6+RW*k+8))      # gen_fill/rvt_add_clone write the triple at row+8 for both id widths
    ids=np.array(sorted(trip),dtype=m.idarr.dtype); where={}
    for pn,pp in m.parts.items():
        b=pp['joined']
        for off in S.header_candidates(b,ids,W):
            for short in (False,True):
                if struct.unpack_from('<H',b,off+12+W-(4 if short else 0))[0] in m.etags:
                    eid=int.from_bytes(b[off+4:off+4+W],'little')
                    if eid in trip: where.setdefault(eid,pn)
                    break
    return trip,where
def inplace_guard(pt,p):
    """in-place insertion must not land in a member that is a piece of a record Revit cut mid-record (frame code 5/6/7): its hs/record walk are meaningless and cascade() would refuse late (Facades 2024 member 19)"""
    k,_=pt.locate(p); f=pt.mem[k].get('f1',4)
    if f in (5,6,7): raise AssertionError('in-place insert refused: joined offset %d lies in member %d, a piece of a record cut mid-record (frame code %d); nothing written'%(p,k,f))

class Gen:
    def __init__(self, seed, part=None):
        self.e=wledit.Editor(seed); e=self.e; self.W=e.m.IDW; W=self.W
        self.pn=part or list(e.m.parts)[0]; self.pt=e.part(self.pn); self.bj=e.m.parts[self.pn]['joined']
        self.hs=12+W; self.hsh=4+W+4; self.IDF='<I' if W==4 else '<Q'; self.RW=28 if W==4 else 40; self.CTR=8 if W==4 else 12
        self.EHT=struct.pack('<H',e.m.sch.by['ElementHeader']+12)
        er=self._et(); self.counter=struct.unpack_from('<I',er,len(er)-self.CTR)[0]; self.nextid=self.counter+1
        self.new=[]      # (hdr_noA, rec_withA, item_noA, id)
        self.rows=[]; self.maxid=max(e.m.ids)
    def _et(self):
        P=rvtw.Stream(self.e.m.c.streams()['Global/ElemTable'].data).payload; i=P.find(rvtw.GZ); return zlib.decompressobj(-15).decompress(P[i+10:])
    def _etrows(self):
        """ElemTable rows by element id (first row per id), cached per ElemTable stream object"""
        d=self.e.m.c.streams()['Global/ElemTable'].data
        if getattr(self,'_etkey',None) is not d:
            et=self._et(); n=struct.unpack_from('<I',et,2)[0]; RW=self.RW; W=self.W; m={}
            for k in range(n):
                r=bytes(et[6+RW*k:6+RW*k+RW]); m.setdefault(int.from_bytes(r[:W],'little'),r)
            self._etkey=d; self._etmap=m
        return self._etmap
    def best_triple(self, own_partition=True, by_created=False):
        """ElemTable increment triple (u32 x3 at row+8) for a NEW element: the max (f1,f0) row. With own_partition, only rows whose
        element header lives in self.pn (the partition the record is inserted into). Revit-saved 2025 Electrical: /31 rows f0<=1249,
        the 641 rows with f0=1252 all live in /33; a record in /31 with the global triple (1252,...) was silently dropped by Revit 2025
        (fp25). Single-partition files: identical to the global rule."""
        import numpy as np, rvt_scan as S
        # by_created (c4x-opusadds 2026-11-24, VM b35/b37): order by the CREATION episode f0 first. Vendor Snowdon Electrical 2026 /39: max f0 1258, max f1 1260;
        # the (f1,f0) pick (1236,1260) was SILENTLY DROPPED by Revit 2026, (1258,1258,1258) kept. Identical pick whenever the best row has f0==f1==max.
        rows=self._etrows(); key=(lambda t:(t[0],t[1])) if by_created else (lambda t:(t[1],t[0]))
        trip={i:struct.unpack_from('<3I',r,8) for i,r in rows.items()}
        best_all=max(trip.values(),key=key)
        if not own_partition or len(self.e.m.parts)<2: return best_all
        W=self.W; b=self.bj; m=self.e.m; ids=np.array(sorted(trip),dtype=m.idarr.dtype); mine=set()
        for off in S.header_candidates(b,ids,W):
            for short in (False,True):
                if struct.unpack_from('<H',b,off+12+W-(4 if short else 0))[0] in m.etags:
                    eid=int.from_bytes(b[off+4:off+4+W],'little')
                    if eid in trip: mine.add(eid)
                    break
        if not mine: return best_all
        return max((trip[i] for i in mine),key=key)
    def _hdr_at(self, idb):
        """offset of the element header of id bytes idb: first occurrence followed (after the length) by the ElementHeader tag"""
        bj=self.bj; W=self.W; k=-1; lim=len(bj)-20
        while True:
            k=bj.find(idb,k+1)
            if k<0 or k>=lim: raise IndexError('no element header')
            if bj[k+W+4:k+W+6]==self.EHT: return k
    def template(self, tid):
        """returns dict with header/record/item bytes of existing element tid and the field offsets needed to patch them"""
        e=self.e; W=self.W; bj=self.bj; idb=struct.pack(self.IDF,tid); hs_=self.hs
        _h=list(e.m.find(tid)); _own=[h for h in _h if h[0]==self.pn]      # c3x-opusdiag 2026-11-23: an id can have copies in several partitions (Revit's incremental
        if not _h: raise IndexError('no record for %d'%tid)                   # save supersedes an edited element by a newer-partition copy); offsets must come from THIS partition's copy
        if not _own: raise ValueError('element %d has no record in %s (record in %s): open the Gen on that partition'%(tid,self.pn,sorted({h[0] for h in _h})))
        pn,i,r,log,q=_own[0]; rec=bytes(bj[i:q])
        hk=self._hdr_at(idb)
        Lh=struct.unpack_from('<I',bj,hk+W)[0]; hdr=bytes(bj[hk:hk+W+4+Lh])
        # zone record: a record (A,id,stamp,L,tag) with this id, valid chain (next A == L), not the element record itself nor its header
        cand=[]; k=-1
        while True:
            k=bj.find(idb,k+1)
            if k<0: break
            if k==i+4 or k<4: continue
            if bj[k+W+4:k+W+6]==self.EHT[:0] : pass
            if k+W+10>len(bj): continue
            L=struct.unpack_from('<I',bj,k+W+4)[0]; tag=struct.unpack_from('<H',bj,k+W+8)[0]
            if not (12<=tag<12+len(e.m.cls)) or tag==struct.unpack('<H',self.EHT)[0] or L>1000000 or k-4+hs_+L+4>len(bj): continue
            if struct.unpack_from('<I',bj,k-4+hs_+L)[0]!=L: continue
            if struct.unpack_from('<I',bj,k)[0] if False else False: pass
            cand.append(k)
        zk=[c for c in cand if c>i+len(rec)][0] if [c for c in cand if c>i+len(rec)] else cand[-1]
        zL=struct.unpack_from('<I',bj,zk+W+4)[0]; item=bytes(bj[zk:zk+W+4+4+zL]); self.itag=item[W+8:W+10]   # id..tag..body (no A)
        # row
        row=self._etrows()[tid]
        e.m.dec.log=[]; e.m.dec.trace=True
        e.m.dec.record(bj,hk-4,True); hlog=[(l[1],l[2]-hk,l[3]-hk,l[4]) for l in e.m.dec.log]
        return dict(tid=tid,rec=rec,hdr=hdr,item=item,row=row,hlog=hlog,log=[(l[1],l[2]-i,l[3]-i,l[4]) for l in log],cls=r['class'])
    def locate(self, tid):
        e=self.e; W=self.W; bj=self.bj; idb=struct.pack(self.IDF,tid); hs_=self.hs
        pn,i,r,log,q=e.trace(tid)
        hk=self._hdr_at(idb)
        hlen=W+4+struct.unpack_from('<I',bj,hk+W)[0]
        zs=[]; k=-1
        while True:
            k=bj.find(idb,k+1)
            if k<0: break
            if k==i+4 or k<4: continue
            L=struct.unpack_from('<I',bj,k+W+4)[0]; tag=struct.unpack_from('<H',bj,k+W+8)[0]
            if not (12<=tag<12+len(e.m.cls)) or tag==struct.unpack('<H',self.EHT)[0] or L>1000000 or k-4+hs_+L+4>len(bj): continue
            if struct.unpack_from('<I',bj,k-4+hs_+L)[0]!=L: continue
            if k>q: zs.append((k-4,hs_+L))
        return dict(hdr=(hk,hlen),rec=(i,q-i),zone=zs)
    def delete(self, tid):
        """remove element tid completely: header, record, zone records, ElemTable row (+count, counter untouched), partition header count"""
        L=self.locate(tid); pt=self.pt; bj=self.bj; ops=[]
        for (st,ln) in L['zone']+[L['rec']]:
            # c5x-opusdiag 2026-11-23: carry the CURRENT A (predecessor length) forward, read when the op runs: a replace_existing of the
            # predecessor (op keyed past its end, runs first) has already rewritten it; the captured original A left a stale back-link
            # (2026 level delete opm_lvldel26_2607: record 2609 grew 332 -> 402, successor A stayed 332)
            A=bytes(bj[st:st+4]); ops.append((st,lambda st=st,ln=ln,A=A: pt.replace(st,ln+4,pt.read_cur(st,4) if hasattr(pt,'read_cur') else A)))
        hk,hl=L['hdr']
        if hk==0: ops.append((0,lambda: pt.replace(0,hl+4,b'')))
        else: ops.append((hk-4,lambda: pt.replace(hk-4,hl+8,bytes(bj[hk-4:hk]))))
        self.edits=getattr(self,'edits',[])+ops; self.deleted=getattr(self,'deleted',[])+[tid]
    def add_deletion_children(self, tid, new_ids):
        """append new_ids (e.g. hosted instances) to element tid's header deletion list (ElementParents.m_deletion) - the host then regenerates when a child changes"""
        W=self.W; bj=self.bj; T=self.template(tid); hl={n:(o,e) for n,o,e,_ in T['hlog']}; d0,d1=hl['ElementParents.m_deletion']
        L=self.locate(tid); hk,hlen=L['hdr']; old=bytes(bj[hk:hk+hlen]); assert old==T['hdr']
        new=bytearray(old[:d0]); cnt=struct.unpack_from('<I',old,d0)[0]; new+=struct.pack('<I',cnt+len(new_ids))+old[d0+4:d1]+b''.join(struct.pack(self.IDF,i) for i in new_ids)+old[d1:]
        struct.pack_into('<I',new,W,len(new)-W-4); pt=self.pt
        self.edits=getattr(self,'edits',[])+[(hk,lambda: pt.replace(hk,hlen+4,bytes(new)+struct.pack('<I',len(new)-W-4)))]
    def replace_existing(self, tid, hdr=None, rec=None):
        """replace the header and/or element record of an EXISTING element (sizes may change). hdr = [id][Lh].. as template()['hdr'];
        rec = full record as template()['rec'] (A,id,stamp,L,..; restamped here); the next header/record's A link is rewritten"""
        W=self.W; pt=self.pt; L=self.locate(tid); ops=[]
        if rec is not None:
            i,ln=L['rec']; old=bytes(self.bj[i:i+ln])
            # c2x-opusadds 2026-11-27: bytes 0..4 of a record are the PREDECESSOR's length link (A == previous L). A record carried from
            # another file (Revit witness) holds THAT file's predecessor length; keeping it made Revit drop the predecessor element
            # (VM ar23x: rooms 222953/223200 before carried 223201/222955, plus their tags). Keep this file's own link.
            r=self.stamp(old[:4]+bytes(rec)[4:])
            def f(i=i,ln=ln,r=r,old=old):
                pt.replace(i+ln,4,struct.pack('<I',len(r)-self.hs))      # next record's A (may sit in the next member)
                _spans(pt,i,old,r)
            ops.append((i+ln+0.5,f))      # keyed past the record end: runs before inserts at i or i+4 (441 is the first record of the region)
        if hdr is not None:
            hk,hlen=L['hdr']; h=bytearray(hdr); struct.pack_into('<I',h,W,len(h)-W-4)
            oh=bytes(self.bj[hk:hk+hlen])
            def fh(hk=hk,hlen=hlen,h=bytes(h),oh=oh): pt.replace(hk+hlen,4,struct.pack('<I',len(h)-W-4)); _spans(pt,hk,oh,h)
            ops.append((hk+0.5,fh))
        self.edits=getattr(self,'edits',[])+ops
    def add(self, hdr, rec, item):
        """hdr/item/rec already patched for the new id (id taken from rec header)"""
        W=self.W; nid=self.nextid; self.nextid+=1; return nid
    def stamp(self,rec):
        W=self.W; hs=self.hs; r=bytearray(rec)
        struct.pack_into('<I',r,4+W+4,len(r)-hs); struct.pack_into('<I',r,4+W,zlib.adler32(bytes(r[4+W+8:]))&0xffffffff); return bytes(r)
    def _finish_delete(self):
        e=self.e; dl=set(self.deleted); W=self.W; RW=self.RW; pt=self.pt
        def fn(raw):
            n=struct.unpack_from('<I',raw,2)[0]; rows=raw[6:]; keep=[rows[k*RW:(k+1)*RW] for k in range(n) if int.from_bytes(rows[k*RW:k*RW+W],'little') not in dl]
            out=bytearray(raw[:6]); struct.pack_into('<I',out,2,len(keep)); out+=b''.join(keep)+rows[n*RW:]; return bytes(out)
        e.global_edit('Global/ElemTable',fn); pt.hdr_dn=-len(dl)
        fs=[f for _,f in getattr(self,'latest_edits',[])]
        if fs:
            def comp(raw):
                for f in fs: raw=f(raw)
                return raw
            e.global_edit('Global/Latest',comp)
    def commit(self, dst, templ_row=None):
        e=self.e; pt=self.pt; W=self.W; bj=self.bj; hs=self.hs
        n=len(self.new)
        if n and not int(os.environ.get('HDR_SKIP') or 0) and not os.environ.get('RVT_FRONT_NEW_OK'):      # c4x-rvtdiff 387: see frontnew.py (VM 374/384: skip 0 on a base with its own front elements mispairs bounding boxes silently)
            import frontnew; _fn=frontnew.front_new_count(bj,W)
            if _fn: raise ValueError('REFUSED: the base already has %d new element(s) at the front of its header chain (Revit-made edits or an earlier writer add); a front insert would be paired with the wrong records by Revit (bounding boxes mispaired in the VM); nothing written. Lab override RVT_FRONT_NEW_OK=1' % _fn)
        if n==0:
            for off,fn in sorted(list(getattr(self,'edits',[])),key=lambda x:-x[0]): fn()
            if getattr(self,'deleted',None): self._finish_delete()
            e.save(dst); return
        _EMPTY=(b'\xff'*W+b'\0'*8)+(b'\xff'*W+b'\x01\0\0\0'+b'\0'*8)*2      # W=4 (2020-2023): 44 B, Revit 2023 empty /57 of rst_basic (c3x-opusdiag 2026-11-30)
        if bytes(bj)==_EMPTY:               # c3x-opusdiag 2026-11-23 experiment: EMPTY partition stub (Revit 2025 Electrical /34 = header-chain,
            q_rec=W+4; q_item=2*W+16        # record-chain and item-zone terminators only): records go before the record terminator, items before the item terminator
        else:
            p=-4
            while True:
                p+=self.hsh+struct.unpack_from('<I',bj,p+self.hsh-4)[0]
                if bj[p+self.hsh:p+self.hsh+2]!=self.EHT: break
            if struct.unpack_from('<I',bj,p+self.hsh-4)[0]==0 and bj[p+4:p+4+W]==b'\xff'*W: p+=self.hsh      # terminator record (id -1, L 0)
            q_rec=p          # A of the first element record: the ElementHeader chain ends here
        _o=pt.offs()
        for _k,_m in enumerate(pt.mem): _m['hs']=self.hsh if _o[_k+1]<=q_rec+4 else self.hs
        if bytes(bj)!=_EMPTY:
            _pat=bytes.fromhex('02000000')+struct.pack('<H',e.m.sch.by['SerializedDummy']+12); _ids=set(e.m.ids); _j=-1; sit0=None
            while True:      # first serialized dummy item (same rule as a full scan, via bytes.find)
                _j=bj.find(_pat,_j+1)
                if _j<0: break
                k=_j-(W+4)
                if 8<=k<len(bj)-22 and struct.unpack_from(self.IDF,bj,k)[0] in _ids: sit0=k; break
            if sit0 is None: raise ValueError('no serialized dummy item')
            q_item=sit0-4
        # chains
        items=b''.join(it+struct.pack('<I',struct.unpack_from('<I',it,W+4)[0]) for (_,_,it,_) in self.new)
        recs=b''; prevL=None
        for k,(_,rec,_,_) in enumerate(self.new):
            L=len(rec)-hs
            recs+=(rec[4:] if k==0 else struct.pack('<I',prevL)+rec[4:]); prevL=L
        recs+=struct.pack('<I',prevL)
        hdrs=b''
        for (h,_,_,_) in self.new:
            Lh=struct.unpack_from('<I',h,W)[0]; hdrs+=h+struct.pack('<I',Lh)
        # descending offsets: item zone, records, headers
        assert q_item>q_rec
        ins=q_rec+4
        for _ in range(int(os.environ.get('REC_SKIP','0'))):          # experiment: Revit saves recently touched elements first (GCSTracker, then new ones)
            ins=ins-4+hs+struct.unpack_from('<I',bj,ins-4+4+W+4)[0]+4
        hpos=0      # c2x-opusadds 2026-11-27: HDR_SKIP was only honoured by the front-new guard above (it disabled the refusal) while the headers still went to offset 0 = the silent mispair of VM 374/384; place them after HDR_SKIP headers as edit-lab rvtgen_e does (VM 379/381 PASS layout)
        for _ in range(int(os.environ.get('HDR_SKIP','0')) if os.environ.get('RVTGEN_HDRSKIP_POS','1')!='0' else 0): hpos+=W+4+struct.unpack_from('<I',bj,hpos+W)[0]+4      # RVTGEN_HDRSKIP_POS=0: pre-fix behaviour (headers at 0), test only
        _hk=int(os.environ.get('HDR_SKIP','0') or 0) if os.environ.get('RVTGEN_HDRSKIP_POS','1')!='0' else 0
        if os.environ.get('REC_SKIP') and int(os.environ['REC_SKIP'])!=_hk and not os.environ.get('RVTGEN_SKIP_MISMATCH_OK'):
            raise ValueError('REFUSED: HDR_SKIP=%d but REC_SKIP=%s: headers and records would be paired out of order (VM 374b/375 silent drop); nothing written'%(_hk,os.environ['REC_SKIP']))
        hid=[]; _p=0      # c2x-opusadds 2026-12-03 q96: ids of the HDR_SKIP leading headers; computed for both blocks below (was only set without REC_SKIP -> UnboundLocalError on HDR_SKIP+REC_SKIP chained adds)
        for _ in range(_hk): hid.append(int.from_bytes(bj[_p:_p+W],'little')); _p+=W+4+struct.unpack_from('<I',bj,_p+W)[0]+4
        if _hk and not os.environ.get('REC_SKIP') and os.environ.get('RVTGEN_RECSKIP_FOLLOW','1')!='0':
            # c4x-opusadds 2026-11-30 q129: Revit keeps the record chain in header-chain order (witness ch25f floor.rvt: record offsets rise along
            # the header chain, new block included). HDR_SKIP moved only the headers, so the chained floor got headers [old8,new8] over records
            # [new8,old8] = VM CorruptModel (q53 ch2). Records now skip the same leading elements; refuse if those are not the same ids in order.
            rid=[]
            for _ in range(_hk): rid.append(int.from_bytes(bj[ins:ins+W],'little')); ins=ins-4+hs+struct.unpack_from('<I',bj,ins-4+4+W+4)[0]+4
            if rid!=hid: raise ValueError('REFUSED: header chain and record chain disagree on the first %d elements (headers %s, records %s); a skip insert would mispair them; nothing written'%(_hk,hid[:4],rid[:4]))
        if _hk and os.environ.get('RVTGEN_ITEMSKIP_FOLLOW','1')!='0' and bytes(bj)!=_EMPTY:
            # c4x-opusadds 2026-11-30 q138: the serialized-dummy item zone is a THIRD positional chain. Revit witness (ch25f floor.rvt): items
            # appear in header-chain order (new SketchPlane item after the 43 front items). q129 ch3 had items [new,old] under headers
            # [old8,new8]: Revit opened it but swapped the geometry of the two floors (VM: 7 untouched ids with the other floor's bbox).
            # Items now go after the items of the HDR_SKIP elements; refuse unless those items are consecutive at the zone start.
            hset=set(hid); p=q_item+4; seen=[]
            while p+W+10<=len(bj):
                i=int.from_bytes(bj[p:p+W],'little')
                if i not in hset or bj[p+W+8:p+W+10]!=self.itag: break
                seen.append(i); p+=W+8+struct.unpack_from('<I',bj,p+W+4)[0]+4
            if seen!=[i for i in hid if i in set(seen)]: raise ValueError('REFUSED: item zone order %s disagrees with header order of the skipped elements; nothing written'%seen[:4])
            _rest=hset-set(seen); _pat=bytes.fromhex('02000000')+self.itag; _j=p-1
            while _rest:
                _j=bj.find(_pat,_j+1)
                if _j<0: break
                if int.from_bytes(bj[_j-(W+4):_j-4],'little') in _rest: raise ValueError('REFUSED: an item of a skipped element lies after the insert point; nothing written')
            q_item=p-4
        _ins=(lambda p,d: (inplace_guard(pt,p),pt.replace(p,0,d))[1]) if os.environ.get('RVTGEN_INPLACE') else pt.insert_at      # c4x-rvtdiff 370: refuse early when the target member is a piece of a record cut mid-record      # c4x-rvtdiff EXPERIMENT: insert INTO the existing member and let cascade() carry the overflow forward (Revit's own layout: +1 member, not +2 new tiny ones); default unchanged
        ops=[(q_item+4,lambda: _ins(q_item+4,items)),(ins,lambda: _ins(ins,recs)),(hpos,lambda: _ins(hpos,hdrs))]+list(getattr(self,'edits',[]))
        for off,fn in sorted(ops,key=lambda x:-x[0]): fn()
        pt.hdr_dn=n-len(getattr(self,'deleted',[]) or [])
        # ElemTable
        rows=self.rows
        def fn(raw):
            cnt=struct.unpack_from('<I',raw,2)[0]; body=raw[6:]
            out=bytearray(raw[:6]); struct.pack_into('<I',out,2,cnt+len(rows)); out+=body[:cnt*self.RW]+b''.join(rows)+body[cnt*self.RW:]
            struct.pack_into('<I',out,len(out)-self.CTR,self.nextid-1); return bytes(out)
        if not getattr(self,'skip_elemtable',False): e.global_edit('Global/ElemTable',fn)
        fs=[f for _,f in getattr(self,'latest_edits',[])]
        if fs:
            def comp(raw):
                for f in fs: raw=f(raw)
                return raw
            e.global_edit('Global/Latest',comp)
        e.save(dst)
