"""gen_cascade: duplicate a TYPE that owns private sub-elements (text type, dimension type: CategoryElem/GStyleElem/FontElem) the way
Revit's ElementType.Duplicate does (c5x-opusdiag 2026-11-23, VM twin tools/rvt_revit_duptype on the 2025 Electrical sample):
the type + every element in the closure of its header deletion lists (ElementParents.m_deletion) is cloned, every id of that closure
is remapped inside the records/headers/items, and every cloned CategoryElem is registered in Global/Latest exactly like Revit does:
  (a) the sorted (u64 parent category, u64 subcategory) pair list gains (parent, new category);
  (b) the sorted (u64 category, u64 gstyle, u32 1) map that follows it gains (new category, new gstyle, 1); both counts +1.
A single-record clone sharing the source's category/font is silently dropped by Revit 2025 (VM cases41); this is the fix candidate.
Fail-closed: refuses closures with classes other than CategoryElem/GStyleElem/FontElem, any closure id found elsewhere in Latest,
a root registered in a sorted Latest id list, or a residual source id left in any cloned byte string.
--twin FILE --twin-part P: rebuild with the twin's ids/name and compare byte for byte with Revit's own records (offline proof)."""
import sys,struct,os,argparse,gc; sys.path.insert(0,'~/rvt-research/write-lab'); sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import rvtgen,genlib
OK_SUB={'CategoryElem','GStyleElem','FontElem'}
def die(msg): sys.exit('REFUSED: '+msg+'; nothing written')
def dependents(g,eid):
    """elements whose header deletion list names eid (they die with it); same rule as edit-lab rvtedit.dependents"""
    import bisect
    W=g.W; bj=g.bj; EHT=g.EHT; starts=[]; q=0
    while bj[q+W+4:q+W+6]==EHT: starts.append(q); q+=W+4+struct.unpack_from('<I',bj,q+W)[0]+4
    hend=q; idb=struct.pack(g.IDF,eid); owners=set(); k=-1
    while True:
        k=bj.find(idb,k+1)
        if k<0 or k>=hend: break
        owners.add(starts[bisect.bisect_right(starts,k)-1])
    out=[]
    for hk in sorted(owners):
        oid=int.from_bytes(bj[hk:hk+W],'little',signed=True)
        if oid==eid: continue
        d=g.e.m.dec; d.log=[]; d.trace=True; d.record(bj,hk-4,True)
        if any(l[1]=='ElementParents.m_deletion' and _names(bj,l,W,idb,eid) for l in d.log): out.append(oid)
    return sorted(set(out))
def _names(bj,l,W,idb,eid):
    """c3x-opusmoves 2026-11-23: test the list bytes (u32 count + W-byte ids); the logged value is cut at 60 chars (rvt_decode.py), so 'EID(n)' in str() missed ids past the 5th/6th entry"""
    o,e=l[2],l[3]; c=struct.unpack_from('<I',bj,o)[0] if e-o>=4 else -1
    if e-o==4+c*W: return idb in {bytes(bj[o+4+j*W:o+4+(j+1)*W]) for j in range(c)}
    return ('EID(%d)'%eid) in str(l[4])
def closure(g,root):
    """root + the private sub-elements that die with it (CategoryElem/GStyleElem/FontElem, transitively); other dependents
    (instances of the type) are users, reported and not cloned"""
    T={root:g.template(root)}; todo=[root]; users=[]
    while todo:
        t=todo.pop(0)
        for d in dependents(g,t):
            if d in T: continue
            try: Td=g.template(d)
            except Exception as ex: die('dependent %d of %d not decodable in %s (%s)'%(d,t,g.pn,ex))
            if Td['cls'] in OK_SUB: T[d]=Td; todo.append(d)
            else: users.append((d,Td['cls']))
    if users: print('dependents not cloned (users of the type):',users[:10],len(users))
    return T
def remap_rec(T,M,W,IDF):
    rec=bytearray(T['rec']); n=0
    old=int.from_bytes(rec[4:4+W],'little',signed=True)
    rec[4:4+W]=struct.pack(IDF,M[old])
    for nm,o,e,_ in T['log']:
        if nm in ('Identifier.m_id64','Identifier.m_id') and e-o==W:      # c3x-opusdiag 11-29: 2020-2023 (W=4) log the id leaf as Identifier.m_id; m_id64 only left every id field of a 2023 clone unmapped
            v=int.from_bytes(rec[o:e],'little',signed=True)
            if v in M: rec[o:e]=struct.pack(IDF,M[v]); n+=1
    return rec,n
