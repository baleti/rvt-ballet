"""fam_rebase.py WITNESS_BASE WITNESS_AFTER TARGET OUT : transplant a Revit-made LOAD FAMILY (purely additive) from one 2024 base onto another base (research, c6x-opusfams).
New element records are cloned from WITNESS_AFTER (ids remapped into TARGET's free range), ElemTable rows get TARGET's newest episode triple,
Global/Latest and Global/ContentDocuments get the witness hunks re-anchored on TARGET (rebase.py), with ids remapped and the witness increment stamp
replaced by TARGET's. DocumentIncrementTable/History untouched (2024 add rule)."""
import sys, os, struct
sys.argv = [sys.argv[0], sys.argv[3]] + sys.argv[1:]      # the add_link env head inspects argv[1] (target) for partition count
import sys,struct,os,argparse; sys.path.insert(0,os.path.expanduser('~/rvt-research/write-lab')); sys.path.insert(0,os.path.expanduser('~/src/rvt-ballet/tools'))
def _refuse_hook(t, v, tb):      # any unexpected failure (truncated / unreadable / non-RVT input) is a plain refusal, never a traceback; the build goes to a .part file so nothing is left behind
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:120])); sys.exit(2)
sys.excepthook = _refuse_hook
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
import genlib, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.expanduser('~/rvt-research'))
import rebase as R, rvtfmt, cfb as C2
_, TGT, WB, WA, TGT2, OUT = sys.argv[:6]
def gstream(f, n): return rvtfmt.inflate_stream(C2.CFB(open(f, 'rb').read()).streams()[n].data)[1]
def _gen(f):
    ps = sorted((n for n in C2.CFB(open(f, 'rb').read()).streams() if n.startswith('Partitions/')), key=lambda n: int(n.split('/')[1]))
    _st = C2.CFB(open(f, 'rb').read()).streams(); _bg = [n for n in ps if len(_st[n].data) > 20000]      # c6x-opusfams 2026-11-25: last BIG partition (rvt_add_link rule): vendor rst 2023 ends with an empty 291-byte Partitions/57 stub that owns no rows (adds there are dropped, rule 3)
    os.environ['PART'] = (_bg or ps)[-1]; return rvtgen.Gen(f)
gb = _gen(WB); ga = _gen(WA); g = _gen(TGT)
new = sorted(set(ga.e.m.ids) - set(gb.e.m.ids)); gone = set(gb.e.m.ids) - set(ga.e.m.ids)
assert not gone, 'witness is not purely additive'
lo, hi = gb.nextid, ga.nextid - 1; delta = g.nextid - gb.nextid
print('witness new records', len(new), 'id block', lo, hi, 'target nextid', g.nextid, 'delta', delta)
assert g.nextid > g.maxid
W = g.W; RW = g.RW
et = g._et(); n_ = struct.unpack_from('<I', et, 2)[0]
best = max(range(n_), key=lambda k: (struct.unpack_from('<I', et, 6 + RW * k + 12)[0], struct.unpack_from('<I', et, 6 + RW * k + 8)[0]))
tr = struct.unpack_from('<3I', et, 6 + RW * best + 8)
eta = ga._et(); na = struct.unpack_from('<I', eta, 2)[0]
wstamp = max(struct.unpack_from('<I', eta, 6 + RW * k + 8)[0] for k in range(na))      # the witness's new-element increment (1099 in fl2)
print('target triple', tr, 'witness stamp', wstamp)
def rm(b):
    b, n = R.remap_ids(bytes(b), lo, hi, delta, W); return bytearray(b)
for sid in new:
    T = ga.template(sid)
    rec = rm(T['rec']); hdr = rm(T['hdr']); item = rm(T['item']); row = rm(T['row'])
    rec = g.stamp(bytes(rec))
    assert struct.unpack_from('<I', item, W + 4)[0] == len(item) - (W + 8), 'item layout'
    struct.pack_into('<I', item, W, zlib.adler32(bytes(item[W + 8:])) & 0xffffffff)
    struct.pack_into('<3I', row, 8, *tr)
    g.new.append((bytes(hdr), rec, bytes(item), sid + delta)); g.rows.append(bytes(row))
g.nextid = g.nextid + (hi - lo + 1)
def u32swap(b, old, new):      # the witness increment stamp inside copied ContentDocuments rows (u32, row form (0,E,0,S,S,-1,E,0,P,0))
    b = bytearray(b); n = 0
    for k in range(0, len(b) - 39, 4): pass
    pat_old = struct.pack('<2I', old, old); pat_new = struct.pack('<2I', new, new); i = 0
    while True:
        i = b.find(pat_old, i)
        if i < 0: break
        b[i:i + 8] = pat_new; n += 1; i += 8
    return bytes(b), n
