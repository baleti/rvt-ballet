"""rvt-ballet ADD LINK (clone-and-patch): duplicate an existing Revit link (symbol + instance + detail record, ids src..src+2) with new ids; same linked file. Derived from rvt_add_clone.py; Revit-made add pair (2020 and 2024 Autodesk samples) = exactly these 3 records.
Text notes etc: pass --nolatest."""
import sys,struct,os,argparse; sys.path.insert(0,'~/rvt-research/write-lab'); sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
def _refuse_hook(t, v, tb):      # any unexpected failure (truncated / unreadable / non-RVT input) is a plain refusal, never a traceback; the build goes to a .part file so nothing is left behind
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:120])); sys.exit(2)
sys.excepthook = _refuse_hook
def _out_checks(_o):      # output checks BEFORE the input is opened (the import-time partition scan below reads the seed)
    if os.path.islink(_o): sys.exit('REFUSED: output %s is a symbolic link; the build would replace the file it points to; give a plain path; nothing written' % _o)      # c3x-opusdiag 2026-11-29: _final = realpath(out) followed the link onto another file
    if os.path.lexists(_o) and os.environ.get('RVT_ADD_OVERWRITE') != '1': sys.exit('REFUSED: output file %s already exists; not overwritten (delete it first or set RVT_ADD_OVERWRITE=1); nothing written' % _o)      # same rule as rvt_add_clone (was silently replaced)
if len(sys.argv) > 2 and not sys.argv[1].startswith('-') and not sys.argv[2].startswith('-'): _out_checks(sys.argv[2])
os.environ['RVT_GEOM']='1'
import cfb as _cfb
_ps=sorted((n for n in _cfb.CFB(open(sys.argv[1],'rb').read()).streams() if n.startswith('Partitions/')),key=lambda n:int(n.split('/')[1])) if len(sys.argv)>1 and os.path.exists(sys.argv[1]) else []
if len(_ps)<=1 and os.environ.get('RVT_ADD_EDITENGINE') and any(os.environ.get(_k)=='1' for _k in ('HDR_SKIP','REC_SKIP','ITEM_SKIP')) and not os.environ.get('RVT_ADD_EDITENGINE_FORCE'):
    sys.exit('REFUSED: the edit engine on a single-partition project produced a file Revit 2024 rejects (CorruptModelException, HVAC 2024 2026-11-08); the default write-lab engine is the one with a Revit PASS. RVT_ADD_EDITENGINE_FORCE=1 overrides for experiments only')
_PROFILE_B = os.environ.get('RVT_ADD_PROFILE', 'B') == 'B' and len(_ps) <= 1 and not os.environ.get('RVT_ADD_EDITENGINE')      # default for single-partition since 2026-11-09: the former write-lab default (a1/DEF) is rejected by Revit 2024 (x2); RVT_ADD_PROFILE=A keeps it for experiments      # opt-in (c1x-rvtadd 2026-11-09): the only HVAC 2024 FI ADD layout Revit opened (bis/B_nomerge, x2): edit engine, header cut in at 259, insert NOT merged; readback of the new element still pending, so not the default
if _PROFILE_B:
    os.environ['RVT_ADD_EDITENGINE'] = '1'; os.environ['RVT_ADD_EDITENGINE_FORCE'] = '1'
    for _k in ('HDR_SKIP', 'REC_SKIP', 'ITEM_SKIP'): os.environ[_k] = '1'
    os.environ['INS_MERGE'] = '0'
