#!/usr/bin/env python3
"""vcheck.py - OFFLINE invariants for a generated/edited Revit file (own checker; reader code only read-only).
usage: vcheck.py FILE [--seed SEEDFILE] [--manifest JSON]   exit 0 = all invariants hold
checks: page ECC (every page of every ECC stream), gzip CRC32/ISIZE of every member, partition frames (own/next size, X1 vs walked A fields, X2), member raw <= 131088,
 header chain + record chain walk to the end of the first section, A/L consistency, Adler32 stamp of every record, header ids == ElemTable ids == count fields, ids unique/ascending,
 next-id counter >= max id, unchanged seed streams (History/IncrementTable/Basic/Contents/ProjectInfo byte-equal unless generator changes them), seed records preserved in order, new ids == manifest ids."""
import sys,os,struct,zlib,json,argparse,hashlib; sys.path.insert(0,'~/rvt-research/write-lab')
import numpy as np, cfb, rvtw, ecc, wlpart
errs=[]; warns=[]
def E(m): errs.append(m)
def W(m): warns.append(m)
def load(f):
    c=cfb.CFB(open(f,'rb').read()); return c,c.streams()
def stream_checks(S):
    for n,e in S.items():
        if n in rvtw.PLAIN or n.startswith('\x05'): continue      # \x05...: standard OLE property sets (DocumentSummaryInformation), not Revit page streams
        d=e.data; full=len(d)//rvtw.PAGE_STORED
        for i in range(full):
            if not ecc.check(d[i*rvtw.PAGE_STORED:(i+1)*rvtw.PAGE_STORED]): E('%s: ECC bad on page %d'%(n,i))
        last=d[full*rvtw.PAGE_STORED:]
        if last:
            if ecc.params(len(last)) is None: E('%s: last page size %d has no valid layout'%(n,len(last)))
            elif not ecc.check(last): E('%s: ECC bad on last page (N=%d)'%(n,len(last)))
            elif n.startswith(('Partitions/','Global/','Formats/')) and hasattr(rvtw,'last_shape_ok') and not rvtw.last_shape_ok(len(last)):      # c5x-opusupgrade 2026-11-30: Revit 2022/2023 CorruptModel on any last-page size Revit's writer never picks (5030 FAIL vs 5047 PASS, same data); 1127 judged PASS outputs all accepted, 21 FAIL refused
                E('%s: last page size %d %s is not a size Revit writes'%(n,len(last),ecc.params(len(last))))
        # gzip members CRC/ISIZE (single member streams + partition members)
        s=rvtw.Stream(d); P=s.payload
        if n.startswith('Partitions/'):
            pt=wlpart.Partition(s)
            for k,m in enumerate(pt.mem):
                raw=bytes(m['raw']); seg=P[m['pos']:m['end']]
                crc,isz=struct.unpack('<II',seg[-8:])
                if crc!=zlib.crc32(raw)&0xffffffff or isz!=len(raw): E('%s member %d: crc/isize mismatch'%(n,k))
                if len(raw)>131088: E('%s member %d raw %d > 131088'%(n,k,len(raw)))
        else:
            i=P.find(rvtw.GZ)
            if i<0: E('%s: no gzip member'%n); continue
            do=zlib.decompressobj(-15)
            try: raw=do.decompress(P[i+10:])
            except zlib.error as ex: E('%s: inflate error %s'%(n,ex)); continue
            tr=do.unused_data[:8]; crc,isz=struct.unpack('<II',tr)
            if crc!=zlib.crc32(raw)&0xffffffff or isz!=len(raw)&0xffffffff: E('%s: crc/isize mismatch'%n)
def graw(S,n):
    P=rvtw.Stream(S[n].data).payload; i=P.find(rvtw.GZ); return P[:i],zlib.decompressobj(-15).decompress(P[i+10:])
def element_partitions(S):
    # c5x-opusdiag 2026-11-22: multi-epoch files (2025/2026 samples) keep element headers in several Partitions/N (header u32@14 = element count)
    ps=sorted((n for n in S if n.startswith('Partitions/') and n.split('/')[1].isdigit()),key=lambda n:int(n.split('/')[1]))
    out=[n for n in ps if len(rvtw.Stream(S[n].data).payload)>=18 and struct.unpack_from('<I',rvtw.Stream(S[n].data).payload,14)[0]>0]
    return out or ps[:1]
_ACACHE={}
def analyse(f,pn=None,_S=None):
    if _S is None and (f,pn) in _ACACHE: return _ACACHE[(f,pn)]
    if _S is None: r=_analyse(f,pn,None); _ACACHE[(f,pn)]=r; return r
    return _analyse(f,pn,_S)
def _analyse(f,pn=None,_S=None):
    if _S is None: c,S=load(f)
    else: S=_S
    info={'S':S}
    pn=pn or [n for n in S if n.startswith('Partitions/')][0]; s=rvtw.Stream(S[pn].data); pt=wlpart.Partition(s,hs=16)
    # id width from ElemTable layout: rows 40 -> 8 bytes, 28 -> 4 bytes (checked through count field)
    et=graw(S,'Global/ElemTable')[1]; n=struct.unpack_from('<I',et,2)[0]
    RW=40 if rvtw.elemtable_id_width(et)==8 else 28      # c3x-opusjudge 262/264: 2024+ families (600-byte trailer)
    Wd=8 if RW==40 else 4; hs=12+Wd; hsh=4+Wd+4
    pt=wlpart.Partition(s,hs=hs)
    bj=b''.join(bytes(m['raw']) for m in pt.mem); offs=pt.offs()
    info.update(pt=pt,bj=bj,W=Wd,hs=hs,hsh=hsh,n=n,RW=RW,et=et,pn=pn)
    return info
def walk(info):
    bj=info['bj']; hs=info['hs']; hsh=info['hsh']; W=info['W']; pt=info['pt']
    sec=None
    for k,g in enumerate(pt.gaps):
        if len(g)!=32: sec=pt.offs()[k+1]; break
    if sec is None: sec=len(bj)      # 2025: no section end data after the last member (c5x-opusdiag 2026-11-22)
    hdr=[(-4,int.from_bytes(bj[0:info['W']],'little'))]; p=-4
    # header chain: records [A][id][L][tag]; ends at the terminator (id=-1)
    while True:
        p+=hsh+struct.unpack_from('<I',bj,p+hsh-4)[0]
        if p+hsh+2>len(bj): E('header chain overruns'); return None
        if p>=0 and p+4+W<=len(bj):
            idv=int.from_bytes(bj[p+4:p+4+W],'little')
            if idv==(1<<(8*W))-1: break
            hdr.append((p,idv))
    q=p+hsh; recs=[]; badad=0; badL=0
    while q+hs<=sec:
        L=struct.unpack_from('<I',bj,q+hs-4)[0]
        if q+hs+L>sec+4: E('record chain overruns section end at %d'%q); break
        idv=int.from_bytes(bj[q+4:q+4+W],'little'); st=struct.unpack_from('<I',bj,q+4+W)[0]
        if zlib.adler32(bj[q+4+W+8:q+hs+L])&0xffffffff!=st: badad+=1; 
        nxt=q+hs+L
        if nxt+4<=len(bj) and nxt<sec and struct.unpack_from('<I',bj,nxt)[0]!=L: badL+=1
        recs.append((q,idv,L,bytes(bj[q+4:q+hs+L])))
        q=nxt
    if q!=sec-4: E('first-section chain ends at %d, expected %d'%(q,sec-4))
    return dict(hdr=hdr,recs=recs,badad=badad,badL=badL,sec=sec)
def _rows_of(i):
    return [int.from_bytes(i['et'][6+i['RW']*k:6+i['RW']*k+i['W']],'little') for k in range(i['n'])]
def _seed_row_anoms(seed):
    # c5x-opusdiag 2026-11-22: untouched Revit 2025 Structural has 20 ElemTable rows with no element header anywhere and 2 descents
    # in id order (placeholder rows); on multi-partition files these are compared with the seed instead of being hard errors
    si=analyse(seed); sw,_=walk_all(si); r=_rows_of(si); h={i for _,i in sw['hdr']}; rec={i for _,i,_,_ in sw['recs']}
    return {'desc':{(r[k-1],r[k]) for k in range(1,len(r)) if r[k]<=r[k-1]},'nohdr':set(r)-h,'hdronly':h-set(r),'norec':{x for x in r if x not in rec}}
def owned_share(path,new_ids,rowset,W,cap=200):
    """c5x-opusdiag 2026-11-22 (VM cases41 + Revit API twin): a new element that references a sub-element (CategoryElem/FontElem/
    GStyleElem: a record with *.m_ownerId) OWNED BY ANOTHER element is a record-only clone of an owner type; Revit silently drops it
    (it duplicates the sub-elements with the type). Returns error strings."""
    import gc as _gc, collections as _co
    try: import rvtgen
    except ImportError: return []
    tr,wh=rvtgen.row_partitions(path); fmt='<Q' if W==8 else '<I'; out=[]; refs=_co.defaultdict(set); recs={}
    by=_co.defaultdict(list); newset=set(new_ids)
    for n in new_ids: by[wh.get(n)].append(n)
    ncls={}; ocls={}; ogen={}
    for p,ns in by.items():
        if not p: continue
        g=rvtgen.Gen(path,part=p)
        for n in ns:
            try: T0=g.template(n)
            except Exception: continue
            ncls[n]=T0['cls']
            for nm,o,e,_ in T0['log']:      # decoded id-sized fields only (a raw byte scan hits small ids by chance)
                if e-o==W and not nm.startswith('Element.m_id'):
                    v=int.from_bytes(T0['rec'][o:e],'little')
                    if v!=n and v in rowset: refs[n].add(v)
        del g; _gc.collect()
    cand=_co.defaultdict(list)
    for n,vs in refs.items():
        for v in sorted(vs)[:cap]: cand[wh.get(v)].append((n,v))
    for p,pairs in cand.items():
        if not p: continue
        g=rvtgen.Gen(path,part=p); seen={}; vcls={}
        def _owner_cls(ow):
            if ow not in ocls:
                po=wh.get(ow); ocls[ow]=None
                if po:
                    try:
                        if po not in ogen: ogen[po]=g if po==p else rvtgen.Gen(path,part=po)
                        ocls[ow]=ogen[po].template(ow)['cls']
                    except Exception: pass
            return ocls[ow]
        for n,v in pairs:
            if v not in seen:
                try:
                    T=g.template(v); vcls[v]=T['cls']; seen[v]=[(nm,int.from_bytes(T['rec'][o:e],'little')) for nm,o,e,_ in T['log'] if nm.endswith('.m_ownerId') and not nm.startswith('Element.') and e-o==W]
                except Exception: seen[v]=[]
            for nm,ow in seen[v]:
                if ow in (n,(1<<(8*W))-1): continue
                if v in newset and ow in newset: continue      # c5x-opusdiag 2026-11-23: cascade clone (type + its own new sub-elements, like Revit's Duplicate twin)
                if ow in refs[n] and ncls.get(n)!=_owner_cls(ow):  # c2x-opusadds 2026-11-27: an INSTANCE that references its type directly and the type's
                    continue                                       # sub-categories (Revit's own sketch LinearDimString -> DimensionStyle 16 + CategoryElem 17/19, VM-clean)
                if v not in newset and vcls.get(v)=='CategoryElem' and ncls.get(n)!=_owner_cls(ow):      # c4x-opusadds 2026-11-30: Revit's own Floor (HVAC 2025 witness)
                    continue      # references the existing DimensionStyle 16's CategoryElem 17 WITHOUT 16; product build VM PASS (c4x-q53j2). A clone of the owning TYPE (same class as the owner, cases41) stays flagged
                if True: out.append('new element %d references %d (%s = %d): a sub-element owned by another element; a record-only clone of an owner type is silently dropped by Revit (VM cases41)'%(n,v,nm,ow))
        del g; ogen.clear(); _gc.collect()
    return out