def remap_all(b,M,IDF):
    b=bytearray(b)
    for s,d in M.items(): genlib.rep(b,struct.pack(IDF,s),struct.pack(IDF,d))
    return bytes(b)
def residual(b,M,IDF,skip=0): return [s for s in M if struct.pack(IDF,s) in bytes(b[skip:])]
def build(g,T,M,name,tr,clear10=True,episode=None):
    """returns [(hdr,rec,item,row,nid)] in new-id order"""
    W=g.W; IDF=g.IDF; out=[]
    for s in sorted(M,key=lambda s:M[s]):
        t=T[s]; rec,n=remap_rec(t,M,W,IDF)
        if s==ROOT and name is not None:
            L={nm:(o,e) for nm,o,e,_ in t['log']}
            if 'SymbolInfo.m_name' not in L: die('root %d has no SymbolInfo.m_name'%s)
            o,e=L['SymbolInfo.m_name']; rec[o:e]=genlib.ustr(name)
        r=residual(rec,M,IDF,skip=4+W+8)
        if r: die('record of %d still holds source ids %s outside logged id fields'%(s,r))
        rec=g.stamp(bytes(rec))
        hdr=bytearray(remap_all(t['hdr'],M,IDF)); item=remap_all(t['item'],M,IDF)
        for fn,o,e,v in t['hlog']:
            if fn in ('ElementParents.m_deletion','ElementParents.m_regenOnly','ElementParents.m_nonDetermRegenChildren') and e-o>=4:
                c=struct.unpack_from('<I',hdr,o)[0]
                if e-o==4+c*W:      # Revit keeps these id lists sorted (twin: the type's m_deletion lists its sub-elements in id order)
                    ids=sorted(int.from_bytes(hdr[o+4+k*W:o+4+(k+1)*W],'little',signed=True) for k in range(c))
                    hdr[o+4:e]=b''.join(i.to_bytes(W,'little',signed=True) for i in ids)
            if fn=='EpisodeId.m_id' and episode is not None and s==ROOT and e-o==4:      # experiment: Revit stamps the new type with its save episode
                struct.pack_into('<I',hdr,o,episode)
            if fn=='ElementHeader.m_abFlags4Bytes' and clear10 and e-o==4:      # Revit's fresh duplicates have bit 0x10 clear (twin)
                struct.pack_into('<I',hdr,o,struct.unpack_from('<I',hdr,o)[0]&~0x10)
        hdr=bytes(hdr); row=bytearray(remap_all(t['row'],M,IDF))
        if tr is not None: struct.pack_into('<3I',row,8,*tr)      # None = keep the source row's triple (rvt_dup_type_gen does this; its FamilySymbol dups pass)
        out.append((hdr,rec,item,bytes(row),M[s]))
    return out