if len(_ps)>1 or os.environ.get('RVT_ADD_EDITENGINE'):
    # multi-partition: the edit-lab engine (what rvtedit cp/aw/tn use) puts new items after the first few of each list (index 0 is special in real projects) and builds in the LAST big partition; the write-lab engine inserts at index 0 of partition 1
    sys.path.insert(0,os.path.expanduser('~/rvt-research/edit-lab'))
    for _k in ('HDR_SKIP','REC_SKIP','ITEM_SKIP'): os.environ.setdefault(_k,'1' if len(_ps)>1 else '0')      # single-partition: skip 0 reproduces the Revit-PASS write-lab bytes (HVAC 2024 a1, byte-identical, 2026-11-08); skip 1 = the rejected hvac_e/c12 layout
    _streams=_cfb.CFB(open(sys.argv[1],'rb').read()).streams()
    _big=[n for n in _ps if len(_streams[n].data)>20000]
    os.environ.setdefault('PART',(_big or _ps)[-1])
    import rvtgen_e as rvtgen
else:
    import rvtgen
import genlib
import rvt_idlist as idlist
ap=argparse.ArgumentParser(); ap.add_argument('seed'); ap.add_argument('out'); ap.add_argument('--src',type=int,required=True)
ap.add_argument('--dx',type=float,default=3.0); ap.add_argument('--dy',type=float,default=4.0); ap.add_argument('--dz',type=float,default=0.0); ap.add_argument('--nolatest',action='store_true'); ap.add_argument('--force',action='store_true',help='skip the dependents screen (instances that own children corrupt the model when copied)')
ap.add_argument('--instance-only',action='store_true',help='add only a new INSTANCE (+ its detail record) of the EXISTING link type src (Revit 2021 VM twin of_li21L: RevitLinkInstance.Create adds exactly these 2 elements, 0 changed; the type is not cloned, so no second type on the same linked file)'); ap.add_argument('--base',type=int,default=0,help='first new id (internal, multi-partition passes)'); ap.add_argument('--members',default='012',help='which of symbol(0)/instance(1)/detail(2) this pass clones (internal)')
ap.add_argument('--same-file',action='store_true',help='allow the new link type to keep pointing at the SAME linked file as the source (Revit 2024 VM 2026-11-13: with the target beside the host BOTH link types then read not loaded; a clone with its own path loads fine). Edit the new link type path afterwards (rvtedit set_link_path) instead of using this')
a=ap.parse_args(); _out_checks(a.out)
if not a.same_file and not a.instance_only and '--members' not in sys.argv and not os.environ.get('RVT_ADD_SAME_FILE'):
    sys.exit('REFUSED: the clone would point at the same linked file as the source link; Revit 2024 then fails to load BOTH link types when the file is present (VM-verified 2026-11-13). Re-run with --same-file only if you set a new path on the new link type afterwards')
if a.same_file and not a.instance_only:      # c4x-opusadds 2026-11-29 (VM b79): Revit 2025 then changes the SOURCE link type (Snowdon HVAC 2025 1363937 Room Bounding 0 -> 1)
    import rvt_layout_guard as _lg0
    if str(_lg0.year_of(a.seed)) == '2025': sys.exit('REFUSED: --same-file link clone on Revit 2025 changes the existing link type in Revit (VM b79: Room Bounding 0 -> 1 on the source type); use --instance-only (VM PASS); nothing written')
if not os.environ.get('RVT_ADD_DAMAGED_FORCE'):      # a damaged input (bad gzip member / ECC page) was silently cloned into an 'ok' output (64 flipped bytes, 3 of 3 positions); refuse before building
    import rvt_scan as _S, rvt2text as _T, rvt_entities as _E
    _o = _S.load(a.seed)[0]; _bad = {}
    for _pn in ['/'.join(e) for e in _o.listdir(streams=True)]:
        if _pn.startswith('Partitions/'):
            _n = _T.damaged_members(_o.openstream(_pn).read())
            if _n: _bad[_pn] = _n
    _ecc = _E.ecc_bad_pages(_o)
    if _bad or _ecc: sys.exit('REFUSED: input file is damaged (gzip members %s, ECC-bad pages %d); a clone of it would carry the damage; nothing written' % (_bad, len(_ecc)))