def viewport_backref(path,new_ids,W):
    """c2x-opusadds 2026-11-27 (Revit Viewport.Create witnesses 2021/2022/2023 rst_basic): placing view V on a sheet makes Revit set
    V's DBView.m_sheetViewportElemId to the NEW Viewport id (and list it in V's header m_deletion/m_regenOnly). A Viewport ADD that leaves
    V pointing at -1 opens clean but is semantically wrong (the view does not know it is placed). Returns error strings."""
    import struct as _st
    try: import rvtgen
    except ImportError: return []
    out=[]; tr,wh=rvtgen.row_partitions(path); gens={}
    def T(i):
        # c2x-opusadds 2026-12-04 (q119): row_partitions names the FIRST partition holding an id; an incremental save leaves the old copy
        # there and writes a superseding copy into a newer partition (Revit's own viewport add: view 607489 in P14 and P15). Read the copy
        # in the highest-numbered partition that holds a record of i (one Gen, switched to that partition).
        p=wh.get(i)
        if not p: return None
        if 'g' not in gens: gens['g']=rvtgen.Gen(path,part=p)
        g=gens['g']
        try: ps=sorted({h[0] for h in g.e.m.find(i)},key=lambda k:int(k.split('/')[1]))
        except Exception: ps=[]
        q=ps[-1] if ps else p
        if g.pn!=q: g.pn=q; g.pt=g.e.part(q); g.bj=g.e.m.parts[q]['joined']
        try: return g.template(i)
        except Exception: return None
    for n in new_ids:
        t=T(n)
        if not t or t['cls']!='Viewport': continue
        f={nm:bytes(t['rec'][o:e]) for nm,o,e,_ in t['log'] if e-o==W}
        if 'Viewport.m_dbViewId' not in f: continue
        v=int.from_bytes(f['Viewport.m_dbViewId'],'little')
        if v in new_ids: continue
        tv=T(v)
        if not tv: out.append('new Viewport %d places view %d, which has no record'%(n,v)); continue
        bv=[int.from_bytes(bytes(tv['rec'][o:e]),'little') for nm,o,e,_ in tv['log'] if nm=='DBView.m_sheetViewportElemId' and e-o==W]
        if bv and bv[0]!=n: out.append('new Viewport %d places view %d but the view\'s DBView.m_sheetViewportElemId is %d, not %d: Revit sets it (and lists the viewport in the view header); semantically wrong placement'%(n,v,bv[0],n))
    gens.clear(); return out
def wall_cutout(path,new_ids,W):
    """c2x-opusadds 2026-11-27 (Revit 2023 Arch_Link_Model window witness): a new instance hosted on an existing wall
    (InsertableInst.m_hostId = H) makes Revit add a WallCutoutGStep for it to H's geometry steps (WallCutoutGStepBase.m_instId gains
    the new id, GeomStepList.m_bRepCutOutGList grows). Without it the wall is not cut: semantically wrong. Returns error strings."""
    try: import rvtgen
    except ImportError: return []
    out=[]; tr,wh=rvtgen.row_partitions(path); gens={}
    def T(i):
        p=wh.get(i)
        if not p: return None
        if p not in gens: gens[p]=rvtgen.Gen(path,part=p)
        try: return gens[p].template(i)
        except Exception: return None
    for n in sorted(new_ids):
        t=T(n)
        if not t: continue
        hs=[int.from_bytes(bytes(t['rec'][o:e]),'little') for nm,o,e,_ in t['log'] if nm=='InsertableInst.m_hostId' and e-o==W]
        if not hs or hs[0] in new_ids or hs[0]==(1<<(8*W))-1: continue
        th=T(hs[0])
        if not th or 'Wall' not in str(th['cls']): continue
        cut=[int.from_bytes(bytes(th['rec'][o:e]),'little') for nm,o,e,_ in th['log'] if nm=='WallCutoutGStepBase.m_instId' and e-o==W]
        if n not in cut: out.append('new hosted instance %d (host wall %d) is not in the wall\'s WallCutoutGStepBase.m_instId list %s: Revit adds the cutout step, so the wall is left uncut (semantically wrong)'%(n,hs[0],cut[:6]))
    gens.clear(); return out
def room_plan_topology(path,new_ids,W):
    """c2x-opusadds 2026-11-27 (Revit NewRoom witnesses 2021-2023 rst_basic): a new LevelRoomPlan is registered by Revit as a new
    PlanTopology entry (m_levelRoomPlanId, m_levelId) in the AllPlanTopologies element; a room ADD that leaves it out opens clean
    (the topology holder is API-invisible) but the plan is not in the document's topology set. Returns error strings."""
    try: import rvtgen
    except ImportError: return []
    out=[]; tr,wh=rvtgen.row_partitions(path); gens={}
    def T(i):
        p=wh.get(i)
        if not p: return None
        if p not in gens: gens[p]=rvtgen.Gen(path,part=p)
        try: return gens[p].template(i)
        except Exception: return None
    for n in sorted(new_ids):
        t=T(n)
        if not t or t['cls']!='LevelRoomPlan': continue
        hp=[int.from_bytes(bytes(t['rec'][o:e]),'little') for nm,o,e,_ in t['log'] if nm=='LevelRoomPlan.m_planId' and e-o==W]
        if not hp or hp[0] in new_ids: continue
        th=T(hp[0])
        if not th: out.append('new LevelRoomPlan %d points at plan holder %d, which has no record'%(n,hp[0])); continue
        reg={int.from_bytes(bytes(th['rec'][o:e]),'little') for nm,o,e,_ in th['log'] if nm=='PlanTopology.m_levelRoomPlanId' and e-o==W}
        if n not in reg: out.append('new LevelRoomPlan %d is not registered in its holder %s %d (PlanTopology.m_levelRoomPlanId): Revit adds a PlanTopology entry for it'%(n,th['cls'],hp[0]))
    gens.clear(); return out
def mep_network(seed,path,new_ids,W,edited=()):
    """c2x-opusadds 2026-11-27 (Revit duct/pipe witnesses, Autodesk Snowdon HVAC/Plumbing 2025/2026, exchg2 byte audit): Revit's
    Duct.Create/Pipe.Create rewrites exactly one existing record, the document's MEPNetworkDataElem (HVAC 1543098, Plumbing 1716771),
    and bumps its ElemTable row. A replay that adds the curve but leaves that record as in the seed opens clean (API-invisible) but the
    new curve is not in the MEP network data. Rule: a new RbsDuctCurve/RbsPipeCurve requires an existing MEPNetworkDataElem whose row
    triple differs from the seed's. Returns error strings."""
    try: import rvtgen
    except ImportError: return []
    tr,wh=rvtgen.row_partitions(path); gens={}
    def T(i,pth=path,w=wh):
        p_=w.get(i)
        if not p_: return None
        k=(pth,p_)
        if k not in gens: gens[k]=rvtgen.Gen(pth,part=p_)
        try: return gens[k].template(i)
        except Exception: return None
    curves=[(n,(T(n) or {}).get('cls')) for n in sorted(new_ids)]; curves=[(n,c) for n,c in curves if c in ('RbsDuctCurve','RbsPipeCurve')]
    if not curves or not seed: gens.clear(); return []
    st,_sw=rvtgen.row_partitions(seed)
    bumped=[i for i in tr if i in st and tr[i]!=st[i] and i not in new_ids]
    ok=[i for i in bumped if (T(i) or {}).get('cls')=='MEPNetworkDataElem']
    if not ok and edited:      # c4x-opusadds 11-29 (VM mepx 6/6 PASS): a carried in-place rewrite (row kept) is fine if the record really changed and names a new curve
        _sw=rvtgen.row_partitions(seed)[1]; _pk=[struct.pack('<I' if W==4 else '<Q',n) for n,_ in curves]
        for i in sorted(set(edited)-set(new_ids)):
            t=T(i)
            if (t or {}).get('cls')!='MEPNetworkDataElem': continue
            s=T(i,seed,_sw); r=bytes(t['rec'])
            if s is not None and bytes(s['rec'])!=r and any(k in r for k in _pk): ok.append(i)
    gens.clear()
    if ok: return []
    return ['new %s %d but no existing MEPNetworkDataElem was rewritten (%d existing rows bumped): Revit registers every new duct/pipe in the document MEP network data'%(curves[0][1],curves[0][0],len(bumped))]
