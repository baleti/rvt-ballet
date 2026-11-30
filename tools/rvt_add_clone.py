"""rvt-ballet ADD (clone-and-patch): clone an existing FamilyInstance (--src) in a project, new id, moved by dx,dy,dz; Latest id-lists containing src get the new id.
Text notes etc: pass --nolatest."""
import sys,struct,os,argparse; sys.path.insert(0,'~/rvt-research/write-lab'); sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
def _refuse_hook(t, v, tb):      # any unexpected failure (truncated / unreadable / non-RVT input) is a plain refusal, never a traceback; the build goes to a .part file so nothing is left behind
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:120])); sys.exit(2)
sys.excepthook = _refuse_hook
os.environ['RVT_GEOM']='1'
import cfb as _cfb
_ps=sorted((n for n in _cfb.CFB(open(sys.argv[1],'rb').read()).streams() if n.startswith('Partitions/')),key=lambda n:int(n.split('/')[1])) if len(sys.argv)>1 and os.path.exists(sys.argv[1]) else []
if len(_ps)<=1 and os.environ.get('RVT_ADD_EDITENGINE') and any(os.environ.get(_k)=='1' for _k in ('HDR_SKIP','REC_SKIP','ITEM_SKIP')) and not os.environ.get('RVT_ADD_EDITENGINE_FORCE'):
    sys.exit('REFUSED: the edit engine on a single-partition project produced a file Revit 2024 rejects (CorruptModelException, HVAC 2024 2026-11-08); the default write-lab engine is the one with a Revit PASS. RVT_ADD_EDITENGINE_FORCE=1 overrides for experiments only')
_PROFILE_B = os.environ.get('RVT_ADD_PROFILE', 'B') == 'B' and (len(_ps) <= 1 or os.environ.get('RVT_ADD_PROFILE_B_MULTI')) and not os.environ.get('RVT_ADD_EDITENGINE')      # default for single-partition since 2026-11-09: the former write-lab default (a1/DEF) is rejected by Revit 2024 (x2); RVT_ADD_PROFILE=A keeps it for experiments      # opt-in (c1x-rvtadd 2026-11-09): the only HVAC 2024 FI ADD layout Revit opened (bis/B_nomerge, x2): edit engine, header cut in at 259, insert NOT merged; readback of the new element still pending, so not the default
if _PROFILE_B:
    os.environ['RVT_ADD_EDITENGINE'] = '1'; os.environ['RVT_ADD_EDITENGINE_FORCE'] = '1'
    for _k in ('HDR_SKIP', 'REC_SKIP', 'ITEM_SKIP'): os.environ[_k] = '1'
    os.environ['INS_MERGE'] = '0'
if (len(_ps)>1 and not _PROFILE_B) or os.environ.get('RVT_ADD_EDITENGINE'):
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
ap.add_argument('--dx',type=float,default=3.0); ap.add_argument('--dy',type=float,default=4.0); ap.add_argument('--dz',type=float,default=0.0); ap.add_argument('--count',type=int,default=1); ap.add_argument('--nolatest',action='store_true'); ap.add_argument('--force',action='store_true',help='skip the dependents screen (instances that own children corrupt the model when copied)')
a=ap.parse_args()
if a.force and not os.environ.get('RVT_ADD_FORCE_UNSAFE'): sys.exit('REFUSED: --force switches off the dependents and counter guards (the copy can corrupt the model); it also needs RVT_ADD_FORCE_UNSAFE=1 and is for experiments on throwaway copies only; nothing written')
if not os.environ.get('RVT_ADD_DAMAGED_FORCE'):      # a damaged input (bad gzip member / ECC page) was silently cloned into an 'ok' output (64 flipped bytes, 3 of 3 positions); refuse before building
    import rvt_scan as _S, rvt2text as _T, rvt_entities as _E
    _o = _S.load(a.seed)[0]; _bad = {}
    for _pn in ['/'.join(e) for e in _o.listdir(streams=True)]:
        if _pn.startswith('Partitions/'):
            _n = _T.damaged_members(_o.openstream(_pn).read())
            if _n: _bad[_pn] = _n
    _ecc = _E.ecc_bad_pages(_o)
    if _bad or _ecc: sys.exit('REFUSED: input file is damaged (gzip members %s, ECC-bad pages %d); a clone of it would carry the damage; nothing written' % (_bad, len(_ecc)))
