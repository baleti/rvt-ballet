"""add ONE FillPatternElement to a seed (any year) through rvtgen (member-splitting insertion) - 2020 feasibility test"""
import sys,struct,os,argparse; sys.path.insert(0,'~/rvt-research/write-lab')
import rvtgen,genlib
ap=argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('--src',type=int,required=True); ap.add_argument('--name',default='WL pattern'); ap.add_argument('--layout-ref',type=int,help='a SAME-CLASS element already in the newest element partition: an older-partition template whose layout signature equals it is cloned as-is (VM cases40)'); ap.add_argument('--reg-mirror',action='store_true',help='register the clone exactly like its source: if the source id is in NO sorted Global/Latest id list (2025 text/dimension types), add the clone to none; more than one list still refused'); ap.add_argument('--name-field',default='FillPattern.m_name',help='log field holding the element name (e.g. LinePattern.m_name for a LinePatternElem clone)'); ap.add_argument('--n',type=int,default=1); ap.add_argument('--triple'); ap.add_argument('--skip',type=int,default=0); ap.add_argument('--part',help='build the new element in this partition (default: the first)'); ap.add_argument('--tmpl-part',help='partition that holds the source element (template only)'); ap.add_argument('--drop-geomtable',action='store_true',help='upgrade an older-epoch record to the current layout: null Element.m_pGeomTable and remove the serialized geometry table after FillPatternElem.m_ownerId (c5x-opusdiag, twin vs src 21)'); ap.add_argument('--reg-src',type=int,help='register the new id in the Latest list that holds THIS id (default --src); needed with --tmpl-seed'); ap.add_argument('--tmpl-seed',help='take the template from ANOTHER file (e.g. a Revit-made twin); the source id is replaced by the new id like any clone')
a=ap.parse_args()
if os.path.exists(a.out) and os.path.exists(a.seed) and os.path.samefile(a.seed,a.out): sys.exit('REFUSED: output is the input file (never in place); nothing written')      # c3x-opusjudge 2026-11-23
S=a.src
def newest_element_partition(path):
    """highest-numbered Partitions/N that OWNS ElemTable rows (c5x-opusdiag 2026-11-22: was 'header count > 0', which on 2026 Electrical
    picks /41, a partition with headers but no element rows where Revit 2026 drops new elements (c3x-opusjudge VM, write-lab 2eda258))"""
    if not os.environ.get('WL_NEWEST_BY_HEADER'):
        _tr,_wh=rvtgen.row_partitions(path); _own={p for p in _wh.values() if p}
        if _own: return max(_own,key=lambda p:int(p.split('/')[1]))
    import olefile; o=olefile.OleFileIO(path); best=None
    for e in o.listdir():
        if e[0]=='Partitions' and len(e)==2 and e[1].isdigit():
            d=o.openstream(e).read(64)
            if len(d)>=18 and struct.unpack_from('<I',d,14)[0]>0 and (best is None or int(e[1])>int(best.split('/')[1])): best='Partitions/'+e[1]
    o.close(); return best
if a.tmpl_seed or (a.tmpl_part and a.tmpl_part!=a.part):      # c5x-opusdiag H_last: template from the source's partition, build in another one (newest epoch)
    import gc; _gt=rvtgen.Gen(a.tmpl_seed or a.seed,part=a.tmpl_part); T=_gt.template(S); del _gt; gc.collect()
    g=rvtgen.Gen(a.seed,part=a.part)
else:
    g=rvtgen.Gen(a.seed,part=a.part); T=g.template(S)