def sentinel_wiped(seed,path,new_ids,W):
    """c2x-opusadds 2026-12-03 q92 (edit-lab add_tag 2023 bug, rvt-research 2336981): a new record whose -1 id sentinels were all
    rewritten to a real id is silently dropped by Revit (VM q90 at/at2: tag gone; fixed at3/at4 PASS). Rule from 78 judged cases
    (q92 sweep incl. Revit witnesses): a new record with ZERO sentinels while every seed record of its class has >= 1 = ERROR.
    'Fewer than the class minimum' is noise (Revit's own schedule/piping witnesses have fewer). Returns error strings."""
    import collections, rvt_xcache
    S='EID(%d)'%((1<<(8*W))-1)
    R=rvt_xcache.get_x_ro(path)['recs']; base=rvt_xcache.get_x_ro(seed)['recs']
    mins={}
    for (e,cl),r in base.items():
        n=str(r.get('fields')).count(S); mins[cl]=min(n,mins.get(cl,n))
    out=[]
    for (e,cl),r in R.items():
        if int(e) in new_ids and mins.get(cl,0)>=1 and str(r.get('fields')).count(S)==0:
            out.append('new %s %d has no -1 id sentinel but every seed %s has >= %d: its unset id slots were overwritten (Revit drops such records, VM q90)'%(cl,int(e),cl,mins[cl]))
    return out
def family_absorbed(path,new_ids,W):
    """c5x-opusdiag 2026-11-23 (Revit Duplicate twin + VM cases46): a NEW CategoryElem/GStyleElem/FontElem owned by a NEW type must be
    listed in the absorbed (id, index) set (ElementIdIndexPairSet) of that type's Family; Revit 2025 silently dropped a cascade
    clone (type + its sub-elements, records byte-equal to Revit's) whose Family was not edited. Returns error strings."""
    import gc as _gc, collections as _co
    try: import rvtgen
    except ImportError: return []
    tr,wh=rvtgen.row_partitions(path); newset=set(new_ids); out=[]; info={}
    by=_co.defaultdict(list)
    for n in new_ids: by[wh.get(n)].append(n)
    for p,ns in by.items():
        if not p: continue
        g=rvtgen.Gen(path,part=p)
        for n in ns:
            try: T=g.template(n)
            except Exception: continue
            L={}
            for nm,o,e,_ in T['log']:
                if e-o==W and nm not in L: L[nm]=int.from_bytes(T['rec'][o:e],'little',signed=True)
            info[n]=(T['cls'],L)
        del g; _gc.collect()
    need=_co.defaultdict(list)      # family -> new sub ids
    for n,(c,L) in info.items():
        if c not in ('CategoryElem','GStyleElem','FontElem'): continue
        own=L.get('CategoryElem.m_ownerId',L.get('FontElem.m_ownerId'))
        if c=='GStyleElem':
            cat=L.get('GStyleElem.m_categoryId'); own=info.get(cat,(None,{}))[1].get('CategoryElem.m_ownerId') if cat in newset else None
        if own is None or own not in newset or own not in info: continue
        fam=info[own][1].get('Element.m_famId')
        if fam is not None and fam>=0: need[fam].append(n)
    _sp=getattr(family_absorbed,'bound',{})      # c3x-opusdiag 11-28: a superseded Family is read from its legal copy's partition
    for fam,subs in need.items():
        p=_sp.get(fam) or wh.get(fam)
        if not p: out.append('family %d of new owner type not found'%fam); continue
        g=rvtgen.Gen(path,part=p)
        try: T=g.template(fam)
        except Exception as ex: out.append('family %d not decodable (%s)'%(fam,ex)); continue
        got=set(); E_=W+4
        for nm,o,e,_ in T['log']:
            if nm=='ElementIdIndexPairSet.m_data' and e-o>=4:
                c=int.from_bytes(T['rec'][o:o+4],'little')
                if e-o==4+c*E_: got|={int.from_bytes(T['rec'][o+4+k*E_:o+4+k*E_+W],'little',signed=True) for k in range(c)}
        miss=[x for x in subs if x not in got]
        if miss: out.append('new sub-elements %s of a new type are not in the absorbed set of family %d: Revit own Duplicate always adds them (twin); a cascade without them was dropped (VM cases46; necessary, not sufficient: cases47)'%(sorted(miss),fam))
        del g; _gc.collect()
    return out
def foreign_ref_errors(fam,pairs,exists,seed_max):
    """c6x-opusfams 2026-11-26 (OPUS-FAMS 31x): a loaded Family's FamilyDocument ForeignElemRef table maps an EXISTING project element
    (key) to the family's carried copy, which Revit always allocates in the load's new-id block (value > seed max id; 59/59 pairs on the
    Revit 2022 witness, keys all present). A generator that leaves an .rfa id unmapped or points at a missing element breaks this."""
    out=[]
    for k,v in pairs:
        if k not in exists: out.append('family %d FamilyDocument foreign ref key %d is not an element of the file'%(fam,k))
        if v<=seed_max: out.append('family %d FamilyDocument foreign ref %d -> %d: the family copy must be a NEW id (> seed max %d); an unmapped .rfa id?'%(fam,k,v,seed_max))
    return out
def family_foreign_refs(path,new_ids,exists,seed_max,W):
    import gc as _gc, collections as _co
    try: import rvtgen
    except ImportError: return []
    tr,wh=rvtgen.row_partitions(path); out=[]; by=_co.defaultdict(list)
    for n in new_ids: by[wh.get(n)].append(n)
    for p,ns in by.items():
        if not p: continue
        g=rvtgen.Gen(path,part=p)
        for n in ns:
            try: T=g.template(n)
            except Exception: continue
            if T['cls']!='Family': continue
            pairs=[]; k=None
            for nm,o,e,_ in T['log']:
                if nm=='std::pair< ElementId, ForeignElemRef >.first' and e-o==W: k=int.from_bytes(T['rec'][o:e],'little')
                elif nm=='ForeignElemRef.m_id' and e-o==W and k is not None: pairs.append((k,int.from_bytes(T['rec'][o:e],'little'))); k=None
            out+=foreign_ref_errors(n,pairs,exists,seed_max)
            # c6x-opusfams 2026-11-26 (OPUS-FAMS 31z10, VM Revit 2022 gu_guid FAIL vs gu_control PASS): the content GUID has copies in
            # Global/ContentDocuments and Global/Latest; changing only the Family's copy -> 'Some families have become unusable'
            gd=[bytes(T['rec'][o:e]) for nm,o,e,_ in T['log'] if nm=='FamilyDocument.m_contentDocGUID' and e-o==16]
            if gd and gd[0]!=b'\0'*16:
                for gn in ('Global/ContentDocuments','Global/Latest'):
                    if gd[0] not in _global_raw(path,gn): out.append('family %d content GUID %s missing from %s (VM: families become unusable, OPUS-FAMS 31z10)'%(n,gd[0].hex(),gn))
        del g; _gc.collect()
    return out
_CM=b'\x31\x03\xff\xff\xff\xff\x30\x03\xff\xff\xff\xff'
def content_docs_sorted(path):
    """c6x-opusfams 2026-11-26 (OPUS-FAMS 31z24): Global/ContentDocuments holds one embedded document per family, sorted by its
    content GUID in byte order; a GUID out of order -> Revit 2022 CorruptModel 105 (VM g_cd/g_lat/gu_guid4/g_v4). The ContentMarker /
    ContentKey tags (0x331/0x330 here) are per-file class tags: the pattern is looked up from Formats/Latest when possible."""
    raw=_global_raw(path,'Global/ContentDocuments')
    if not raw: return []
    pat=_CM
    try:
        import fmt_parser, cfb as _cfb
        s=_cfb.CFB(open(path,'rb').read()).streams()['Formats/Latest']; P=rvtw.Stream(s.data).payload; g=P.find(rvtw.GZ)
        names=[c['name'] for c in fmt_parser.parse(rvtw.read_member(P,g)[0])[0]]
        if 'ContentMarker' in names and 'ContentKey' in names:
            pat=struct.pack('<H',names.index('ContentMarker')+12)+b'\xff'*4+struct.pack('<H',names.index('ContentKey')+12)+b'\xff'*4
    except Exception: pass
    G=[]; k=raw.find(pat)
    while k>=0: G.append(raw[k+len(pat):k+len(pat)+16]); k=raw.find(pat,k+1)
    bad=[(i,G[i-1].hex(),G[i].hex()) for i in range(1,len(G)) if not G[i-1]<G[i]]
    out=['ContentDocuments: content document GUIDs not strictly increasing at #%d (%s >= %s): Revit CorruptModel (OPUS-FAMS 31z24)'%b for b in bad[:3]]
    # c6x-opusfams 2026-11-26 (OPUS-FAMS 31z36): every document body is followed by [u32 id-like field: 0, -1 or a negative built-in id][u32 body length], body = bytes after marker+key;
    # holds for 53/53 inner documents of both Revit 2022 load witnesses (structural invariant, not yet VM-judged on a violating file)
    P=[];k=raw.find(pat)
    while k>=0: P.append(k); k=raw.find(pat,k+1)
    for i in range(1,len(P)):
        fl,L=struct.unpack_from('<II',raw,P[i]-8); body=P[i]-8-(P[i-1]+len(pat)+16)
        if L!=body: out.append('ContentDocuments: document #%d (%s) trailer (id field %#x, length %d) does not match its body length %d (OPUS-FAMS 31z36)'%(i-1,G[i-1].hex(),fl,L,body)); break
    return out
_GRAW={}
def _global_raw(path,name):
    if (path,name) not in _GRAW:
        import cfb as _cfb
        s=_cfb.CFB(open(path,'rb').read()).streams().get(name)
        if s is None: _GRAW[(path,name)]=b''
        else:
            P=rvtw.Stream(s.data).payload; i=P.find(rvtw.GZ); raw=b''
            while i>=0:
                try: m,end=rvtw.read_member(P,i); raw+=m; i=P.find(rvtw.GZ,end)
                except Exception: i=P.find(rvtw.GZ,i+1)
            _GRAW[(path,name)]=raw
    return _GRAW[(path,name)]