if not os.environ.get('RVT_ADD_YEAR_FORCE'):      # Revit VM 2026-11: 2025 HVAC FI ADD output was rejected (CorruptModelException, CArchiveException 105) although every offline check passed; no 2025+ ADD has a Revit PASS, so refuse until one does
    import re as _re2
    try: _fy = int(_re2.search(r'(20[12]\d)', bytes(_cfb.CFB(open(a.seed, 'rb').read()).streams()['BasicFileInfo'].data).decode('utf-16le', 'ignore')).group(1))
    except Exception: sys.exit('REFUSED: cannot read the Revit version of the file (BasicFileInfo); nothing written')
    if _fy >= 2025: sys.exit('REFUSED: ADD on Revit %d files has no Revit-open PASS (the 2025 HVAC build failed to open); nothing written (RVT_ADD_YEAR_FORCE=1 for experiments only)' % _fy)
if not os.environ.get('RVT_ADD_MULTIPART_FORCE'):      # Revit VM 2026-11-15: 2023 Arch_Link_Model (Partitions/9 14 MB + Partitions/10 323 KB) column clone = CorruptModelException (CArchiveException 105), tree clone = opens but element silently dropped; the only multi-partition PASSes (rst_basic 2023, chain) have an EMPTY second partition. More than one non-empty partition is refused.
    _st = _cfb.CFB(open(a.seed, 'rb').read()).streams()
    _ne = [n for n in _st if n.startswith('Partitions/') and len(_st[n].data) > 1000]
    _MP_LAST = sorted(_ne, key=lambda n: int(n.split('/')[1]))[-1] if len(_ne) > 1 else None      # c1x-rvtadd 2026-11-15: 2-partition PASS = 2025 HVAC pb25 (built in the LAST partition); both FAILs = 2023 Arch_Link_Model built in the non-last partition. Rule: more than one non-empty partition is allowed only when the build partition is the last non-empty one (checked after the source is located).
    if False and len(_ne) > 1: sys.exit('REFUSED: %d non-empty Partitions streams (%s): ADD on such files failed in Revit (CorruptModelException on 2023 Arch_Link_Model); nothing written (RVT_ADD_MULTIPART_FORCE=1 for experiments only)' % (len(_ne), ', '.join(sorted(_ne))))
import math
if not 1 <= a.count <= 50: sys.exit('REFUSED: --count %d out of range 1..50 (more clones per build are untested in Revit); nothing written' % a.count)
for _n,_v in (('dx',a.dx),('dy',a.dy),('dz',a.dz)):
    if not math.isfinite(_v) or (abs(_v)>1e6 and not os.environ.get('RVTEDIT_ALLOW_FAR')): sys.exit('REFUSED: --%s=%r is not finite or is beyond 1e6 ft (same rule as rvtedit)'%(_n,_v))
if not os.access(os.path.dirname(os.path.abspath(a.out)) or '.', os.W_OK | os.X_OK): sys.exit('REFUSED: output directory %s does not exist or is not writable; nothing written' % os.path.dirname(os.path.abspath(a.out)))
if os.path.realpath(a.seed)==os.path.realpath(a.out): sys.exit('REFUSED: output path equals the input file; ADD writes a copy only (in-place overwrite goes through the savegate path)')
if os.path.isdir(a.out): sys.exit('REFUSED: output %s is a directory; give a file path; nothing written' % a.out)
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
    if a.src<=0 or a.src not in _ed.g.e.m.ids: sys.exit('REFUSED: no element with id %d in %s'%(a.src,a.seed))
    _deps=_ed.dependents(a.src)
    # classes with Revit evidence (HVAC 2024: source 1365188 owns 4 RbsHvacSystem + 2 IndependentTag, its clone opened clean, +1 equipment): tolerated; anything else refuses
    _OK=('RbsHvacSystem','IndependentTag'); _bad=[(d,_ed.g.e.trace(d)[2]['class']) for d in _deps]; _bad=[x for x in _bad if x[1] not in _OK]
    if _bad: sys.exit('REFUSED: source %d owns dependent element(s) %s (header deletion lists name it); copying it corrupts the model. Pick a childless source or --force.'%(a.src,_bad[:6]))
    _c=_ed.g.e.trace(a.src)[2]['class']
    if _c != 'FamilyInstance': sys.exit('REFUSED: source %d is a %s; this tool moves FamilyInstance origins only (a %s copy would sit on the original and skip owner-view/host lists). Text notes: rvtedit.py tn:X:Y:TEXT; other classes need their own op.' % (a.src, _c, _c))
    _tr=_ed.g.e.trace(a.src)
    if not os.environ.get('RVT_ADD_CURTAIN_FORCE') and any(l[1].startswith('CurtainCellFamRef.') for l in _tr[3]):      # curtain-wall panel/door: clone of a curtain cell element is UNPROVEN: rme_basic 2023 clone of 573615 failed to open (InternalException, batch6), a clone of 573637 (same family, other host) opened clean; refused until the cause is known
        sys.exit('REFUSED: source %d is a curtain-grid cell element (CurtainCellFamRef); a copy of one failed to open in Revit in at least one case (another opened clean); pick a free-standing instance; nothing written' % a.src)
    print('dependents screen: none')