import math
for _n,_v in (('dx',a.dx),('dy',a.dy),('dz',a.dz)):
    if not math.isfinite(_v) or (abs(_v)>1e6 and not os.environ.get('RVTEDIT_ALLOW_FAR')): sys.exit('REFUSED: --%s=%r is not finite or is beyond 1e6 ft (same rule as rvtedit)'%(_n,_v))
if os.path.realpath(a.seed)==os.path.realpath(a.out): sys.exit('REFUSED: output path equals the input file; ADD writes a copy only (in-place overwrite goes through the savegate path)')
if os.path.exists(a.out) and (os.path.samefile(a.seed, a.out) or os.stat(a.out).st_nlink > 1): sys.exit('REFUSED: output {} is the input file or a hard link of some file (writing it would change the original in place); pick a fresh output path'.format(os.path.basename(a.out)))
if not os.environ.get('RVT_ADD_WORKSHARED_FORCE'):      # workshared (central/local) models carry worksets + a central link the writer does not maintain: same rule as the in-place save (save.py Workshared)
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    from rvtballet.save import worksharing_state
    _ws = worksharing_state(open(a.seed, 'rb').read())
    if not (_ws or '').startswith('Not enabled'): sys.exit('REFUSED: Worksharing state of %s is %r (not "Not enabled"): ADD would create elements without worksets / central bookkeeping. RVT_ADD_WORKSHARED_FORCE=1 for experiments' % (os.path.basename(a.seed), _ws))
if not a.force:
    sys.path.insert(0,os.path.expanduser('~/rvt-research/edit-lab')); sys.path.insert(0,os.path.expanduser('~/rvt-research'))
    import rvtedit
    _ed=rvtedit.Edit(a.seed)
    for _i,_want in ((a.src,'RvtLinkSymbol'),(a.src+1,'RvtLinkInstance')):
        if _i not in _ed.g.e.m.ids: sys.exit('REFUSED: no element with id %d in %s'%(_i,a.seed))
        _c=_ed.g.e.trace(_i)[2]['class']
        if _c!=_want: sys.exit('REFUSED: element %d is a %s, expected %s: --src must be the RvtLinkSymbol of an existing link whose instance and detail record directly follow it (ids src+1, src+2; seen in every Autodesk 2020/2024 sample and in Revit-made adds)'%(_i,_c,_want))
    if a.src+2 not in _ed.g.e.m.ids: sys.exit('REFUSED: no element with id %d (third record of the link)'%(a.src+2))
    print('link triple screen ok: symbol %d, instance %d, detail %d'%(a.src,a.src+1,a.src+2))
g=rvtgen.Gen(a.seed)
if a.src not in g.e.m.ids or a.src<=0: sys.exit('REFUSED: no element with id %d in %s'%(a.src,a.seed))
if g.nextid<=g.maxid and not a.force: raise SystemExit('refuse: ElemTable counter %d <= max element id %d (new id would collide); --force to override'%(g.counter,g.maxid))
W=g.W; S0=a.src; MEM=[1,2] if a.instance_only else [int(c) for c in a.members]; S=S0+MEM[0]
try: T=g.template(S)
except IndexError:
    T=None
    for _pn in [x for x in g.e.m.parts if x!=getattr(g,'pn',None)]:
        try: _g2=rvtgen.Gen(a.seed,part=_pn)
        except TypeError:      # edit-engine Gen (rvtgen_e) takes the partition from $PART
            os.environ['PART']=_pn; _g2=rvtgen.Gen(a.seed)
        try: T=_g2.template(S); print('source %d lives in %s: template only, building in the default partition'%(S,_pn)); break
        except IndexError: pass