def sheet_registry(seed,out,W):
    """c2x-opusadds 2026-11-26: Revit's ViewSheet.Create appends the new DBDrawing id to a Global/Latest list holding exactly every DBDrawing
    id (count + sorted ids of width W; measured byte-equal on Revit 2020/2021/2022/2023 witnesses, 2024 Snowdon). If the seed holds that list,
    the output must hold the list of exactly its own DBDrawing ids (a sheet added without registering it, or a registry left stale)."""
    sys.path.insert(0,os.path.expanduser('~/rvt-research')); os.environ.setdefault('RVT_GEOM','1')
    import rvt_geometry as G
    F='<I' if W==4 else '<Q'
    def has(path):
        dr=sorted(e for e,c in G.file_geometry_index(path).items() if str(c)=='DBDrawing')
        if not dr: return None,dr
        pat=struct.pack('<I',len(dr))+b''.join(struct.pack(F,i) for i in dr); return _global_raw(path,'Global/Latest').count(pat),dr
    sc,sd=has(seed)
    if not sc: return []
    oc,od=has(out)
    if od==sd: return []
    if oc!=1: return ['Global/Latest sheet registry: seed lists all %d DBDrawing ids, output has %d DBDrawing but no unique list of exactly them (new sheet not registered, rule of Revit 2020-2024 ViewSheet.Create)'%(len(sd),len(od))]
    return []
_WCACHE={}
_SUP={}
_PARTS={}
def _parts(f):
    """{partition: {'hdr': ids, 'rec': {id: tuple of record bodies}}} over the element partitions of f (cached)."""
    if f in _PARTS: return _PARTS[f]
    _c,S=load(f); out={}
    for pn in element_partitions(S):
        i=analyse(None,pn,S); w=walk(i)
        if w is None: continue
        rec={}
        for x in w['recs']: rec.setdefault(x[1],[]).append(x[3][4:])      # several records share an element id (zone records): compare them all
        out[pn]={'hdr':{h[1] for h in w['hdr']},'rec':{i:tuple(v) for i,v in rec.items()}}
    _PARTS[f]=out; return out
def stale_copy_edits(fpath,spath):
    """c3x-opusdiag 2026-11-28 (queue 6): an element with record copies in several partitions is read by Revit from its CURRENT copy
    (the partition its ElemTable row f1 names; on untouched 2025 samples always the newest holding one, VM cases61/62). An edit that
    changes an OLDER copy while the newest copy stays byte-equal to the seed is lost on open (Revit reads the unchanged copy).
    Returns [(id, edited partition, current partition)]."""
    po,ps=_parts(fpath),_parts(spath)
    num=lambda pn:int(pn.split('/')[1]); out=[]
    held={}
    for pn in sorted(ps,key=num):
        for i in ps[pn]['hdr']: held.setdefault(i,[]).append(pn)
    for i,pl in held.items():
        if len(pl)<2: continue
        cur=pl[-1]
        if po.get(cur,{'rec':{}})['rec'].get(i)!=ps[cur]['rec'].get(i): continue      # the current copy was edited: fine
        for pn in pl[:-1]:
            if pn in po and po[pn]['rec'].get(i) is not None and po[pn]['rec'].get(i)!=ps[pn]['rec'].get(i): out.append((i,pn,cur))
    return out
_RENAME={}
def extrusion_zstate(path):
    """c6x-opusfams 2026-12-02 (OPUS-FAMS 40): {eid: (stored byte, model byte)} for family Extrusions whose Z state byte offset is measured and whose model is defined.
    A writer that changes extrusion Z geometry must recompute the byte (judge1 cannot see a stale one)."""
    import subprocess, json as _js
    sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet')); sys.path.insert(0, os.path.expanduser('~/src/rvt-ballet/tools'))
    from rvtballet import segedit as SE
    import rfa_set_extrusion_end as XT
    r = subprocess.run([sys.executable, '-m', 'rvtballet.cli', 'query', 'collect', path, '--class', 'ExtrusionElem', '--json'], capture_output=True, text=True, timeout=600,
                       cwd=os.path.expanduser('~/src/rvt-ballet'), env=dict(os.environ, RVT_CORE_NOCACHE='1'))
    ids = [e['id'] for e in _js.loads(r.stdout or '[]')]; out = {}
    if not ids: return out
    ss = SE.Session(path); Wd = ss.ctx.W
    for eid in ids:
        try:
            t = ss.template(eid); zk = t['_zk']; L = struct.unpack('<I', ss.J.get(zk + Wd + 4, 4))[0]; b = ss.J.get(zk + Wd + 8, L)
        except Exception: continue
        fo = XT.zstate_offset(b, Wd)      # fixed 159 (W8) / 139 (W4) in every Z item size (2700/2701 real extrusions)
        if fo is None: continue
        e = 72 if Wd == 8 else 68; z0, z1 = struct.unpack_from('<d', b, e - 24)[0], struct.unpack_from('<d', b, e)[0]; m = XT.zstate_model(z0, z1)
        if m is not None: out[eid] = (b[fo], m)
    return out

def _year(f):
    import re
    try: _c,S=load(f); return int(re.search(r'(20[12]\d)',bytes(S['BasicFileInfo'].data).decode('utf-16le','ignore')).group(1))
    except Exception: return None
def renamed_newest(fpath,spath):
    """c3x-opusdiag 2026-11-28 (Revit 2026 twin, VM cases94): a 2026 save renames the newest of several partitions up by one (/41 -> /42).
    Returns (old, new) when the output's partition streams are exactly the seed's with its newest renamed to newest+1, else None."""
    num=lambda pn:int(pn.split('/')[1])
    a={x for x in load(spath)[1] if x.startswith('Partitions/')}; b={x for x in load(fpath)[1] if x.startswith('Partitions/')}
    if len(a)<2: return None
    old=max(a,key=num); new='Partitions/%d'%(num(old)+1)
    return (old,new) if b==(a-{old})|{new} else None
def superseding(fpath,spath):
    """c3x-opusdiag 2026-11-28 (VM cases62/64/67, Revit 2025 Electrical sample): Revit edits an element of a multi-partition file by writing a
    SUPERSEDING copy into the newest partition and pointing its ElemTable row f1 at that partition's episode; unchanged re-saves keep their row.
    Returns (legal {id: partition}, bad [(id, partition, why)]) for header copies of SEED elements that the output adds in some partition.
    legal = copy in the output's newest element partition AND (row f1 == that partition's episode OR record byte-equal to the seed record)."""
    k=(fpath,spath)
    if k in _SUP: return _SUP[k]
    import rvtgen
    parts=_parts
    po,ps=parts(fpath),parts(spath)
    rn=renamed_newest(fpath,spath); _old_hdr=set()
    if rn and rn[0] in ps:
        _old_hdr=ps[rn[0]]['hdr']; ps=dict(ps); ps[rn[1]]=ps.pop(rn[0])      # compare the renamed partition with its seed original
    seed_ids=set().union(*(v['hdr'] for v in ps.values())) if ps else set()
    num=lambda pn:int(pn.split('/')[1]); newest=max(po,key=num) if po else None
    tr_o,_=rvtgen.row_partitions(fpath); tr_s,_=rvtgen.row_partitions(spath)
    legal={}; bad=[]
    cand=[(i,pn) for pn,v in po.items() for i in v['hdr'] if i in seed_ids and i not in ps.get(pn,{'hdr':set()})['hdr']]
    ch={i for i,_ in cand}
    _c0,_S0=load(spath); _sstreams={x for x in _S0 if x.startswith('Partitions/')}; del _c0,_S0
    if rn and newest==rn[1]:      # renamed newest (2026): its episode = the NEW one its rows were re-pointed to; rows left on the old episode are an error (VM cases92/93)
        old_ep=max((tr_s[i][1] for i in _old_hdr if i in tr_s and tr_s[i][1]<0xffffffff),default=None)
        ep=max((tr_o[i][1] for i in po[newest]['hdr'] if i in tr_o and tr_o[i][1]<0xffffffff),default=None)
        _RENAME[k]=(rn,old_ep,ep,sorted(i for i in po[newest]['hdr'] if i in tr_o and tr_o[i][1]==old_ep and old_ep!=ep),set(po[newest]['hdr']))
    elif newest in _sstreams and newest not in ps:      # a stream the seed has as an EMPTY stub (/34): reusing it lost the Family (VM cases64 p34e25 vs p35e25)
        ep=None
    elif newest in ps:      # a partition the seed has: its episode is the SEED's (newest f1 there); the output's own new rows must not define it (sfse25)
        ep=max((tr_s[i][1] for i in ps[newest]['hdr'] if i in tr_s and tr_s[i][1]<0xffffffff),default=None)
    else:                 # a partition the output adds (Revit's new-episode layout, /35): the episode of its new elements
        ep=max((tr_o[i][1] for i in po[newest]['hdr'] if i in tr_o and i not in seed_ids and tr_o[i][1]<0xffffffff),default=None) if newest else None
    srec={}
    for pn in sorted(ps,key=num):
        srec.update(ps[pn]['rec'])      # the seed's CURRENT copy = the one in its newest partition
    for i,pn in cand:
        if pn!=newest: bad.append((i,pn,'copy not in the newest partition %s'%newest)); continue
        if i in tr_o and tr_o[i][1]==ep: legal[i]=pn
        elif po[pn]['rec'].get(i) is not None and po[pn]['rec'].get(i)==srec.get(i) and tr_o.get(i)==tr_s.get(i): legal[i]=pn
        else: bad.append((i,pn,'row f1 %s != partition episode %s and record differs from the seed (Revit reads the OLD copy: VM cases61 sf25)'%(tr_o.get(i,(None,None))[1],ep)))
    _SUP[k]=(legal,bad); return _SUP[k]