def family_edit(gv,F,M,subs,W,IDF):
    """Revit's Duplicate also edits the type's FAMILY (twin, 2025 Electrical, family 111028): FamilyBase.m_nextAbsorbedIndex += k,
    the sorted ElementIdIndexPairSet (u64 id, u32 index) of absorbed sub-elements gains (new sub, next index) for each cloned
    sub-element in new-id order, and the family header deletion list gains the new sub ids (sorted). The new type is NOT added.
    Returns (hdr, rec) for gv.replace_existing. Fail-closed on any other shape."""
    T=gv.template(F)
    if T['cls']!='Family': die('m_famId %d is a %s, not a Family'%(F,T['cls']))
    rec=bytearray(T['rec']); hdr=bytearray(T['hdr']); E=W+4
    nx=[(o,e) for n,o,e,_ in T['log'] if n=='FamilyBase.m_nextAbsorbedIndex']
    if len(nx)!=1 or nx[0][1]-nx[0][0]!=4: die('family %d: m_nextAbsorbedIndex not found once'%F)
    nxt=struct.unpack_from('<I',rec,nx[0][0])[0]
    src_subs=[s for s in subs]; sets=[]
    for n,o,e,_ in T['log']:
        if n=='ElementIdIndexPairSet.m_data' and e-o>=4:
            c=struct.unpack_from('<I',rec,o)[0]
            if e-o==4+c*E:
                ents=[(int.from_bytes(rec[o+4+k*E:o+4+k*E+W],'little',signed=True),struct.unpack_from('<I',rec,o+4+k*E+W)[0]) for k in range(c)]
                if all(x in dict(ents) for x in src_subs): sets.append((o,e,ents))
    if len(sets)!=1: die('family %d: %d absorbed-id sets hold all source sub-elements %s (need 1)'%(F,len(sets),src_subs))
    o,e,ents=sets[0]
    if [x for x,_ in ents]!=sorted(x for x,_ in ents): die('family %d: absorbed set not sorted'%F)
    if nxt<=max(i for _,i in ents): die('family %d: next absorbed index %d not above the set'%(F,nxt))
    add=[(M[s],nxt+k) for k,s in enumerate(sorted(src_subs,key=lambda s:M[s]))]
    ents=sorted(ents+add); struct.pack_into('<I',rec,nx[0][0],nxt+len(add))
    rec[o:e]=struct.pack('<I',len(ents))+b''.join(x.to_bytes(W,'little',signed=True)+struct.pack('<I',i) for x,i in ents)
    dl=[(o2,e2) for n,o2,e2,_ in T['hlog'] if n=='ElementParents.m_deletion']
    if len(dl)!=1: die('family %d: header deletion list not found once'%F)
    d0,d1=dl[0]; c=struct.unpack_from('<I',hdr,d0)[0]
    if d1-d0!=4+c*W: die('family %d: deletion list span mismatch'%F)
    ids=[int.from_bytes(hdr[d0+4+k*W:d0+4+(k+1)*W],'little',signed=True) for k in range(c)]
    if not all(s in ids for s in src_subs): die('family %d: deletion list lacks source sub-elements'%F)
    ids=sorted(ids+[M[s] for s in src_subs]); hdr[d0:d1]=struct.pack('<I',len(ids))+b''.join(x.to_bytes(W,'little',signed=True) for x in ids)
    struct.pack_into('<I',hdr,W,len(hdr)-W-4)
    return bytes(hdr),bytes(rec)
def root_latest_hits(raw,root):
    """c3x-opusdiag 11-28 (queue 39, Revit 2025 twin of family-less text type 10352): classify every Latest occurrence of a family-less
    type root: ('group', s, n) = inside a sorted id list [u32 key][u32 n][n x u64] (Revit inserts the new type there, n+1);
    ('table', k) = in a consecutive (u32 index, u64 id) table (Revit leaves it unchanged). Anything else: die (unknown registration)."""
    pb=struct.pack('<q',root); out=[]; k=raw.find(pb)
    while k>=0:
        hit=None
        for j in range(0,4096):
            st=k-8*j
            if st<8: break
            n=struct.unpack_from('<I',raw,st-4)[0]
            if n>j and n<100000 and st+8*n<=len(raw):
                ids=[struct.unpack_from('<q',raw,st+8*x)[0] for x in range(n)]
                if all(0<ids[x]<ids[x+1] for x in range(n-1)) and ids[j]==root: hit=('group',st,n); break
        if hit is None and k>=16 and k+20<=len(raw):
            i0=struct.unpack_from('<I',raw,k-4)[0]
            if struct.unpack_from('<I',raw,k-16)[0]==i0-1 and struct.unpack_from('<I',raw,k+8)[0]==i0+1: hit=('table',k)
        if hit is None: die('family-less root %d: Latest occurrence at %d is neither a sorted group list nor an (index, id) table (unknown registration)'%(root,k))
        out.append(hit); k=raw.find(pb,k+1)
    if sum(1 for h in out if h[0]=='group')!=1: die('family-less root %d: %d group-list registrations in Latest (need exactly 1)'%(root,sum(1 for h in out if h[0]=='group')))
    return out
def group_insert(raw,root,new):
    """insert new into the one sorted group list holding root (Revit twin: count 7 -> 8, new id in sorted position)"""
    g=[h for h in root_latest_hits(raw,root) if h[0]=='group'][0]; _,st,n=g
    ids=sorted([struct.unpack_from('<q',raw,st+8*x)[0] for x in range(n)]+[new])
    if len(set(ids))!=n+1: die('new id %d already in the group list'%new)
    return raw[:st-4]+struct.pack('<I',n+1)+b''.join(struct.pack('<q',x) for x in ids)+raw[st+8*n:]