if T is None: sys.exit('REFUSED: source %d has no element header in the first partition (%s); the writer only addresses the first partition of a multi-partition file. Pick a source stored there.'%(S,list(g.e.m.parts)[0]))
trip=[S0,S0+1,S0+2]
def _tmpl(sid):
    try: return g.template(sid)
    except IndexError: pass
    for _pn in [x for x in g.e.m.parts if x!=getattr(g,'pn',None)]:
        try: _g2=rvtgen.Gen(a.seed,part=_pn)
        except TypeError:
            os.environ['PART']=_pn; _g2=rvtgen.Gen(a.seed)
        try: return _g2.template(sid)
        except IndexError: pass
    sys.exit('REFUSED: no element header for %d in any partition'%sid)
et=g._et(); RW=g.RW; n_=struct.unpack_from('<I',et,2)[0]
best=max(range(n_),key=lambda k:(struct.unpack_from('<I',et,6+RW*k+12)[0],struct.unpack_from('<I',et,6+RW*k+8)[0]))
tr=struct.unpack_from('<3I',et,6+RW*best+8)
if len(_ps)>1:
    # c4x-opusadds 2026-11-25 (queue item 84): on vendor (multi-partition) 2025 a global pick NEWER than the target partition's newest creation
    # episode is the row Revit 2025 silently drops (text b72, grid b76, sheet b77; (cf,cf,cf) kept). The link tool builds in the last big partition,
    # which on every 2025 sample seen is the newest one (Snowdon HVAC 2025: /24, cf 1101 == pick), so this never fires there; refuse if it does.
    import rvt_layout_guard as _lgy
    if str(_lgy.year_of(a.seed))=='2025':
        import importlib.util as _ilu
        _sp=_ilu.spec_from_file_location('_wl_rvtgen',os.path.join(os.path.expanduser('~/rvt-research/write-lab'),'rvtgen.py')); _wg=_ilu.module_from_spec(_sp); _sp.loader.exec_module(_wg)
        _cf=_wg.Gen(a.seed,part=g.pn).best_triple(own_partition=True,by_created=True)[0]
        if tr[0]>_cf: sys.exit('REFUSED: 2025 ElemTable pick f0 %d is newer than the newest creation episode %d of %s (Revit 2025 drops such rows); nothing written'%(tr[0],_cf,g.pn))
_nid0=g.nextid; base=a.base or g.nextid; news=[base,base+1,base+2]; g.nextid=max(g.nextid,base+3)
mp=dict(zip(trip,news))
if a.instance_only:      # the type keeps its id (the new instance names the existing type); new ids = instance, detail
    news=[None,base,base+1]; g.nextid=max(_nid0,base+2); mp={S0+1:base,S0+2:base+1}
import zlib
for k,sid in enumerate(trip):
    if k not in MEM: continue
    Tk=_tmpl(sid)
    rec=bytearray(Tk['rec']); hdr=bytearray(Tk['hdr']); item=bytearray(Tk['item']); row=bytearray(Tk['row'])
    for o,n in mp.items():
        for buf in (rec,hdr,item,row): genlib.rep(buf,struct.pack(g.IDF,o),struct.pack(g.IDF,n))
    # the header's deletion list (N entries of 22 bytes after the 6-byte prefix) names the SOURCE's dependents (views, tags ...): the clone owns none; a Revit-made new link has N=0 (measured 2020 + 2024 pairs: header 193/183/175 B with N=0, the source link in HVAC 413/337/219 B with N=10/7/2)
    # hdr = id(W) + body size(4) + body (tag = g.EHT at W+4, count at W+6, entries ...); W = 8 in 2024+, 4 in 2020-2023 (c6x-opusfams: rst_basic 2020 link
    # headers: tag f804 at 8, size at 4 = len-8, count 0 at 10; the fixed 2024 offsets read tag bytes as the count and refused every 2020-2023 link)
    assert bytes(hdr[W+4:W+6])==g.EHT and struct.unpack_from('<I',hdr,W)[0]==len(hdr)-(W+4),'header layout'
    _n=struct.unpack_from('<I',hdr,W+6)[0]
    if _n:
        if W!=8: sys.exit('REFUSED: the source link header lists %d dependents; their entry size on 4-byte-id files (Revit 2020-2023) is not measured; nothing written'%_n)
        assert W+10+22*_n<=len(hdr),'header layout'
        del hdr[W+10:W+10+22*_n]; struct.pack_into('<I',hdr,W+6,0); struct.pack_into('<I',hdr,W,len(hdr)-(W+4))
    rec=g.stamp(bytes(rec))
    assert struct.unpack_from('<I',item,W+4)[0]==len(item)-(W+8),'item layout'
    struct.pack_into('<I',item,W,zlib.adler32(bytes(item[W+8:]))&0xffffffff)
    struct.pack_into('<3I',row,8,*tr)
    g.new.append((bytes(hdr),rec,bytes(item),news[k])); g.rows.append(bytes(row))
    print('cloned',sid,'->',news[k],len(rec),'B')