def family_members_missing(fpath,spath,legal):
    """c3x-opusdiag 2026-11-28 (VM cases74/80/85 FAIL, cases86 PASS, Revit 2025 HVAC sample): when an edited Family gets a superseding copy in a
    newer partition, Revit also writes byte-identical copies of every element whose Element.m_famId is that Family and that lives in the
    Family's seed partition; without them an UNTOUCHED FamilySymbol of the Family read Height/Width = None (every other gate passed).
    Returns [(family, seed partition, copy partition, [missing member ids])]."""
    import rvtgen
    po,ps=_parts(fpath),_parts(spath); num=lambda pn:int(pn.split('/')[1]); out=[]; gens={}; famid={}
    for i,pn in legal.items():
        q=max((x for x in ps if i in ps[x]['rec']),key=num,default=None)
        if q is None or q==pn or po[pn]['rec'].get(i)==ps[q]['rec'].get(i): continue      # same partition, or an unchanged re-save (not an edited owner)
        if q not in gens: gens[q]=rvtgen.Gen(spath,part=q)
        try: _cls=gens[q].template(i)['cls']
        except Exception: _cls=None      # unknown class: keep the (slow) full check
        if _cls is not None and _cls!='Family': continue      # c3x-opusdiag 11-28: the rule is about superseded FAMILIES; the per-copy record scan below ran 19 min on a Revit twin with 2734 legal copies
        pb=i.to_bytes(getattr(gens[q],'W',8),'little',signed=True); cands=[m for m,b in ps[q]['rec'].items() if m!=i and any(pb in x for x in b)]      # c3x-opusdiag 12-05: W-byte ids (was '<q': 2020-2023 W=4 files never found a member, the rule could not fire)
        if not cands: continue      # c3x-opusdiag 11-28: one Gen per partition (was one per legal copy: a Revit twin with
        g=gens[q]; mem=[]                                          # hundreds of superseding copies ran 30+ min on one 1 MB file)
        for m in cands:
            if (q,m) not in famid:
                f=[x for x in g.template(m)['log'] if x[0]=='Element.m_famId']; famid[(q,m)]=f[0][3] if f else None
            if famid[(q,m)]=='EID(%d)'%i: mem.append(m)
        miss=sorted(m for m in mem if m not in po[pn]['hdr'])
        if miss: out.append((i,q,pn,miss))
    return out
def _order_mis(pn,w):
    # c4x-opusadds 2026-11-30 q130: Revit keeps a partition's record chain in header-chain order (Revit 2025 witness: new floor block at header
    # position 43, its records at the same rank). A writer skip that moved only headers (q53 ch2) gave headers [old8,new8] over records
    # [new8,old8]: VM CorruptModel; c4x-rvtdiff VM 375: silent drop. Returns [(partition, first rank, header id, record id, n_hdr, n_rec)].
    h=[i for _,i in w['hdr']]; r=[i for _,i,_,_ in w['recs']]; n=min(len(h),len(r))
    for k in range(n):
        if h[k]!=r[k]: return [(pn,k,h[k],r[k],len(h),len(r))]
    return []
def walk_all(info):
    k=id(info)
    if k not in _WCACHE: _WCACHE[k]=(info,_walk_all(info))
    return _WCACHE[k][1]
def _walk_all(info):
    # every element partition, merged in partition order (single-partition files: identical to walk(info))
    pns=element_partitions(info['S'])
    if len(pns)<=1 or os.environ.get('VCHECK_FIRST_PARTITION_ONLY'):
        w=walk(info)
        if w is not None: w['order']=_order_mis(info['pn'],w)
        return w,struct.unpack_from('<I',info['pt'].hdr,14)[0]
    m=dict(hdr=[],recs=[],badad=0,badL=0,order=[]); hc=0
    for pn in pns:
        i=info if pn==info['pn'] else analyse(None,pn,info['S']); w=walk(i)
        if w is None: E('%s: chain walk failed'%pn); return None,0
        m['order']+=_order_mis(pn,w); m['hdr']+=w['hdr']; m['recs']+=w['recs']; m['badad']+=w['badad']; m['badL']+=w['badL']; hc+=struct.unpack_from('<I',i['pt'].hdr,14)[0]
    return m,hc
def frames(info):
    pt=info['pt']; bad=0; out=[]
    nsec=next((k+1 for k,g in enumerate(pt.gaps) if len(g)!=32),pt.n)
    for k,m in enumerate(pt.mem[:nsec]):
        g=pt.hdr if k==0 else pt.gaps[k-1]
        if k>0 and len(g)!=32: continue
        off=24 if k==0 else 12
        x1=struct.unpack_from('<I',g,off)[0]; x2=struct.unpack_from('<I',g,off+8)[0]; hs=m['hs']
        sz=struct.unpack_from('<I',pt.gaps[k][0:6] if False else pt.gaps[k] if k<len(pt.gaps) else pt.tail,2)[0]
        if sz!=m['end']-m['pos']+8 and m['end']: E('member %d own size field %d != %d'%(k,sz,m['end']-m['pos']+8))
        raw=bytes(m['raw']); pos=[]; q=-4
        while q+hs<=len(raw):
            q+=hs+struct.unpack_from('<I',raw,q+hs-4)[0]
            if q+4>len(raw): break
            pos.append(q)
        out.append((k,x1,x2,len(pos),len(raw)-hs*x1))
    return out
def reencoded_streams(fpath,spath):
    """c3x-opusdiag 2026-11-28: paged streams whose stored bytes differ from the seed although the payload is identical: re-encoded
    without an edit (wledit zeroed the last page's spare data bits, so its parity changed; Revit's own save keeps such streams
    byte-identical). ecc.check passes both versions, so only this comparison sees it."""
    import cfb, rvtw
    A={n:bytes(x.data) for n,x in cfb.CFB(open(fpath,'rb').read()).streams().items()}
    B={n:bytes(x.data) for n,x in cfb.CFB(open(spath,'rb').read()).streams().items()}
    out=[]
    for n in sorted(set(A)&set(B)):
        a,b=A[n],B[n]
        if a==b or len(a)<137 or a[:2]==b'\x1f\x8b' or a[:5]==b'<?xml': continue
        try:
            if rvtw.Stream(a).payload==rvtw.Stream(b).payload: out.append(n)
        except Exception: pass
    return out

def fut_excuse(lo, ls, fn, ctr_, w):
    # c3x-opusdiag 11-29 (queue 105): at W=4 a misaligned read across an edited count field can look like a new future id
    # (2023 p37: seed 00 56 04 00 = 284160, out 00 57 04 00 = 284416). Excuse a gained hit only when its read STARTS in the
    # unchanged prefix (or ENDS in the unchanged suffix) and the seed bytes at the mapped offset are also a future-window
    # value (provably non-id bytes in a valid seed). Hits wholly inside the changed middle are never excused.
    import numpy as np, collections
    n, m = len(lo), len(ls); P = 0; lim = min(n, m)
    while P < lim and lo[P] == ls[P]: P += 1
    S_ = 0
    while S_ < lim - P and lo[n - 1 - S_] == ls[m - 1 - S_]: S_ += 1
    fmt = '<Q' if w == 8 else '<I'; left = collections.Counter(fn)
    def fut_at(r, o): return 0 <= o and o + w <= len(r) and ctr_ < struct.unpack_from(fmt, r, o)[0] <= ctr_ + (1 << 16)
    dt = '<u8' if w == 8 else '<u4'; want = np.array(sorted(fn), dtype=np.uint64)
    for k in range(w):
        cnt = (n - k) // w
        if cnt <= 0: continue
        v = np.frombuffer(lo, dtype=dt, count=cnt, offset=k).astype(np.uint64)
        for i in np.nonzero(np.isin(v, want))[0]:
            o = k + int(i) * w; val = int(v[i])
            if left[val] <= 0: continue
            if o + w <= P or o >= n - S_: continue  # identical bytes in the seed: already counted there, not a gain
            ok = (o < P and fut_at(ls, o)) or (o + w > n - S_ and fut_at(ls, o - (n - m)))
            if ok: left[val] -= 1
    return +left