W=g.W; idS=struct.pack(g.IDF,S); idR=struct.pack(g.IDF,a.reg_src or S); print('building in',g.pn)
_newest=newest_element_partition(a.seed); _tmpl_from=None if (a.tmpl_seed or a.drop_geomtable) else (a.tmpl_part if (a.tmpl_part and a.tmpl_part!=a.part) else g.pn)
if _newest and g.pn!=_newest and not os.environ.get('WL_OLD_PART_FORCE'):
    # c5x-opusdiag 2026-11-22 cases38: even Revit's own current-layout record is silently dropped when placed in an older partition
    sys.exit('REFUSED: building in %s but the newest element partition is %s: Revit 2025 drops new elements placed in an older partition (VM cases21-38); pass --part %s; nothing written'%(g.pn,_newest,_newest))
L={n:(o,e) for n,o,e,_ in T['log']}
def _no_geom_cache(rec,L):
    # c5x-opusdiag 2026-11-22 cases39 (VM PASS, Revit 2025 full readback): an older-partition FillPatternElement whose
    # Element.m_pGeomTable is the 4-byte null (no cached empty geometry table) is already in the current layout and clones as-is
    # VM-proven for FillPatternElem only (cases39); other classes need their own VM proof (cases41 pending) or --layout-ref
    if 'FillPatternElem.m_ownerId' not in L and not os.environ.get('WL_NULLGP_ANYCLASS'): return False
    gp=L.get('Element.m_pGeomTable'); return bool(gp) and gp[1]-gp[0]==4 and bytes(rec[gp[0]:gp[1]])==b'\x00'*4
def _owned_refs(L):
    # c5x-opusdiag 2026-11-22: Revit's own Duplicate of a text type / dimension type (VM twin, tools/rvt_revit_duptype) creates the type
    # PLUS its private CategoryElem/GStyleElem/FontElem sub-elements (4 and 8 elements) and points the copy at them; a single-record
    # clone sharing the source's font/category ids opens but is SILENTLY DROPPED (VM cases41). gen_fill cannot cascade, so refuse.
    import re; pat=re.compile(r'(m_fontId|ategoryId|CatId)$')
    return sorted({n for n in L if pat.search(n) and not n.startswith(('Element.','GInfo.'))})
_own=_owned_refs(L)
if _own and not os.environ.get('WL_OWNED_FORCE'):
    sys.exit('REFUSED: template %d references private style sub-elements (%s); Revit duplicates those with the type and drops a clone that shares them (VM cases41, twin); nothing written'%(S,', '.join(_own[:4])))
def _rvt_year(path):
    import re,olefile
    try: return int(re.search(r'(20[12]\d)',olefile.OleFileIO(path).openstream('BasicFileInfo').read().decode('utf-16le','ignore')).group(1))
    except Exception: return None
# c5x-opusdiag 2026-11-22 cases42: the same null-gp fill-pattern clone /38 -> /39 on the 2026 Electrical sample is SILENTLY DROPPED by
# Revit 2026 (cases39 passed on 2025). Cross-partition as-is clones are VM-proven on Revit 2025 only; other years stay refused.
_XPART_OK=(_rvt_year(a.seed)==2025) or bool(os.environ.get('WL_XPART_ANYYEAR'))
def _header_partitions(path):
    import olefile; o=olefile.OleFileIO(path); r=[]
    for e in o.listdir():
        if e[0]=='Partitions' and len(e)==2 and e[1].isdigit():
            d=o.openstream(e).read(64)
            if len(d)>=18 and struct.unpack_from('<I',d,14)[0]>0: r.append('Partitions/'+e[1])
    o.close(); return r
# c5x-opusdiag 2026-11-22: on Revit 2026 the only gen_fill PASS is a single-partition file (HVAC, cases42 h26fp); on the Electrical
# sample (header-only partitions /40 /41) fill-pattern clones were SILENTLY DROPPED both across (/38->/39, cases42) and within a
# partition (/38, cases44). Until a multi-partition 2026 build passes, refuse every 2026+ file with more than one element partition.
if (_rvt_year(a.seed) or 0)>=2026 and len(_header_partitions(a.seed))>1 and not os.environ.get('WL_2026_MULTIPART_FORCE'):
    sys.exit('REFUSED: Revit %d file with %d element partitions (%s): gen_fill clones on such 2026 files were silently dropped by Revit (VM cases42/44); only single-partition 2026 files are proven; nothing written'%(_rvt_year(a.seed),len(_header_partitions(a.seed)),', '.join(_header_partitions(a.seed))))