def _seedsig(): _st = os.stat(a.seed); return (_st.st_ino, _st.st_size, _st.st_mtime_ns)
_seed0 = _seedsig()      # c1x-rvtadd 228: the seed is read ~6 times during a build; a seed rewritten meanwhile (Revit save, sync) would give an output built from two versions
g=rvtgen.Gen(a.seed)
if a.src not in g.e.m.ids or a.src<=0: sys.exit('REFUSED: no element with id %d in %s'%(a.src,a.seed))
if g.nextid<=g.maxid and not a.force: raise SystemExit('refuse: ElemTable counter %d <= max element id %d (new id would collide); --force to override'%(g.counter,g.maxid))
if not os.environ.get('RVT_ADD_CHAIN_FORCE'):      # Revit VM 2026-11-16 (batch12/13): a 2nd ADD on top of an ADD output opens clean but Revit silently drops the EARLIER added element (3 chained adds on rst_basic 2023: only the last survives). Our ADD output has a tiny first Partitions member (155/217 B per add) where Revit-written and delete outputs have ~130 kB members; refuse such an input
    _cg = rvtgen.Gen(a.seed)      # separate Gen: probing offs() on the build's own Gen changed the 2025 layout (sha d4d1c169 -> a169fb58)
    for _pn in sorted(n for n in _cg.e.m.parts if n.startswith('Partitions/')):
        _o = _cg.e.part(_pn).offs(); _d = [_o[i + 1] - _o[i] for i in range(len(_o) - 1)]
        if len(_d) > 3 and _d[0] < 5000 and sorted(_d)[len(_d) // 2] > 50000:
            sys.exit('REFUSED: %s of the input starts with a tiny member (%d B, others ~%d B): the file already carries an element added by this tool, and a second ADD on top makes Revit silently drop the earlier added element (VM 2026-11-16). Open and save it in Revit first, or add all elements in one build; nothing written (RVT_ADD_CHAIN_FORCE=1 for experiments)' % (_pn, _d[0], sorted(_d)[len(_d) // 2]))
W=g.W; S=a.src
try: T=g.template(S)
except IndexError:
    T=None
    for _pn in [x for x in g.e.m.parts if x!=getattr(g,'pn',None)]:
        try: _g2=rvtgen.Gen(a.seed,part=_pn)
        except TypeError:      # edit-engine Gen (rvtgen_e) takes the partition from $PART
            os.environ['PART']=_pn; _g2=rvtgen.Gen(a.seed)
        try: T=_g2.template(S); g=_g2; print('source %d lives in %s: building there'%(S,_pn)); break
        except IndexError: pass
if T is None: sys.exit('REFUSED: source %d has no element header in the first partition (%s); the writer only addresses the first partition of a multi-partition file. Pick a source stored there.'%(S,list(g.e.m.parts)[0]))
idS=struct.pack(g.IDF,S)
if not os.environ.get('RVT_ADD_MULTIPART_FORCE') and _MP_LAST and getattr(g,'pn',None) != _MP_LAST:
    sys.exit('REFUSED: %d non-empty Partitions streams and source %d lives in %s, not in the last one (%s): ADD there failed in Revit (CorruptModelException on 2023 Arch_Link_Model, element dropped for a tree); non-empty Partitions streams: %s; nothing written (RVT_ADD_MULTIPART_FORCE=1 for experiments only)' % (len(_ne), S, getattr(g,'pn',None), _MP_LAST, ', '.join(sorted(_ne))))
L={n:(o,e) for n,o,e,_ in T['log']}
et=g._et(); RW=g.RW; n_=struct.unpack_from('<I',et,2)[0]
best=max(range(n_),key=lambda k:(struct.unpack_from('<I',et,6+RW*k+12)[0],struct.unpack_from('<I',et,6+RW*k+8)[0]))
_pn_b=getattr(g,'pn',None)
if _pn_b:      # c1x-rvtadd 2026-11-15: the global max row can belong to ANOTHER partition (arch23: /10 rows 878 vs /9 rows <=876); take the max row whose element lives in the partition we build in. Identical to the old rule when the other partitions are empty.
    for k in sorted(range(n_),key=lambda k:(struct.unpack_from('<I',et,6+RW*k+12)[0],struct.unpack_from('<I',et,6+RW*k+8)[0]),reverse=True):
        try: _p=g.e.trace(struct.unpack_from('<I',et,6+RW*k)[0])[0]
        except Exception: continue
        if _p==_pn_b: best=k; break
tr=struct.unpack_from('<3I',et,6+RW*best+8)
if os.environ.get('RVT_ADD_TRIPLE_FROM_SRC'):      # experiment (c1x-rvtadd 2026-11-15): on a 2-partition file the global max row triple belongs to the OTHER partition (arch23: /9 rows <=876, /10 rows 878, best=878) while the clone is built in the source's partition; use the source's own row triple instead
    _sk=[k for k in range(n_) if struct.unpack_from('<I',et,6+RW*k)[0]==S]
    if _sk: tr=struct.unpack_from('<3I',et,6+RW*_sk[0]+8); print('row triple from source:',tr)
g.latest_edits=[]      # old code replaced whatever the generator held; keep that for count=1 (byte-identical)
for _k in range(a.count):      # --count N: N clones in ONE build (ids ascending, offsets dx*(k+1))
    nid=g.nextid; g.nextid+=1; idN=struct.pack(g.IDF,nid)
    _new_ids=globals().setdefault('_new_ids',[]); _new_ids.append(nid)
    rec=bytearray(T['rec']); print('src id occurrences in rec',rec.count(idS)); genlib.rep(rec,idS,idN)
    nmv=0
    for n,o,e,v in T['log']:
        if n in ('FamilyInstance.m_instOrigin','Trf.m_or'):
            x,y,z=struct.unpack_from('<3d',rec,o); struct.pack_into('<3d',rec,o,x+a.dx*(_k+1),y+a.dy*(_k+1),z+a.dz*(_k+1)); nmv+=1
    print('moved fields',nmv)
    rec=g.stamp(bytes(rec))
    _hdr0,_item0=T['hdr'],T['item']
    if os.environ.get('RVT_ADD_CLONE_SHIFT_OUTLINE','1')=='1' and (a.dx,a.dy,a.dz)!=(0.0,0.0,0.0):
        # c3x-opusjudge 2026-11-28 (VM, strict ADD twin f8d9848): the header Outline.m_minmax and the zone item's cached box/origin kept the TEMPLATE's
        # coordinates while only the record moved: 2020+2022 door clones of 975217 opened clean with the right Location, but Revit's bbox stayed 3 ft
        # back (5.18 vs 8.18 in Revit's own CopyElement). Shift hdr+item (and re-key the item) with the move op's Revit-learnt rule (rvtedit._shifted).
        sys.path.insert(0,os.path.expanduser('~/rvt-research/edit-lab'))
        import rvtedit as _rvE
        class _Sh: pass
        _sh=_Sh(); _sh.g=g; _sh._wall_host_dir=lambda T_: _rvE.Edit._wall_host_dir(_sh,T_)
        try: _hdr0,_r_unused,_item0,_cnt=_rvE.Edit._shifted(_sh,T,a.dx*(_k+1),a.dy*(_k+1),a.dz*(_k+1))
        except NotImplementedError as _x: sys.exit('REFUSED: the clone cannot be placed (%s); nothing written' % _x)
        print('outline shifted (hdr,rec,item)',_cnt)
    hdr=bytearray(_hdr0); genlib.rep(hdr,idS,idN)
    item=bytearray(_item0); genlib.rep(item,idS,idN)
    import zlib
    assert struct.unpack_from('<I',item,W+4)[0]==len(item)-(W+8),'item layout'
    struct.pack_into('<I',item,W,zlib.adler32(bytes(item[W+8:]))&0xffffffff)
    row=bytearray(T['row']); genlib.rep(row,idS,idN); struct.pack_into('<3I',row,8,*tr)
    g.new.append((bytes(hdr),rec,bytes(item),nid)); g.rows.append(bytes(row))
    if not a.nolatest:
        def reg(raw, nid=nid):
            out,Ls=idlist.add_to_lists(raw,S,nid,W); print('latest lists',[(l[2]) for l in Ls]);
            if not Ls: sys.exit('REFUSED: source %d appears in no Global/Latest id-list of this project (nothing to register the clone in); pick another source; nothing written' % S)
            return out
        g.latest_edits=list(getattr(g,'latest_edits',[]))+[('Latest',reg)]
g.itag=T['item'][W+8:W+10]
_final = os.path.realpath(a.out); _b, _x = os.path.splitext(os.path.basename(_final)); a.out = os.path.join(os.path.dirname(os.path.abspath(_final)), '.' + _b + '.%d.part' % os.getpid() + _x)      # build beside the target, move into place only after every check passes: a refused/failed build must not destroy a previous output
if os.path.exists(_final) and os.environ.get('RVT_ADD_OVERWRITE') != '1': sys.exit('REFUSED: output file %s already exists; not overwritten (delete it first or set RVT_ADD_OVERWRITE=1)' % _final)
if os.path.exists(_final) and not os.access(_final, os.W_OK): sys.exit('REFUSED: the output file %s exists and is read-only; it was not overwritten (clear the read-only flag or pick another name)' % os.path.basename(_final))      # c1x-rvtsave 194: a read-only previous output was silently replaced (and made writable)
import atexit; atexit.register(lambda: os.path.exists(a.out) and os.remove(a.out))
import signal as _sg
for _s in (_sg.SIGTERM, _sg.SIGINT, _sg.SIGHUP): _sg.signal(_s, lambda n, f: sys.exit(128 + n))      # SIGTERM/INT/HUP: run atexit so the hidden .part file is removed (SIGKILL cannot be caught; the final path is still never written)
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
        del _src, _dst; import gc as _gc; _gc.collect()      # free both models before the frame model loads the files (2026 Electrical peaked at 2.9 GB otherwise)
        if _splits:
            # c5x-opusdiag 2026-11-22: the 2026-11-08 rejections of this layout predate the frame rules (piece codes, X1/X2); with every
            # frame emitted by rule the same layout opens clean (VM: 2025 Plumbing cases32, 2024 HVAC guard case cases33). Refuse only
            # when the output's frames disagree with the payload-derived model beyond what the seed itself shows.
            try:
                import rvt_frames_regen as _fr
                _sm = {(x[0], x[1]) for x in _fr.mismatches(a.seed)}; _mm = [x for x in _fr.mismatches(a.out) if (x[0], x[1]) not in _sm]
            except Exception as _e2: _mm = ['frame model unavailable: %s' % _e2]
            for _pn, _o1, _n4 in _splits:
                if _mm or os.environ.get('RVT_ADD_SPLIT_STRICT'):
                    os.remove(a.out); sys.exit('REFUSED: %s first member was split (%d B no longer present as one member in the first 8; new first members start %s) and %s; output removed. RVT_ADD_LAYOUT_FORCE=1 to keep it for experiments' % (_pn, _o1, _n4, ('frames disagree with the payload model: %s' % (_mm[:2],)) if _mm else 'RVT_ADD_SPLIT_STRICT is set'))
                print('layout: first member of %s split (%d B -> %s), frames consistent with the model: kept' % (_pn, _o1, _n4))
    except SystemExit: raise
    except Exception as _e: os.remove(a.out); sys.exit('REFUSED: layout check failed (%s); output removed' % _e)
import rvt_parents_check as _pc      # c3x-opusjudge 2026-11-23: new element header parents must exist and be sorted (Site 2026: dangling/unsorted parents = Revit silently drops the element); 0 false refusals on 16 VM-PASS outputs 2020-2026
_pc.gate(a.seed, a.out)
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
if os.environ.get('RVT_ADD_OUTLINE_GATE','1')=='1':      # c3x-opusjudge 2026-11-28: every new FamilyInstance's cached header outline must contain its own origin (a clone that kept the template's box opened clean in Revit 2020/2022 with the right Location but a bbox at the template: VM strict ADD twin)
    try:
        import rvt_fi_outline as _fo
        _bad=_fo.check(a.out,_new_ids)      # header outline AND zone item box pairs (gen3 shape: header right, item stale; VM 2026-11-28)
    except Exception as _x3: os.remove(a.out); sys.exit('REFUSED: outline check failed (%s); output removed' % _x3)
    if _bad: os.remove(a.out); sys.exit('REFUSED: new element(s) carry a cached outline that does not contain their origin %s (stale template box: Revit would show the geometry at the template); output removed' % _bad[:3])
if _seedsig() != _seed0: sys.exit('REFUSED: the input file changed while the ADD was being built (inode/size/mtime differ); output removed, nothing written. Retry on a stable copy.')
import rvt_publish as _pb      # c3x-opusdiag 11-28: the exists check above ran before the build; never replace a file created meanwhile
try: _pb.publish_new(a.out, _final, overwrite=os.environ.get('RVT_ADD_OVERWRITE') == '1')
except _pb.OutputExists: sys.exit('REFUSED: output file %s appeared while building; not overwritten' % _final)
print('ok',_final,'new id',nid)