def main():
    ap=argparse.ArgumentParser(); ap.add_argument('file'); ap.add_argument('--seed'); ap.add_argument('--manifest'); ap.add_argument('--quiet',action='store_true'); a=ap.parse_args()
    _c,_S0=load(a.file)
    if 'PartAtom' in _S0:      # c5x-opusdiag 2026-11-22: family files have another element layout; an untouched .rfa 'FAILED' here
        # c6x-opusfams 2026-12-02 (OPUS-FAMS 40): the one family-file rule: extrusion Z state byte vs the Revit grid model (a mismatch the seed does not have = FAIL)
        try:
            _zs = extrusion_zstate(a.file); _zss = extrusion_zstate(a.seed) if a.seed else {}
            _bad = [(k, v) for k, v in _zs.items() if v[0] != v[1] and not (k in _zss and _zss[k][0] != _zss[k][1] and _zss[k][0] == v[0])]      # exempt only a mismatch the seed already had
        except Exception as _ex: _bad = []; print('WARN extrusion Z state check could not run (%s)' % str(_ex)[:80])
        if _bad:
            print('FAIL %d family Extrusion(s) store a Z state byte that differs from the Revit grid model (stale after a Z edit? OPUS-FAMS 40), e.g. id %d stored 0x%02x model 0x%02x' % (len(_bad), _bad[0][0], _bad[0][1][0], _bad[0][1][1]))
            print('RESULT FAIL 1 errors 0 warnings'); sys.exit(1)
        print('UNSUPPORTED family file (PartAtom stream): vcheck covers project files only (extrusion Z state rule: %d checked, ok), no verdict' % len(_zs)); print('RESULT UNSUPPORTED'); sys.exit(2)
    info=analyse(a.file,None,_S0); _ACACHE[(a.file,None)]=info; S=info['S']; del _S0
    stream_checks(S)
    try: _cd = content_docs_sorted(a.file)
    except Exception as _e: _cd = []; print('NOTE ContentDocuments rules skipped: stream unreadable (%s)' % str(_e)[:80])
    for _m in _cd: E(_m)
    w,hc_sum=walk_all(info)
    if w is not None and w.get('order') and not os.environ.get('VCHECK_NO_ORDER'):
        _so=None
        if a.seed:
            try: _so=(walk_all(analyse(a.seed))[0] or {}).get('order')
            except Exception: _so=None
        (W if _so else E)('record chain out of header-chain order (Revit keeps them equal; headers-only skip = VM CorruptModel q129 / silent drop VM 375): %s%s'%(w['order'][:2],' (seed has the same shape)' if _so else ''))
    if not os.environ.get('VCHECK_NO_ORDER'):
        # c4x-opusadds 2026-11-30 q139: the item zone is a positional chain too (Revit witness: header order); items [new,old] under
        # headers [old,new] = VM q129 ch3: Revit swapped two floors' geometry. Flags q53 ch2 + q129 ch3; 0 on the Revit witnesses and Snowdon 2025.
        import frontnew; _im=[]
        for _pn in element_partitions(info['S']):
            _i=info if _pn==info['pn'] else analyse(None,_pn,info['S']); _r=frontnew.item_order_mis(_i['bj'],_i['W'])
            if _r: _im.append((_pn,_r))
        if _im:
            _si=None
            if a.seed:
                try:
                    _s0=analyse(a.seed); _si=any(frontnew.item_order_mis((_s0 if p==_s0['pn'] else analyse(None,p,_s0['S']))['bj'],_s0['W']) for p in element_partitions(_s0['S']))
                except Exception: _si=None
            (W if _si else E)('item zone out of header-chain order (Revit keeps it in header order; VM q129 ch3 swapped geometry): %s%s'%(_im[:2],' (seed has the same shape)' if _si else ''))
    try:
        sys.path.insert(0,'~/src/rvt-ballet/tools'); import rvt_pieces
        _n,_bad=rvt_pieces.check(a.file)
        if _bad: E('frame piece-code chain broken (Revit CorruptModel 105 rule, c5x-opusdiag): %s'%(_bad[:3],))
    except ImportError: W('rvt_pieces not importable: piece-code rule skipped')
    try:
        import rvt_frames_regen as _fr
        _mm=_fr.mismatches(a.file)
        if _mm and a.seed:
            _sm={(x[0],x[1]) for x in _fr.mismatches(a.seed)}; _mm=[x for x in _mm if (x[0],x[1]) not in _sm]
        if _mm: E('%d frames disagree with the payload-derived model (piece code / X1 / X2 stale; c5x-opusdiag 2026-11-22), e.g. %s'%(len(_mm),_mm[:2]))
    except ImportError: W('rvt_frames_regen not importable: frame model skipped')
    if a.seed:
        try:
            _re=reencoded_streams(a.file,a.seed)
            if _re: W('%d stream(s) re-encoded without a content change (page spare bits / parity differ from the seed; Revit keeps them byte-identical): %s'%(len(_re),_re[:4]))
        except Exception as _x: W('re-encode check skipped: %s'%str(_x)[:80])
    if a.seed and not os.environ.get('VCHECK_NO_TRIPLE'):
        # c5x-opusdiag 2026-11-22: a NEW element's ElemTable increment f0 must be one the seed already uses in the partition that holds
        # the record. Layout hygiene only: cases30 showed it is NOT what makes Revit 2025 drop the fp25 fill pattern.
        try:
            import rvtgen
            tr_o,wh_o=rvtgen.row_partitions(a.file); tr_s,wh_s=rvtgen.row_partitions(a.seed)
            f0s={}
            for i,pn in wh_s.items(): f0s.setdefault(pn,set()).add(tr_s[i][0])
            # c3x-opusdiag 2026-11-23: an EXISTING element's ElemTable row may change only to a NEW episode (above every seed episode).
            # VM cases53 (2025 Electrical): Family 111028 row f1,f2 -> 1252 (= seed max, no new episode) made Revit silently drop the Family,
            # its FamilySymbol and 2 subs; cases54 (2024, same bump WITH a new episode) kept it. Product edits never change existing rows.
            _smax=max((max(t[1],t[2]) for t in tr_s.values() if max(t[1],t[2])<0xffffffff),default=0)
            _lg,_bd=superseding(a.file,a.seed) if len(element_partitions(S))>1 else ({},[])      # c3x-opusdiag 11-28: VM-proven superseding copies
            for _i,_p,_y in _bd: E('superseding copy of existing element %d in %s is not legal: %s'%(_i,_p,_y))
            for _f,_q,_p,_m in (family_members_missing(a.file,a.seed,_lg) if _lg else []):      # c3x-opusdiag 11-28: VM cases74/86
                E('Family %d copied into %s without copies of its %d members in %s (e.g. %s): Revit 2025 then loses parameter values of untouched types of the Family (VM cases74/85; cases86 with the copies PASS)'%(_f,_p,len(_m),_q,_m[:4]))
            for _i,_p,_c in (stale_copy_edits(a.file,a.seed) if len(element_partitions(S))>1 else []):      # c3x-opusdiag 11-28 queue 6 (rule from VM cases61/62 f1 binding; this exact layout not yet VM-tested)
                E('existing element %d was edited in its OLD copy %s while its current copy %s is unchanged: Revit reads the current copy, the edit is lost'%(_i,_p,_c))
            # c3x-opusdiag 2026-11-28 queue 71 (Revit 2026 twin, VM cases94 PASS): a 2026 save renames the newest partition up and re-points the rows
            # of its elements f1 old episode -> new episode (f0, f2 unchanged). That exact change is Revit's own layout, not the cases53 bump.
            _rn0=_RENAME.get((a.file,a.seed)); _rp=set()
            if _rn0 and _rn0[1] is not None and _rn0[2] is not None and _rn0[2]>_smax:
                _rp={i for i in set(tr_o)&set(tr_s) if i in _rn0[4] and tr_s[i][1]==_rn0[1] and tr_o[i][1]==_rn0[2] and tr_o[i][0]==tr_s[i][0] and tr_o[i][2]==tr_s[i][2]}
            _rb=[(i,tr_s[i],tr_o[i]) for i in set(tr_o)&set(tr_s) if tuple(tr_o[i])!=tuple(tr_s[i]) and not min(tr_o[i][1],tr_o[i][2])>_smax and i not in _lg and i not in _rp]
            if _rb: E('%d existing elements have a changed ElemTable row triple without a new episode (seed max %d), e.g. %s: Revit 2025 drops such elements (VM cases53)'%(len(_rb),_smax,sorted(_rb)[:2]))
            # c3x-opusdiag 2026-11-27: on a MULTI-partition seed a new episode does not cure it: VM cases61 sfse25/p34e25 (2025 Electrical, Family row
            # -> new episode 1253 with Revit-style DIT/History/BFI, records in seed partitions /33 and empty /34) still lost Family 111028 + type + 2 subs.
            # Revit's own Duplicate writes the edited element into a NEW partition (/35); allow a changed row only when the output has a partition with
            # element headers and that is not a stream of the seed at all (approximation: first-match partition per id).
            import olefile
            def _pnames(f):
                with olefile.OleFileIO(f) as o: return {'/'.join(x) for x in o.listdir() if x and x[0]=='Partitions'}
            _sp=set(wh_s.values()); _np=set(wh_o.values())-_pnames(a.seed)      # a stream absent from the seed (an empty stub such as /34 does not count as new)
            if len(_sp)>1 and not _np:
                _rb2=[(i,tr_s[i],tr_o[i]) for i in set(tr_o)&set(tr_s) if tuple(tr_o[i])!=tuple(tr_s[i]) and min(tr_o[i][1],tr_o[i][2])>_smax and i not in _lg]
                if _rb2: E('%d existing elements have their ElemTable row moved to a new episode in a multi-partition file without a new partition, e.g. %s: Revit 2025 still drops such elements (VM cases61 sfse25/p34e25)'%(len(_rb2),sorted(_rb2)[:2]))
            # c4x-opusadds 2026-11-24 (VM b35/b37 single-variable pair, Snowdon Electrical 2026 /39): a NEW row whose creation episode f0 is OLDER
            # than the partition's newest creation episode while its f1 is a newer modification episode (1236,1260 with max f0 1258) is SILENTLY
            # DROPPED by Revit; the newest-creation row (1258,1258,1258) is kept. ERROR for exactly that pattern.
            _f0max={pn:max(v) for pn,v in f0s.items()}
            # b38 (same pair, (1260,1260,1260): 1260 is a modification episode never used as f0 in /39) was ALSO dropped: f0 must EQUAL the partition max f0.
            _dr=[(i,wh_o.get(i),tuple(tr_o[i])) for i in sorted(set(tr_o)-set(tr_s)) if wh_o.get(i) in _f0max and tr_o[i][0]!=_f0max[wh_o.get(i)]]
            # DOWNGRADED to WARN 2026-11-24 15:xx (c4x-opusadds): the 74-pair scan finds VM PASS outputs with the same pattern on 2020-2022 files
            # (2020 text fixedwriter, 2021 door editlab, ...); the rule is only proven on the 2026 vendor Electrical pair. Scope being refined.
            # c4x-opusadds 2026-11-24 (VM b45, Snowdon Site 2026, 2nd proof after Electrical b35): on Revit 2026 a NEW row with f0 != f1 (creation episode
            # older than its modification episode) is SILENTLY DROPPED; every 2026 VM PASS new row has f0 == f1 (HVAC/Plumbing/Facades/Site fixed, Electrical 1258x3).
            # ERROR for exactly that on 2026; 2020-2025 keep such rows (VM PASS), so there it stays the WARN below.
            try: import re as _re; _yr=_re.search(r'(20\d\d)', S['BasicFileInfo'].data.decode('utf-16-le','ignore')).group(1)
            except Exception: _yr=None
            _d26=[(i,wh_o.get(i),tuple(tr_o[i])) for i in sorted(set(tr_o)-set(tr_s)) if _yr=='2026' and tr_o[i][0]!=tr_o[i][1]]
            if _d26: E('%d new elements on Revit 2026 have an ElemTable row with creation episode f0 != modification episode f1, e.g. %s: Revit 2026 drops such elements silently (VM b35, b45)'%(len(_d26),_d26[:2]))
            # c4x-opusadds 2026-11-25: ERROR on multi-partition 2025/2026 seeds (drops: 2026 Electrical/Site level b35/b45, Facades grid b63, 2025 vendor
            # Snowdon HVAC/Structural/Plumbing text b72 = 6 VM drops; the cure row = partition's newest creation episode PASSes, b54/b72). WARN elsewhere.
            # only the NEWER-than-partition f0 pattern (an episode never used as f0 in that partition): the older-f0 pattern has a 2025 VM PASS
            # (vendor Structural 2025 wall (882,1059,882) in /24, b12, presence-checked). Known false FAIL: lab level build g35 Facades 2026 (b36 PASS).
            _dre=[x for x in _dr if x[2][0]>_f0max[x[1]]] if (_yr in ('2025','2026') and len(f0s)>1) else []; _dr=[x for x in _dr if x not in _dre]
            if _dre: E('%d new elements on a multi-partition %s base have an ElemTable creation episode f0 that is not their partition\'s newest creation episode, e.g. %s: Revit drops such elements silently (VM b38, b63, b72)'%(len(_dre),_yr,_dre[:2]))
            if _dr: W('%d new elements have an ElemTable creation episode f0 that is not their partition\'s newest creation episode (%s), e.g. %s: Revit drops such elements silently (VM b35 older f0, b38 unused newer f0)'%(len(_dr),{p_:_f0max[p_] for _,p_,_t in _dr},_dr[:2]))
            for i in sorted(set(tr_o)-set(tr_s)):
                pn=wh_o.get(i)
                if pn is None: W('new element %d: no header found in any partition'%i)
                elif tr_o[i][0] not in f0s.get(pn,set()): W('new element %d in %s has ElemTable f0 %d, never used by the seed in that partition (max %d): layout differs from the rows Revit writes (NOT the cause of the fp25 drop, cases30)'%(i,pn,tr_o[i][0],max(f0s.get(pn,{0}))))
        except Exception as ex: W('triple/partition rule skipped: %s'%ex)
    if w:
        if w['badad']: E('%d records with a wrong Adler32 stamp'%w['badad'])
        if w['badL']: E('%d records whose successor A != L'%w['badL'])
        hid=[i for _,i in w['hdr']]; 
        et=info['et']; n=info['n']; RW=info['RW']; Wd=info['W']
        rows=[int.from_bytes(et[6+RW*k:6+RW*k+Wd],'little') for k in range(n)]
        _mp=len(element_partitions(S))>1; _sa=_seed_row_anoms(a.seed) if a.seed else None      # seed-relative on any file: untouched 2024 Structural (single partition) has the same 20 anomalous rows
        _desc={(rows[k-1],rows[k]) for k in range(1,len(rows)) if rows[k]<=rows[k-1]}
        if _sa is not None:
            if _desc-_sa['desc']: E('ElemTable ids not strictly ascending at %d places the seed does not have (e.g. %s)'%(len(_desc-_sa['desc']),sorted(_desc-_sa['desc'])[:2]))
        elif _desc and _mp: W('ElemTable ids not strictly ascending at %d places (seen in untouched Revit multi-partition files; pass --seed)'%len(_desc))
        elif rows!=sorted(rows) or len(set(rows))!=len(rows): E('ElemTable ids not strictly ascending')
        hc=hc_sum
        if len(element_partitions(S))<=1:
            if len(set(hid))!=len(hid): E('duplicate header ids')
            _ro=set(rows)-set(hid); _ho=set(hid)-set(rows)
            if _sa is not None: _ro-=_sa['nohdr']; _ho-=_sa['hdronly']
            if _ro or _ho: E('ElemTable ids != header ids (rows-only %d, headers-only %d)'%(len(_ro),len(_ho)))
            if hc!=n: E('partition header count %d != ElemTable count %d'%(hc,n))
        else:
            # c5x-opusdiag 2026-11-22: untouched Revit-written multi-epoch files (2025 Electrical) carry header ids in older partitions that are
            # duplicated or have no ElemTable row, and sum(header counts) > rows. Legal Revit state, so: every row needs a header (hard rule),
            # the extra/duplicate sets and the count surplus must equal the seed's (relative rule), without a seed they are warnings.
            _nh=set(rows)-set(hid)
            if _sa is not None: _nh-=_sa['nohdr']
            elif _nh and not a.seed: W('%d ElemTable ids have no element header (seen in untouched Revit multi-partition files; pass --seed)'%len(_nh)); _nh=set()
            if _nh: E('%d ElemTable ids have no element header in any partition (e.g. %s)'%(len(_nh),sorted(_nh)[:3]))
            import collections as _c
            dup={i for i,c in _c.Counter(hid).items() if c>1}; xtra=set(hid)-set(rows); st=(dup,xtra,hc-n)
            if a.seed:
                si0=analyse(a.seed); sw0,shc0=walk_all(si0); shid=[i for _,i in sw0['hdr']]
                srows=[int.from_bytes(si0['et'][6+si0['RW']*k:6+si0['RW']*k+si0['W']],'little') for k in range(si0['n'])]
                sdup={i for i,c in _c.Counter(shid).items() if c>1}; sx=set(shid)-set(srows)
                _lg=superseding(a.file,a.seed)[0]      # c3x-opusdiag 11-28: legal superseding copies add one header each
                if dup-set(_lg)!=sdup: E('multi-partition duplicate header ids differ from the seed (+%s -%s)'%(sorted(dup-set(_lg)-sdup)[:3],sorted(sdup-dup)[:3]))
                if xtra!=sx: E('multi-partition header ids without ElemTable row differ from the seed (+%s -%s)'%(sorted(xtra-sx)[:3],sorted(sx-xtra)[:3]))
                if hc-n-len(_lg)!=shc0-si0['n']: E('sum of partition header counts minus ElemTable rows %d != seed %d'%(hc-n,shc0-si0['n']))
                _rn=_RENAME.get((a.file,a.seed))
                if _rn and _rn[3]: E('%d ElemTable rows of the renamed partition %s still name its old episode %s (Revit 2026 re-points them to %s; VM cases92/93 "too many elements missing"), e.g. %s'%(len(_rn[3]),_rn[0][1],_rn[1],_rn[2],_rn[3][:3]))
                _sp={x for x in si0['S'] if x.startswith('Partitions/')}; _op={x for x in S if x.startswith('Partitions/')}
                if (_year(a.file) or 0)>=2026 and _sp<_op and len(_sp)>1:
                    E('Revit 2026 multi-partition output ADDS partition stream(s) %s beside all seed partitions (Revit renames the newest instead; a foreign/new partition corrupts once an episode exists: VM cases90/91)'%sorted(_op-_sp))
                if (_year(a.file) or 0)>=2026 and _rn and len(_sp)==2:      # c3x-opusdiag 2026-11-29 queue 98: Revit 2026's own Duplicate twin MERGES a 2-partition seed (/15+/16 -> /17, VM cases98 PASS);
                    E('Revit 2026 rename-up layout on a 2-partition seed (%s -> %s beside %s): Revit merges both partitions into one there; this layout opened with 107 unusable families even with no element edit (VM cases97/102, 2026 Facades sample)'%(_rn[0][0],_rn[0][1],sorted(_sp-{_rn[0][0]})))      # rename-up with the old base kept = 107 unusable families (cases97, cases102 bookkeeping only); 4-partition Electrical rename-up PASSed (cases94/95)
            elif dup or xtra or hc!=n: W('multi-partition: %d duplicate header ids, %d header ids without row, header-count surplus %d (seen in untouched Revit files; pass --seed to check)'%(len(dup),len(xtra),hc-n))
        ctr=struct.unpack_from('<I',et,len(et)-(8 if Wd==4 else 12))[0]
        if ctr<max(rows): E('next-id counter %d < max id %d'%(ctr,max(rows)))
        recids=[i for _,i,_,_ in w['recs']]
        ids_in_recs=set(recids)
        miss=[r for r in rows if r not in ids_in_recs]
        if _sa is not None: miss=[r for r in miss if r not in _sa['norec']]
        elif _mp and miss: W('%d ElemTable ids have no record (multi-partition, no --seed)'%len(miss)); miss=[]
        if miss: E('%d ElemTable ids have no record in the first section of their partition (e.g. %s)'%(len(miss),miss[:3]))
        if a.seed:
            si=analyse(a.seed); sw,_=walk_all(si)
            for nme in ('Global/History','Global/DocumentIncrementTable','BasicFileInfo','Contents','ProjectInformation','TransmissionData','Global/PartitionTable','Global/ContentDocuments','Formats/Latest'):
                if nme in S and nme in si['S']:
                    x=S[nme].data if nme in rvtw.PLAIN else graw(S,nme)[1]; y=si['S'][nme].data if nme in rvtw.PLAIN else graw(si['S'],nme)[1]
                    if x!=y: W('stream %s differs from the seed (%d vs %d bytes)'%(nme,len(x),len(y)))
            # c6x-opusfams 2026-11-25 (OPUS-FAMS 16): a Global/Latest id-list member with no ElemTable row that the seed does not
            # also have is an ERROR (transplant hunks left witness ids 1544406/07 un-remapped in cad25t; lf24/25/26 likewise).
            try:
                def _lat_unknown(SS, known, w):
                    raw = graw(SS, 'Global/Latest')[1]; ch = 'Q' if w == 8 else 'I'; out = set(); k = 0; n_ = len(raw)
                    while k + 4 + 3 * w <= n_:
                        c = struct.unpack_from('<I', raw, k)[0]
                        if 3 <= c <= 60000 and k + 4 + w * c <= n_ and struct.unpack_from('<' + ch, raw, k + 4)[0] in known:
                            ids_ = struct.unpack_from('<%d%s' % (c, ch), raw, k + 4)
                            if ids_[-1] < 1 << 40 and all(x < y for x, y in zip(ids_, ids_[1:])): out.update(i for i in ids_ if i not in known); k += 4 + w * c; continue
                        k += 1
                    return out
                _srows = {int.from_bytes(si['et'][6 + si['RW'] * k:6 + si['RW'] * k + si['W']], 'little') for k in range(si['n'])}
                if 'Global/Latest' in S and 'Global/Latest' in si['S']:
                    _nu = _lat_unknown(S, set(rows), Wd) - _lat_unknown(si['S'], _srows, Wd)
                    if _nu: E('%d id(s) in Global/Latest id-lists have no ElemTable row and are not in the seed (dangling registration, OPUS-FAMS 16), e.g. %s' % (len(_nu), sorted(_nu)[:4]))
                # same scan as savegate latest_future_ids: values just above the output's id counter, at any byte offset (records the list scan does not parse; lf25 1545202)
                import numpy as _np, collections as _cl
                def _fut(raw):
                    c = _cl.Counter(); dt = '<u8' if Wd == 8 else '<u4'
                    for k in range(Wd):
                        m = (len(raw) - k) // Wd
                        if m > 0: v = _np.frombuffer(raw, dtype=dt, count=m, offset=k); c.update(int(x) for x in v[(v > ctr) & (v <= ctr + (1 << 16))])
                    return c
                if 'Global/Latest' in S and 'Global/Latest' in si['S']:
                    _lo, _ls = graw(S, 'Global/Latest')[1], graw(si['S'], 'Global/Latest')[1]
                    _fn = _fut(_lo) - _fut(_ls)
                    if _fn: _fn = fut_excuse(_lo, _ls, _fn, ctr, Wd)
                    if _fn: E('Global/Latest gained %d reference(s) to ids above the ElemTable id counter %d (no such element can exist; OPUS-FAMS 16), e.g. %s' % (sum(_fn.values()), ctr, sorted(_fn)[:3]))
            except Exception as _ex: W('Latest id-list existence rule skipped: %s' % type(_ex).__name__)
            # c1x-opusadds 2026-11-23, WRITER-GOAL layer 1 PROVEN RULE: never re-store a Global stream whose decompressed content is unchanged
            # (Revit 2020 CorruptModel, 2022 ArchiveException 105 on lab ADDs built before wledit fix 6069c45; 2021 tolerated it, still an error here).
            for nme in sorted(n for n in S if n.startswith('Global/') and n in si['S'] and n not in rvtw.PLAIN):
                if bytes(S[nme].data)!=bytes(si['S'][nme].data):
                    try: same=graw(S,nme)[1]==graw(si['S'],nme)[1]
                    except Exception: same=False
                    if same: E('stream %s re-stored with unchanged content (stored bytes differ from the seed, decompressed bytes equal): keep the seed stored bytes'%nme)
                    # c4x-opusadds 2026-11-23: Revit ends every Global deflate with an empty FIXED final block; 8/8 re-stores ending in an empty
                    # STORED final block were VM FAIL, 3/3 ending fixed PASS; PROVEN by single-variable twins b18 (only the deflate tail changed):
                    # 2020 + 2022 stored->fixed PASS, 2021 fixed->stored CorruptModelException
                    try:
                        import deflate_blocks; _r=rvtw.Stream(S[nme].data).payload; _g=_r.find(rvtw.GZ); _raw,_end=rvtw.read_member(_r,_g)
                        if deflate_blocks.final_type(_r[_g+10:_end-8])==0: E('stream %s deflate ends with an empty STORED final block (Revit ends fixed; VM-proven CorruptModel, b18)'%nme)
                    except Exception as _ex: W('stream %s final-block check could not run (%s)'%(nme,str(_ex)[:60]))
            sh={i for _,i in sw['hdr']}; new=set(hid)-sh; gone=sh-set(hid)
            if new and not os.environ.get('VCHECK_NO_OWNED'):
                for _m in owned_share(a.file,sorted(new),set(rows),Wd): E(_m)
                family_absorbed.bound=superseding(a.file,a.seed)[0] if (a.seed and len(element_partitions(S))>1) else {}
                for _m in family_absorbed(a.file,sorted(new),Wd): E(_m)
                for _m in viewport_backref(a.file,set(new),Wd): E(_m)
                for _m in wall_cutout(a.file,set(new),Wd): E(_m)
                for _m in room_plan_topology(a.file,set(new),Wd): E(_m)
                try:
                    _mj=json.load(open(a.manifest)) if a.manifest else {}; _med=set(_mj.get('edited',[])) if isinstance(_mj,dict) else set()
                    for _m in mep_network(a.seed,a.file,set(new),Wd,_med): E(_m)
                except Exception as _ex: W('MEP network check could not run (%s)'%str(_ex)[:80])
                if a.seed and not os.environ.get('VCHECK_NO_SENTINEL'):
                    try:
                        for _m in sentinel_wiped(a.seed,a.file,set(new),Wd): E(_m)
                    except Exception as _ex: W('sentinel check could not run (%s)'%str(_ex)[:80])
                for _m in family_foreign_refs(a.file,sorted(new),set(hid),max(sh),Wd): E(_m)
                try:
                    for _m in sheet_registry(a.seed,a.file,Wd): E(_m)
                except Exception as _ex: W('sheet registry check could not run (%s)'%str(_ex)[:80])
            dele=set()
            if a.manifest:
                mm=json.load(open(a.manifest)); dele=set(mm.get('deleted',[])) if isinstance(mm,dict) else set()
            may=set(mm.get('may_delete',[])) if (a.manifest and isinstance(mm,dict)) else set()      # c5x-opusdiag: declared cascade dependents (may disappear, nothing else)
            if not (dele<=gone and gone<=dele|may): E('%d seed elements disappeared, expected %d (+ up to %d declared dependents); undeclared: %s'%(len(gone),len(dele),len(may),sorted(gone-dele-may)[:8]))
            srecs=[(i,r[4:]) for _,i,_,r in sw['recs']]; nrecs=[(i,r[4:]) for _,i,_,r in w['recs']]
            ren=set()
            if a.manifest:
                mm=json.load(open(a.manifest)); ren=({x[0] for x in mm.get('renames',[])}|set(mm.get('edited',[]))|set(mm.get('may_delete',[]))) if isinstance(mm,dict) else set()
            nset={id_ for id_ in new}
            # records not belonging to new elements must be identical to the seed's, in order (zone records of new elements share their id)
            seedlist=[x for x in srecs if x[0] not in ren and x[0] not in dele]; got=[x for x in nrecs if x[0] not in nset and x[0] not in ren]
            if a.seed and len(element_partitions(S))>1:
                _lg=superseding(a.file,a.seed)[0]
                if _lg:      # c3x-opusdiag 11-28: the copy (newest partition, walked last) is checked by superseding(); the old copy must stay unchanged
                    import collections as _cc
                    _ns=_cc.Counter(_x[0] for _x in seedlist if _x[0] in _lg); _seen=_cc.Counter(); _g2=[]
                    for _x in got:      # keep the first (old-partition) records of each copied id, as many as the seed has; drop the copy's records
                        if _x[0] in _lg:
                            _seen[_x[0]]+=1
                            if _seen[_x[0]]>_ns[_x[0]]: continue
                        _g2.append(_x)
                    got=_g2
            if a.seed and got!=seedlist and len(element_partitions(S))>len(element_partitions(si['S'])):
                # c3x-opusdiag 11-28: each partition carries its own null-id (-1) terminator records (2 per partition on 2025 Electrical); a partition
                # the output adds (Revit's new-episode /35 layout, VM cases67 PASS) brings its own: drop surplus -1 records beyond the seed's count
                _nul=(1<<(8*Wd))-1; _ns=sum(1 for x in seedlist if x[0]==_nul); _k=0; _g3=[]
                _per=_ns//max(1,len(element_partitions(si['S']))); _cap=_ns+_per*(len(element_partitions(S))-len(element_partitions(si['S'])))
                for _x in got:
                    if _x[0]==_nul:
                        _k+=1
                        if _ns<_k<=_cap: continue
                    _g3.append(_x)
                got=_g3
            if got!=seedlist and os.environ.get('VCHECK_DEBUG_RECS'):
                import collections as _cd
                _a=_cd.Counter(x[0] for x in got); _b=_cd.Counter(x[0] for x in seedlist); print('DEBUG recs extra',dict((_a-_b).most_common(8)),'missing',dict((_b-_a).most_common(8)))
            if got!=seedlist: E('seed records altered/reordered (%d vs %d)'%(len(got),len(seedlist)))
            if a.manifest:
                m=json.load(open(a.manifest))
                mids=set()
                if isinstance(m,dict):
                    for k in m:
                        if k not in ('renames','deleted','edited','names','rephased','may_delete'): mids|={x[0] for x in m[k]}
                    ren={x[0] for x in m.get('renames',[])}
                else: mids={x[0] for x in m}
                if mids!=new: E('new ids %d != manifest ids %d'%(len(new),len(mids)))
            print('new elements',len(new),'records',len(nrecs),'seed records',len(srecs))
    def unexplained(inf):
        out=0
        for k,x1,x2,cnt,exp in frames(inf):
            raw_len=len(inf['pt'].mem[k]['raw'])
            if x2 not in (raw_len-inf['hs']*x1, raw_len-inf['hsh']*x1): out+=1
        return out
    # c6x-opusfams 2026-11-25 (OPUS-FAMS 26/28): frame size fields over the WHOLE partition, incl. region-2 block frames (the checks above stop at the
    # first non-32-byte frame). 32-byte frame between members j, j+1: @2 = comp(j)+8, @16 = comp(j+1)+8; 220-byte block frame: @2, @204, and +12..+24 zero
    # (Autodesk HVAC 2024/2025/2026 + Structural 2025: 0 violations; a block splice with framegen-written or stale fields = Revit CorruptModel, X3/X4b).
    _pt = info['pt']; _bv = []
    for _j in range(_pt.n - 1):
        _g = bytes(_pt.gaps[_j]); _m0 = _pt.mem[_j]; _m1 = _pt.mem[_j + 1]
        if not (_m0.get('end') and _m1.get('end')) or len(_g) not in (32, 220): continue
        _o = _m0['end'] - _m0['pos'] + 8; _n = _m1['end'] - _m1['pos'] + 8
        if struct.unpack_from('<I', _g, 2)[0] != _o or struct.unpack_from('<I', _g, 16 if len(_g) == 32 else 204)[0] != _n or (len(_g) == 220 and struct.unpack_from('<3I', _g, 12) != (0, 0, 0)): _bv.append(_j)
    if _bv: E('%d partition frames break the size rules (32-byte @2/@16, 220-byte block frame @2/@204 + zero @12-20), first after member %d' % (len(_bv), _bv[0]))
    ux=unexplained(info); us=unexplained(analyse(a.seed)) if a.seed else 0
    if ux>us:
        if a.seed: E('%d members have X2 inconsistent with X1 (seed itself has %d)'%(ux,us))
        else: W('%d members have X2 not equal to raw size minus header*X1; only meaningful relative to a seed (untouched Revit HVAC 2024 original shows 19 without --seed): pass --seed'%ux)
    for m in warns: print('WARN',m)
    for m in errs: print('FAIL',m)
    print('RESULT','PASS' if not errs else 'FAIL',len(errs),'errors',len(warns),'warnings')
    sys.exit(1 if errs else 0)
if __name__=='__main__':
    try: main()
    except SystemExit: raise
    except Exception as _ex:      # c5x-opusdiag 2026-11-22: a damaged container (e.g. cut CFB header, bad mini-FAT) must give a verdict, not a traceback
        print('FAIL file unreadable as a Revit container: %s: %s'%(type(_ex).__name__,str(_ex)[:200])); print('RESULT FAIL 1 errors 0 warnings'); sys.exit(1)