def family_members(seed,gv,fam,pn,skip):
    """ids in partition pn whose Element.m_famId == fam (candidates: records containing the 8-byte id, then the decoded field); refuses
    when a record OUTSIDE pn and the newest element partition carries fam as m_famId (layout not seen in a Revit twin)"""
    import vcheck, gen_fill_rules as R
    P=vcheck._parts(seed); pb=fam.to_bytes(getattr(gv,'W',8),'little',signed=True); out=[]   # c3x-opusdiag 11-30: W=4 ids in 2020-2023
    newest=R.newest_element_partition(seed)
    for q,d in P.items():
        for i,b in d['rec'].items():
            if i in skip or not any(pb in x for x in b): continue
            if q!=pn:
                if q==newest: continue      # a member in a newer partition (HVAC 55629 in /24): Revit's twin does not copy it
                die('family %d member candidate %d lives in %s (neither the Family partition %s nor the newest): not modelled'%(fam,i,q,pn))
            t=gv.template(i); f=[x for x in t['log'] if x[0]=='Element.m_famId']
            if f and f[0][3]=='EID(%d)'%fam: out.append(i)
    return sorted(out)
def counter_lookalikes(raw,t):
    """c3x-opusdiag 11-28: positions where the 8 bytes of a SMALL id t are only a byte-shifted view of a run of consecutive u32 counters
    (2025 Structural sample: u32 100000..100003 at stride 20 read one byte later give the u64 390 = GStyleElem 390 four times, so the
    count check refused type 388 as 'unknown registration'; the run is not monotonic: 100001, 100000, 100002, 100003). A hit at k is a
    look-alike iff the u32 at k-1 is v with v & 0xff != 0 and some stride d in 4..64 holds, at k-1-d or k-1+d, another u32 with the same
    upper 24 bits and a different value (a counter table). A real 8-byte id registration has no such neighbour."""
    pb=struct.pack('<q',t); out=[]; k=raw.find(pb)
    while k>=0:
        if k>=1 and k+3<=len(raw):
            v=struct.unpack_from('<I',raw,k-1)[0]
            if v&0xff and (v>>8)==(t&0xffffff):
                for d in range(4,65):
                    a=k-1-d; b=k-1+d
                    if any(0<=x and x+4<=len(raw) and (struct.unpack_from('<I',raw,x)[0]>>8)==(v>>8) and struct.unpack_from('<I',raw,x)[0]!=v for x in (a,b)): out.append(k); break
        k=raw.find(pb,k+1)
    return out
def _latest_pairlist_w4(out,sc):
    """c3x-opusdiag 11-29 (queue 104, Revit 2023 rst_basic Global/Latest decoded): with 4-byte ids the same two structures as W=8 are
    stored at width 4: u32 n + n x (parent i32, sub i32) sorted (parents may be positive: 75 of 616), IMMEDIATELY followed by
    u32 mc + mc x (cat i32, kind u32, gstyle i32) sorted by (cat, kind), kind in {1,2,3}. Returns (s, n, mstart, mc) of the unique
    list holding sc as a sub, else dies."""
    I=lambda o: struct.unpack_from('<i',out,o)[0]
    sb=struct.pack('<i',sc); hits=[]; k=out.find(sb)
    while k>=0: hits.append(k); k=out.find(sb,k+1)
    found=[]
    for k in hits:
        for j in range(0,20000):
            s=k-4-8*j
            if s<4: break
            n=I(s-4)
            if n<=j or n>200000 or s+8*n+4>len(out): continue
            ents=[(I(s+8*x),I(s+8*x+4)) for x in range(n)]
            if ents!=sorted(ents): continue
            ms=s+8*n; mc=I(ms)
            if mc<=0 or ms+4+12*mc>len(out): continue
            me=[(I(ms+4+12*x),I(ms+4+12*x+4),I(ms+4+12*x+8)) for x in range(mc)]
            if not {m[1] for m in me}<={1,2,3} or [(a,b) for a,b,_ in me]!=sorted((a,b) for a,b,_ in me): continue
            found.append((s,n,ms,mc)); break
    found=sorted(set(found))
    if len(found)!=1: die('category %d: %d candidate 4-byte pair lists in Latest (need 1)'%(sc,len(found)))
    return found[0]