nid=news[1] if a.instance_only else news[0]
if not a.nolatest:
    def reg(raw):
        hit=0
        for o,n in mp.items():
            if trip.index(o) not in MEM: continue
            raw,Ls=idlist.add_to_lists(raw,o,n,W); hit+=len(Ls); print('latest lists for',o,[(l[2]) for l in Ls])
            if a.instance_only:      # c6x-opusfams: Revit 2021 twin of_li21L extends every SINGLE-entry list [src] -> [src, new] (3 for the instance, 1 for the detail; rvt_idlist skips n=1 lists as ambiguous)
                _F='<I' if W==4 else '<Q'; _p=struct.pack(_F,o); _ls=idlist.find_lists(raw,o,w=W); _occ=[]; _j=-1
                while True:
                    _j=raw.find(_p,_j+1)
                    if _j<0: break
                    if any(l[1]<=_j<l[1]+W*l[2] for l in _ls): continue
                    if _j<4 or struct.unpack_from('<I',raw,_j-4)[0]!=1: sys.exit('REFUSED: id %d occurs in Global/Latest at %d outside any id-list the writer understands (not a count-1 list); nothing written'%(o,_j))
                    _occ.append(_j)
                _b=bytearray(raw)
                for _j in sorted(_occ,reverse=True): _b[_j+W:_j+W]=struct.pack(_F,n); struct.pack_into('<I',_b,_j-4,2)
                raw=bytes(_b); hit+=len(_occ); print('single-entry lists extended for',o,len(_occ))
        if not hit: sys.exit('REFUSED: the link symbol appears in no Global/Latest id-list; nothing written')
        return raw
    g.latest_edits=[('Latest',reg)]