for nm in ('Global/Latest', 'Global/ContentDocuments'):
    a = gstream(WB, nm); b = gstream(WA, nm); hk = R.hunks(a, b, idrange=(lo, hi, W))
    if nm == 'Global/ContentDocuments': hk = [(i1, i2, u32swap(ins, wstamp, tr[0])[0], pre, post) for (i1, i2, ins, pre, post) in hk]
    def fn(raw, hk=hk, nm=nm, a=a):
        out, rep = R.apply(raw, hk, lo, hi, delta, W, a=a)
        bad = [r for r in rep if r[0] not in ('ok', 'exact', 'merged3')]
        if out is not None:      # c6x-opusfams 2026-11-25: no WITNESS-block id may survive un-remapped (cad25t Latest carried 1544406/07)
            _F = '<Q' if W == 8 else '<I'; _left = [k for k in range(len(out) - W + 1) if lo <= struct.unpack_from(_F, out, k)[0] <= hi and not (lo + delta <= struct.unpack_from(_F, out, k)[0] <= hi + delta)] if delta else []
            if _left: raise SystemExit('REFUSED: %s keeps %d witness ids un-remapped (first at %d); nothing written' % (nm, len(_left), _left[0]))
        if out is None or bad: raise SystemExit('REFUSED: %s hunks do not anchor on the target: %s' % (nm, bad[:3]))
        print(nm, 'hunks', len(rep), len(raw), '->', len(out)); return out
    if nm == 'Global/Latest': g.latest_edits = [('Latest', fn)]
    else: g.e.global_edit(nm, fn)
g.itag = ga.template(new[0])['item'][W + 8:W + 10]
g.commit(OUT); print('ok', OUT, 'new ids', new[0] + delta, '..', hi + delta)
def _carry():
    # c6x-opusfams 2026-12-03 (OPUS-FAMS 42): a NESTED family load also rewrites the HOST Family (absorbed index, id/index pairs, header). Carry every existing
    # element whose record or header Revit changed in the witness, only when the target's bytes equal the witness base's. Records go through
    # tools/rvt_transplant.py (wledit re-splits members), headers through segedit (same length trailer rule). delta must be 0 (raw Revit bytes).
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..')); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    from rvtballet import segedit as SE
    import rvt_transplant
    sb, sa, so = SE.Session(WB), SE.Session(WA), SE.Session(OUT)
    def _rh(s, e): t = s.template(e); return t['rec'], t['hdr']
    recs, hdrs = [], []
    for e in sorted(set(gb.e.m.ids) & set(ga.e.m.ids)):
        try: rb_, hb_ = _rh(sb, e); ra_, ha_ = _rh(sa, e)
        except SE.Refused: continue
        if (rb_[4:], hb_) == (ra_[4:], ha_): continue      # bytes 0-3 are the chain link (depends on the previous record's length)
        rt_, ht_ = _rh(so, e)
        if (rt_[4:], ht_) != (rb_[4:], hb_): raise SystemExit('REFUSED: changed element %d differs between target and witness base; nothing written' % e)
        if ra_[4:] != rb_[4:]: recs.append(e)
        if ha_ != hb_: hdrs.append((e, ha_))
    if (recs or hdrs) and delta: raise SystemExit('REFUSED: carrying changed elements needs the witness id block unchanged (delta %d); not measured' % delta)
    if recs:
        tmp = OUT + '.carry1'
        if os.path.exists(tmp): os.remove(tmp)
        rvt_transplant.main(OUT, WA, tmp, recs); os.replace(tmp, OUT)
    if hdrs:
        so = SE.Session(OUT); Wd = so.ctx.W
        for e, ha_ in hdrs:
            tt = so.template(e); hk = tt['_hk']; Lh = struct.unpack_from('<I', tt['hdr'], Wd)[0]; La = struct.unpack_from('<I', ha_, Wd)[0]
            if so.J.get(hk + len(tt['hdr']), 4) != struct.pack('<I', Lh) or len(ha_) != Wd + 4 + La: raise SystemExit('REFUSED: header %d layout not as measured' % e)
            so._replace(hk, len(tt['hdr']) + 4, ha_ + struct.pack('<I', La), 'carried header %d' % e)
        tmp = OUT + '.carry2'
        if os.path.exists(tmp): os.remove(tmp)
        info = so.write(tmp, mode='auto'); os.replace(tmp, OUT); print('header layout', info.get('mode'))
    print('carried changed elements: records', recs, 'headers', [e for e, _ in hdrs])
if os.environ.get('FAMREBASE_CARRY_CHANGED') == '1':
    try: _carry()
    except BaseException:
        for _f in (OUT, OUT + '.carry1', OUT + '.carry2'):
            if os.path.exists(_f): os.remove(_f)
        raise