def latest_edit_w4(raw,cats,closure_ids=(),extra_ok=None):
    """W=4 (Revit 2020-2023) twin of latest_edit; same counting rule (u32 occurrences, no counter look-alike discount: a spurious
    4-byte hit makes the count disagree and refuses, fail-closed)"""
    want={}
    for sc,nc,gs in cats:
        want[sc]=1+len(gs)
        for x,_ in gs: want[x]=want.get(x,0)+1
    for t in closure_ids:
        c=raw.count(struct.pack('<i',t))-(extra_ok or {}).get(t,0)
        if c!=want.get(t,0): die('closure id %d occurs %d times (4-byte) in Latest, expected %d (unknown registration)'%(t,c,want.get(t,0)))
    out=bytearray(raw)
    for sc,nc,gs in cats:
        s,n,ms,mc=_latest_pairlist_w4(bytes(out),sc)
        I=lambda o: struct.unpack_from('<i',out,o)[0]
        ents=[(I(s+8*x),I(s+8*x+4)) for x in range(n)]
        mine_p=[e for e in ents if e[1]==sc]
        if len(mine_p)!=1: die('category %d: %d pair entries (need 1)'%(sc,len(mine_p)))
        me=[(I(ms+4+12*x),I(ms+4+12*x+4),I(ms+4+12*x+8)) for x in range(mc)]
        mine=[m for m in me if m[0]==sc]; gmap=dict(gs)
        if not mine or {m[2] for m in mine}!=set(gmap): die('category %d: gstyle map has %s, record lists %s'%(sc,mine,gs))
        if any(e[1]==nc for e in ents) or any(m[0]==nc for m in me): die('new category %d already registered'%nc)
        me+=[(nc,m[1],gmap[m[2]]) for m in mine]; me.sort(key=lambda m:(m[0],m[1]))
        ents.append((mine_p[0][0],nc)); ents.sort()
        newblk=struct.pack('<I',n+1)+b''.join(struct.pack('<ii',*x) for x in ents)+struct.pack('<I',len(me))+b''.join(struct.pack('<iIi',*m) for m in me)
        out[s-4:ms+4+12*mc]=newblk
    return bytes(out)
def latest_edit(raw,cats,W,closure_ids=(),extra_ok=None):
    """cats = [(src_cat, new_cat, [(src_gs,new_gs)])]; inserts the pair-list and gstyle-map entries (formats: module doc)"""
    if W==4: return latest_edit_w4(raw,cats,closure_ids,extra_ok)
    def q(x,o): return struct.unpack_from('<q',x,o)[0]
    want={}
    for sc,nc,gs in cats:
        want[sc]=1+len(gs)      # one pair-list entry + one map entry per gstyle
        for x,_ in gs: want[x]=want.get(x,0)+1
    for t in closure_ids:      # every closure id must occur in Latest exactly as the two structures explain (else: unknown registration)
        c=raw.count(struct.pack('<q',t))-(extra_ok or {}).get(t,0)-len(counter_lookalikes(raw,t))
        if c!=want.get(t,0): die('closure id %d occurs %d times in Latest, expected %d (unknown registration)'%(t,c,want.get(t,0)))
    out=bytearray(raw)
    for sc,nc,gs in cats:
        sb=struct.pack('<q',sc); hits=[]; k=out.find(sb)
        while k>=0: hits.append(k); k=out.find(sb,k+1)
        pair=[k for k in hits if k>=8 and out[k-4:k]==b'\xff\xff\xff\xff' and q(out,k-8)<0]
        if len(pair)!=1: die('category %d: %d candidate (parent, sub) pair entries in Latest (need 1)'%(sc,len(pair)))
        p=pair[0]-8; parent=q(out,p)
        s=p
        while s-16>=0 and q(out,s-16)<0 and out[s-12:s-8]==b'\xff\xff\xff\xff': s-=16
        e=p
        while q(out,e+16)<0 and out[e+20:e+24]==b'\xff\xff\xff\xff': e+=16
        n=(e-s)//16+1
        if struct.unpack_from('<I',out,s-4)[0]!=n: die('pair list count %d != walked %d'%(struct.unpack_from('<I',out,s-4)[0],n))
        ents=[struct.unpack_from('<qq',out,s+16*k) for k in range(n)]
        if ents!=sorted(ents): die('pair list not sorted')
        mstart=s+16*n; mc=struct.unpack_from('<I',out,mstart)[0]
        ments=[struct.unpack_from('<qqI',out,mstart+4+20*k) for k in range(mc)]
        # multimap (category, gstyle, kind): kind 1/2 (projection/cut style), sorted by (category, kind)
        if [(m[0],m[2]) for m in ments]!=sorted((m[0],m[2]) for m in ments) or not {m[2] for m in ments}<={1,2}: die('gstyle map after the pair list not in the known form')
        mine=[m for m in ments if m[0]==sc]; gmap=dict(gs)
        if not mine or {m[1] for m in mine}!=set(gmap): die('category %d: gstyle map has %s, record lists %s'%(sc,mine,gs))
        ments+= [(nc,gmap[m[1]],m[2]) for m in mine]; ments.sort(key=lambda m:(m[0],m[2]))
        ents.append((parent,nc)); ents.sort()
        newblk=struct.pack('<I',n+1)+b''.join(struct.pack('<qq',*x) for x in ents)+struct.pack('<I',len(ments))+b''.join(struct.pack('<qqI',*m) for m in ments)
        out[s-4:mstart+4+20*mc]=newblk
    return bytes(out)