g.itag=T['item'][W+8:W+10]
if a.base: print('PASSIDS',news)
g.itag=T['item'][W+8:W+10]
_final = os.path.realpath(a.out); _b, _x = os.path.splitext(os.path.basename(_final)); a.out = os.path.join(os.path.dirname(os.path.abspath(_final)), '.' + _b + '.%d.part' % os.getpid() + _x)      # build beside the target, move into place only after every check passes: a refused/failed build must not destroy a previous output
if os.path.exists(_final) and not os.access(_final, os.W_OK): sys.exit('REFUSED: the output file %s exists and is read-only; it was not overwritten (clear the read-only flag or pick another name)' % os.path.basename(_final))      # c1x-rvtsave 194: a read-only previous output was silently replaced (and made writable)
import atexit; atexit.register(lambda: os.path.exists(a.out) and os.remove(a.out))
g.commit(a.out)
# fail-closed layout check (c1x-rvtadd 2026-11-08): Revit 2024 rejected two outputs whose first gzip member of the partition was split mid header region (insert did not fit LIMIT). Compare with the source.
if not os.environ.get('RVT_ADD_LAYOUT_FORCE'):
    try:
        import rvtgen as _rg
        _src = _rg.Gen(a.seed); _dst = _rg.Gen(a.out); _splits = []
        for _pn in sorted(n for n in _src.e.m.parts if n.startswith('Partitions/')):
            _o = _src.e.part(_pn).offs(); _n = _dst.e.part(_pn).offs()
            if len(_o) > 2 and len(_n) > 2 and _o[1] > 20000 and not (_n[1] - _n[0] >= _o[1] - _o[0] or _n[2] - _n[1] == _o[1] - _o[0] or (_PROFILE_B and len(_n) > 3 and (_n[1] - _n[0]) + (_n[3] - _n[2]) == _o[1] - _o[0])):      # the original first member must survive whole (grown in place or pushed back intact)
                _splits.append((_pn, _o[1], _n[:4]))
        del _src, _dst; import gc as _gc; _gc.collect()
        if _splits:
            # c6x-opusfams 2026-11-25, same rule as rvt_add_clone (c5x-opusdiag 2026-11-22): the 11-08 rejections of this layout predate the
            # frame rules and the stored-final finding; with rule-consistent frames the split layout opens clean (VM: 2024 HVAC cases33,
            # 2025 Plumbing cases32, and for THIS tool Revit 2023 rst_basic of_al2023b_fixedfinal judge1 PASS, 3 new ids present).
            # Refuse only when the output's frames disagree with the payload model beyond what the seed itself shows, or in strict mode.
            try:
                import rvt_frames_regen as _fr
                _sm = {(x[0], x[1]) for x in _fr.mismatches(a.seed)}; _mm = [x for x in _fr.mismatches(a.out) if (x[0], x[1]) not in _sm]
            except Exception as _e2: _mm = ['frame model unavailable: %s' % _e2]
            for _pn, _o1, _n4 in _splits:
                if _mm or os.environ.get('RVT_ADD_SPLIT_STRICT'):
                    os.remove(a.out); sys.exit('REFUSED: %s first member was split (%d B no longer present as one member in the first 8; new first members start %s) and %s; output removed. RVT_ADD_LAYOUT_FORCE=1 to keep it for experiments' % (_pn, _o1, _n4, ('frames disagree with the payload model: %s' % (_mm[:2],)) if _mm else 'strict mode (RVT_ADD_SPLIT_STRICT)'))
                print('layout: first member of %s split (%d B -> %s), frames consistent with the model: kept' % (_pn, _o1, _n4))
    except SystemExit: raise
    except Exception as _e: os.remove(a.out); sys.exit('REFUSED: layout check failed (%s); output removed' % _e)
try:      # the OUTPUT must itself be free of damaged gzip members / ECC-bad pages (a writer bug would otherwise ship a self-damaged file as ok)
    import rvt_scan as _S2, rvt2text as _T2, rvt_entities as _E2
    _o2 = _S2.load(a.out)[0]; _b2 = {}
    for _pn2 in ['/'.join(e) for e in _o2.listdir(streams=True)]:
        if _pn2.startswith('Partitions/'):
            _n2 = _T2.damaged_members(_o2.openstream(_pn2).read())
            if _n2: _b2[_pn2] = _n2
    _e2 = _E2.ecc_bad_pages(_o2)
    if _b2 or _e2: os.remove(a.out); sys.exit('REFUSED: the built output is damaged (gzip members %s, ECC-bad pages %d); output removed' % (_b2, len(_e2)))
except SystemExit: raise
except Exception as _x: os.remove(a.out); sys.exit('REFUSED: output integrity check failed (%s); output removed' % _x)
import rvt_parents_check as _pc; _pc.gate(a.seed, a.out)      # c3x-opusjudge 2026-11-23: header parents must exist, no duplicates (removes the build, REFUSED otherwise)
import rvt_publish as _pb
try: _pb.publish_new(a.out, _final, overwrite=os.environ.get('RVT_ADD_OVERWRITE') == '1')      # a file created at OUT during the build is never replaced (c3x-opusdiag 2026-11-29)
except _pb.OutputExists:
    os.remove(a.out); sys.exit('REFUSED: output file %s appeared while building; not overwritten (build removed)' % _final)
print('ok',_final,'new id',nid)