if _tmpl_from and _newest and _tmpl_from!=_newest and not _XPART_OK and not os.environ.get('WL_OLD_PART_FORCE'):
    sys.exit('REFUSED: cloning a record from %s into %s is VM-proven on Revit 2025 only; Revit 2026 silently dropped the same fill-pattern clone (cases42 e26fp); build from a template in %s; nothing written'%(_tmpl_from,_newest,_newest))
if _tmpl_from and _newest and _tmpl_from!=_newest and g.pn==_newest and _no_geom_cache(T['rec'],L):
    print('old-partition template %d has no geometry-table cache: current layout, cloned as-is (VM cases39)'%S); _tmpl_from=None
def layout_sig(T):
    # ordered distinct field names + byte size of every pointer field (m_p*) at its first occurrence; arrays/strings may vary in length
    seen={}; 
    for n,o,e,_ in T['log']:
        if n not in seen: seen[n]=(e-o) if n.split('.')[-1].startswith('m_p') else None
    return tuple(seen.items())
if _tmpl_from and _newest and _tmpl_from!=_newest and g.pn==_newest and a.layout_ref:
    # c5x-opusdiag 2026-11-22 cases40 (VM PASS, Revit 2025 full readback): a /31 LinePatternElem whose layout equals the /33 one clones as-is
    try: R=g.template(a.layout_ref)
    except Exception as ex: sys.exit('REFUSED: --layout-ref %d is not in the build partition %s (%s); nothing written'%(a.layout_ref,g.pn,ex))
    if layout_sig(R)==layout_sig(T): print('old-partition template %d has the same layout as %d in %s: cloned as-is (VM cases40)'%(S,a.layout_ref,g.pn)); _tmpl_from=None
    else: sys.exit('REFUSED: old-partition template %d differs in layout from %d in %s (field sequence or pointer sizes); nothing written'%(S,a.layout_ref,g.pn))
if _tmpl_from and _newest and _tmpl_from!=_newest and not os.environ.get('WL_OLD_PART_FORCE'):
    # c5x-opusdiag 2026-11-22 (VM, Revit 2025 Electrical): a record cloned from an OLDER partition of a multi-epoch file is in an older
    # layout: kept in its partition Revit silently drops the element (cases21/22/29/30), moved to the newest one Revit cannot re-save it
    # (cases34, 'incorrect schema'); a current-layout record (Revit twin) in the newest partition passes (cases36). Fail closed.
    sys.exit('REFUSED: template record of %d comes from %s but the newest element partition is %s: an as-is clone of an older-epoch record is dropped or breaks the re-save in Revit 2025 (VM cases21-34); this record carries the cached geometry table (non-null m_pGeomTable); use a current-layout template (--tmpl-seed), or --drop-geomtable --part <newest> (layout upgrade, VM cases37 PASS), or WL_OLD_PART_FORCE=1 for experiments; nothing written'%(S,_tmpl_from,_newest))