if __name__=='__main__':
    ap=argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('--src',type=int,required=True)
    ap.add_argument('--allow-no-family',action='store_true',help='c3x-opusdiag 11-28: a root with Element.m_famId=-1 is cloned with NO Family edit/copy/row change (Revit 2025 twin of family-less text type 10352: no existing element changes beyond session churn)')
    ap.add_argument('--tmpl-part',required=True); ap.add_argument('--part',required=True,help='build partition (must be the newest element partition)')
    ap.add_argument('--supersede-extra',help='lab: comma list of further existing ids copied byte-identical into the build partition with --supersede (rows unchanged)'); ap.add_argument('--name'); ap.add_argument('--bump-family-row',action='store_true',help='set the edited Family ElemTable row triple f1,f2 to the newest episode (Revit incremental-save twin: 111028 (534,1240,1007) -> (534,1253,1253))'); ap.add_argument('--triple-src',action='store_true',help='experiment: keep each source ElemTable row triple (like rvt_dup_type_gen) instead of the newest'); ap.add_argument('--episode',type=int,help='experiment: regen-history EpisodeId of the new type header (Revit twin: its new save episode)'); ap.add_argument('--keep-flag10',action='store_true',help='keep the source header flag bit 0x10 (Revit clears it on a fresh duplicate)'); ap.add_argument('--first-id',type=int); ap.add_argument('--supersede',choices=('family','family+src','family+src+members'),help='experiment (c3x-opusdiag 2026-11-23, Revit incremental twin): write the edited Family (and with family+src also unchanged copies of the source type + subs) as SUPERSEDING COPIES in the build partition, before the new elements, instead of patching the old-partition record; no ElemTable row change'); ap.add_argument('--twin'); ap.add_argument('--twin-part')
    a=ap.parse_args(); ROOT=a.src
    import gen_fill_rules as R
    yr=R.rvt_year(a.seed)
    if yr!=2025 and a.tmpl_part!=a.part and os.environ.get('WL_XPART_ANYYEAR')!='1': die('cross-partition clones are VM-proven on Revit 2025 only (cases39-43); file is %s'%yr)
    # c3x-opusdiag 11-28: WL_2026_RENAME_RECIPE=1 = the caller completes Revit 2026's rename-up layout (rvt_new_episode EP_RENAME_NEWEST +
    # EP_BUMP_F1_FROM + Family row -> new episode; VM cases94 PASS); without it the output alone is the cases42/44/90 drop layout
    if (yr or 0)>=2026 and len(R.header_partitions(a.seed))>1 and os.environ.get('WL_2026_RENAME_RECIPE')!='1': die('Revit %s file with several element partitions (VM cases42/44 drops)'%yr)
    newest=R.newest_element_partition(a.seed)
    if newest and a.part!=newest and not os.environ.get('WL_CASCADE_ANY_PART'): die('build partition %s is not the newest element partition %s (VM cases38)'%(a.part,newest))
    gt=rvtgen.Gen(a.seed,part=a.tmpl_part); T=closure(gt,ROOT); W=gt.W; IDF=gt.IDF
    cls={t:T[t]['cls'] for t in T}; print('closure',cls)
    if cls[ROOT] in OK_SUB: die('root %d is itself a sub-element class'%ROOT)
    bad={t:c for t,c in cls.items() if t!=ROOT and c not in OK_SUB}
    if bad: die('closure holds classes with unknown registration %s'%bad)
    L0={nm:(o,e) for nm,o,e,_ in T[ROOT]['log']}
    for f in R.owned_refs(T[ROOT]):
        o,e=L0[f]; v=int.from_bytes(T[ROOT]['rec'][o:e],'little',signed=True)
        if v>=0 and v not in T: die('owned field %s of %d points at %d outside the cascade'%(f,ROOT,v))
    for t,c in cls.items():      # ownership back-references must agree with the cascade
        Lt={nm:(o,e) for nm,o,e,_ in T[t]['log']}
        for f in ('CategoryElem.m_ownerId','FontElem.m_ownerId','GStyleElem.m_categoryId'):
            if f in Lt:
                o,e=Lt[f]; v=int.from_bytes(T[t]['rec'][o:e],'little',signed=True)
                if v not in T and not (f=='GStyleElem.m_categoryId' and False): die('%s of %d = %d is outside the cascade'%(f,t,v))
    fam=[int.from_bytes(T[ROOT]['rec'][o:e],'little',signed=True) for n,o,e,_ in T[ROOT]['log'] if n=='Element.m_famId']
    if len(fam)!=1 or (fam[0]<0 and not (a.allow_no_family and fam[0]==-1)): die('root %d has no family'%ROOT)
    FAM=fam[0] if fam[0]>=0 else None; print('family',FAM if FAM is not None else 'none')
    if FAM is None and (a.twin or a.bump_family_row): die('--twin/--bump-family-row need a family')
    del gt; gc.collect()
    g=rvtgen.Gen(a.seed,part=a.part)
    first=a.first_id or g.nextid
    if first<g.nextid: die('--first-id %d below the next free id %d'%(first,g.nextid))
    order=[ROOT]+sorted(t for t in T if t!=ROOT)
    M={s:first+k for k,s in enumerate(order)}; g.nextid=first+len(order)
    print('id map',M)
    tr=None if a.triple_src else g.best_triple(own_partition=True); print('triple',tr)
    built=build(g,T,M,a.name,tr,clear10=not a.keep_flag10,episode=a.episode)
    cats=[]
    for s,t in T.items():
        if cls[s]!='CategoryElem': continue
        L={nm:(o,e) for nm,o,e,_ in t['log']}; o,e=L['CategoryElem.m_gstyleIds']; c=struct.unpack_from('<I',t['rec'],o)[0]
        gsl=[int.from_bytes(t['rec'][o+4+k*W:o+4+(k+1)*W],'little',signed=True) for k in range(c)]
        if any(x not in M for x in gsl): die('category %d gstyle %s outside the cascade'%(s,gsl))
        cats.append((s,M[s],[(x,M[x]) for x in gsl]))
    import copy
    gv=copy.copy(g); gv.pn=a.tmpl_part; gv.pt=g.e.part(a.tmpl_part); gv.bj=g.e.m.parts[a.tmpl_part]['joined']; gv.edits=[]
    subs=[s for s in T if s!=ROOT]
    fh,fr=family_edit(gv,FAM,M,subs,W,IDF) if FAM is not None else (None,None)
    if a.twin:
        del g,gv; gc.collect(); tw=rvtgen.Gen(a.twin,part=a.twin_part); bad=0
        tf=tw.template(FAM)
        for nm,x,y in (('family rec',fr[4+W+8:],tf['rec'][4+W+8:]),('family hdr',fh,tf['hdr'])):
            if x!=y: bad+=1; print('DIFF',FAM,nm,len(x),len(y),[i for i in range(min(len(x),len(y))) if x[i]!=y[i]][:12])
        for hdr,rec,item,row,nid in built:
            t=tw.template(nid)
            for nm,x,y in (('rec',rec,t['rec'][4:]),('hdr',hdr,t['hdr']),('item',item,t['item'])):
                x=x[4:] if nm=='rec' else x
                if x!=y:
                    bad+=1; di=[i for i in range(min(len(x),len(y))) if x[i]!=y[i]]; print('DIFF',nid,nm,len(x),len(y),di[:12])
                    if nm=='hdr':
                        for fn,o,e,v in t['hlog']:
                            if any(o<=i<e for i in di): print('   field',fn,o,e,'ours',x[o:e].hex(),'twin',y[o:e].hex(),'src',T[[k for k in M if M[k]==nid][0]]['hdr'][o:e].hex())
            if row[:8]!=t['row'][:8] or row[20:]!=t['row'][20:]: bad+=1; print('DIFF',nid,'row',row.hex(),t['row'].hex())
        print('TWIN', 'EQUAL' if not bad else 'DIFFER %d'%bad); sys.exit(0 if not bad else 1)
    if a.supersede and FAM is not None:
        if a.part==a.tmpl_part: die('--supersede needs a build partition other than the template partition')
        tf=gv.template(FAM); g.new.append((fh,g.stamp(fr),tf['item'],FAM))      # Revit twin /35 order: Family copy, source copies, then the new elements
        if a.supersede in ('family+src','family+src+members'):
            for s_ in [ROOT]+sorted(t for t in T if t!=ROOT): g.new.append((T[s_]['hdr'],g.stamp(T[s_]['rec']),T[s_]['item'],s_))
        if a.supersede=='family+src+members':
            # c3x-opusdiag 11-28 (VM cases74/80/85 FAIL -> cases86 PASS, Revit 2025 HVAC twin): with the Family, Revit re-saves byte-identical
            # copies (rows unchanged) of every element whose Element.m_famId is that Family and that lives in the Family's partition; without
            # them an untouched FamilySymbol of the Family read Height/Width = None after open
            mem=family_members(a.seed,gv,FAM,a.tmpl_part,set(T)|{FAM})
            for s_ in mem:
                te=gv.template(s_); g.new.append((te['hdr'],g.stamp(te['rec']),te['item'],s_))
            print('family members copied',len(mem),mem[:8])
        for s_ in [int(x) for x in (a.supersede_extra or '').split(',') if x.strip()]:      # c3x-opusdiag 11-28 lab: Revit's HVAC twin also re-saves every element referencing the superseded Family (byte-identical copies, rows unchanged)
            if s_ in T or s_==FAM: die('--supersede-extra %d is already copied'%s_)
            te=gv.template(s_); g.new.append((te['hdr'],g.stamp(te['rec']),te['item'],s_))
        print('superseding copies',[x[3] for x in g.new])
    for hdr,rec,item,row,nid in built: g.new.append((hdr,rec,item,nid)); g.rows.append(row)
    if FAM is not None and not os.environ.get('WL_CASCADE_NO_FAMILY') and not a.supersede:      # experiment switch only
        gv.replace_existing(FAM,hdr=fh,rec=fr); g.edits=getattr(g,'edits',[])+gv.edits
    if a.bump_family_row:
        ep=(tr or g.best_triple(own_partition=True))[1]; RW=g.RW; _ge=g.e.global_edit
        def _bump(raw):
            n=struct.unpack_from('<I',raw,2)[0]; out=bytearray(raw); hit=0
            for k in range(n):
                o=6+RW*k
                if int.from_bytes(out[o:o+W],'little',signed=True)==FAM: struct.pack_into('<2I',out,o+12,ep,ep); hit+=1
            if hit!=1: die('family %d has %d ElemTable rows (need 1)'%(FAM,hit))
            return bytes(out)
        def _ge(name,fn,_orig=_ge):
            return _orig(name,(lambda raw: _bump(fn(raw))) if name=='Global/ElemTable' else fn)
        g.e.global_edit=_ge; print('family row f1,f2 ->',ep)
    if FAM is None:      # family-less root: Revit registers the new type in the source's sorted group list (queue 39 twin)
        def _lat(raw):
            hits=root_latest_hits(raw,ROOT); out=latest_edit(raw,cats,W,list(T),extra_ok={ROOT:len(hits)})
            return group_insert(out,ROOT,M[ROOT])
        g.latest_edits=[('Latest',_lat)]
    else:
        g.latest_edits=[('Latest',lambda raw: latest_edit(raw,cats,W,list(T)))]
    g.commit(a.out); print('ok',a.out,'new ids',sorted(M.values()))