L={n:(o,e) for n,o,e,_ in T['log']}
et=g._et(); RW=g.RW; n_=struct.unpack_from('<I',et,2)[0]
tr=g.best_triple(own_partition=not os.environ.get('WL_GLOBAL_TRIPLE'))      # best row of the partition the record goes into (fp25 drop); WL_GLOBAL_TRIPLE=1 = old rule
if a.triple: tr=tuple(int(x) for x in a.triple.split(','))
print('triple',tr)
new_ids=[]
g.nextid+=a.skip
for k in range(a.n):
    nid=g.nextid; g.nextid+=1; idN=struct.pack(g.IDF,nid); new_ids.append(nid)
    rec=bytearray(T['rec']); rec[4:4+W]=idN; rec[L['Element.m_id'][0]:L['Element.m_id'][1]]=idN
    nm=a.name+(str(k) if a.n>1 else ''); o,e=L[a.name_field]; rec[o:e]=genlib.ustr(nm)
    if a.drop_geomtable:      # old-epoch -> current layout (2025 Electrical: src 21 record vs the Revit-made twin's new pattern differ only here)
        gp=L.get('Element.m_pGeomTable'); ow=L.get('FillPatternElem.m_ownerId')
        if not gp or not ow: sys.exit('REFUSED: --drop-geomtable needs Element.m_pGeomTable and FillPatternElem.m_ownerId in the template log; nothing written')
        (g0,g1),(o0,o1)=gp,ow
        if g1-g0!=6 or rec[g0:g0+4]!=b'\xff'*4: sys.exit('REFUSED: template m_pGeomTable is not a 6-byte (-1, class) pointer: %s; nothing written'%bytes(rec[g0:g1]).hex())
        blob=bytes(rec[o1:o1+25])
        if blob!=b'\xff'*8+b'\x00'*17: sys.exit('REFUSED: the 25 bytes after m_ownerId are not the empty geometry table seen in the 2025 sample: %s; nothing written'%blob.hex())
        rec=rec[:g0]+b'\x00'*4+rec[g1:o1]+rec[o1+25:]
    rec=g.stamp(bytes(rec))
    hdr=bytearray(T['hdr']); genlib.rep(hdr,idS,idN)
    item=bytearray(T['item']); genlib.rep(item,idS,idN)
    row=bytearray(T['row']); genlib.rep(row,idS,idN)
    struct.pack_into('<3I',row,8,*tr)
    g.new.append((bytes(hdr),rec,bytes(item),nid)); g.rows.append(bytes(row))
def reg(raw):
    LIM=1<<(31 if W==4 else 40); cand=[]; pos=raw.find(idR)
    while pos>=0:       # every occurrence of the source id; small ids also occur by chance, keep only those that sit in a sorted id run whose count field matches
        try:
            p=pos
            while p-W>=4 and struct.unpack_from(g.IDF,raw,p-W)[0]<struct.unpack_from(g.IDF,raw,p)[0] and struct.unpack_from(g.IDF,raw,p-W)[0]<LIM: p-=W
            last=pos
            while last+2*W<=len(raw) and struct.unpack_from(g.IDF,raw,last+W)[0]>struct.unpack_from(g.IDF,raw,last)[0] and struct.unpack_from(g.IDF,raw,last+W)[0]<LIM: last+=W
            cnt=struct.unpack_from('<I',raw,p-4)[0]
            if cnt==(last-p)//W+1 and cnt>1: cand.append((p,last,cnt))
        except struct.error: pass
        pos=raw.find(idR,pos+1)
    cand=sorted(set(cand))
    if not cand and a.reg_mirror: print('source %d is in no sorted Latest id list: clone not registered either (--reg-mirror)'%(a.reg_src or S)); return raw
    assert len(cand)==1,('source id sits in %d valid sorted id lists (need exactly 1)'%len(cand),cand[:4])
    p,last,cnt=cand[0]
    out=bytearray(raw); out[last+W:last+W]=b''.join(struct.pack(g.IDF,i) for i in new_ids); struct.pack_into('<I',out,p-4,cnt+len(new_ids)); return bytes(out)
g.latest_edits=[('Latest',reg)]
g.itag=T['item'][W+8:W+10]
g.commit(a.out)
sys.path.insert(0,os.path.expanduser('~/src/rvt-ballet/tools')); import rvt_parents_check as _pc; _pc.gate(a.seed,a.out)      # c3x-opusjudge 2026-11-23: new header parents must exist, no duplicates (removes the output, REFUSED otherwise)
print('ok',a.out)
