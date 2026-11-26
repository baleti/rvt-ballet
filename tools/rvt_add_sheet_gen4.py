"""c2x-opusadds 2026-11-26: EXPERIMENTAL empty-sheet ADD for Revit 2020-2023 files (4-byte element ids). Replays the 5 records Revit itself
creates for ViewSheet.Create(doc, InvalidElementId) (DBViewDrafting, Viewer, Viewport, DBDrawing, SketchPlane), measured identical in kind on
Revit 2020/2022/2023 witnesses of vendor rst_basic: new rows (ep,ep,ep) (SketchPlane f2 = 0xffffffff), all in the newest element partition.
Template = a Revit-made file of the SAME base with the sheet (ids TEMPLATE_FIRST..+4). Global/Latest is patched by LATEST_RULE (see _lp).
usage: rvt_add_sheet_gen4.py BASE TEMPLATE_FILE TEMPLATE_FIRST_ID OUT. Writes OUT only (never in place). Judge in the Revit VM before any claim."""
import sys, os, struct, re
def _refuse_hook(t, v, tb):
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:160])); sys.exit(2)
sys.excepthook = _refuse_hook
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'), HERE, os.path.join(HERE, '..')]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib
from genlib2 import restamp
import rvt_sheet_latest_patch as SP
import rvt_layout_guard as LG, rvt_geometry as GEO, adiff, rvt_name_guard, rvtballet.fastquery as FQ
base, tf, first, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
LG.require_year(base, ('2020', '2021', '2022', '2023'), '4-byte sheet ADD')
LG.same_year(base, tf)
from rvtballet.save import worksharing_state
_ws = worksharing_state(open(base, 'rb').read())
if not (_ws or '').startswith('Not enabled'): raise SystemExit('REFUSED: workshared model (%r): ADD would lack worksets/central bookkeeping; nothing written' % (_ws,))
g = rvtgen.Gen(base); W = g.W; G2 = rvtgen.Gen(tf)
if W != 4 or G2.W != 4: raise SystemExit('REFUSED: element ids are %d bytes, this generator is for 4-byte (2020-2023) files; nothing written' % W)
IDF = '<I'; tids = list(range(first, first + 5))
EXPECT = ['DBViewDrafting', 'Viewer', 'Viewport', 'DBDrawing', 'SketchPlane']
got = [str(G2.template(t)['cls']) for t in tids]
if got != EXPECT: raise SystemExit('REFUSED: template ids %d..%d are %s, expected %s; nothing written' % (first, first + 4, got, EXPECT))
try: LG.check(GEO.file_geometry_index(base), GEO.file_geometry_index(tf), first, [G2.template(t)[k] for t in tids for k in ('rec', 'hdr')])
except AssertionError as e: raise SystemExit('REFUSED: %s; use a sheet made by Revit in this same file as template; nothing written' % (e.args[0][0] if e.args and isinstance(e.args[0], tuple) else e,))
T0 = G2.template(first); g.itag = T0['item'][W + 8:W + 10]
et = g._et(); RW = g.RW; n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + RW * k + 12)[0], struct.unpack_from('<I', et, 6 + RW * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + RW * best + 8)
if len(g.e.m.parts) > 1:      # multi-partition: only the creation-episode rule proven on 2025/2026 (rows f0 newer than the target partition's newest creation episode are silently dropped)
    _cf = g.best_triple(own_partition=True, by_created=True)[0]
    if eb != _cf: raise SystemExit('REFUSED: newest episode %d is not the newest creation episode %d of %s (pattern Revit drops); nothing written' % (eb, _cf, g.pn))
if os.environ.get('RVT_SHEET4_CF'): eb = g.best_triple(own_partition=True, by_created=True)[0]; print('lab: creation-episode triple', eb)      # lab single-variable switch (VM test of the pick)
ea = eb      # Revit 2020/2022/2023 witnesses: all 5 new rows carry (f1,f1,f1) of the newest row (base newest (909,1045) -> new (1045,1045,1045))
nids = [g.nextid + k for k in range(5)]; g.nextid += 5
if nids[0] <= g.maxid: raise SystemExit('REFUSED: ElemTable counter would collide with an existing id; nothing written')
m = dict(zip(tids, nids))
def remap(b):
    if all(k == v for k, v in m.items()): return bytearray(b)
    pat = re.compile(b'|'.join(re.escape(struct.pack(IDF, k)) for k in m), re.S)
    return bytearray(pat.sub(lambda x: struct.pack(IDF, m[struct.unpack(IDF, x.group(0))[0]]), bytes(b)))
# Latest rule (Revit 2020/2022/2023 witnesses on vendor rst_basic, ViewSheet.Create): two sorted u32 id lists each get the new id appended
# (the view registry, N >= 20, every member a DBView*/RbsDbView* element: += new DBViewDrafting; the sheet registry = exactly all DBDrawing
# ids: += new DBDrawing), count +1 each, and the 0x6a-tagged next-number string steps to the next unused number (S206 -> S207). Nothing else.
VIEWC = lambda c: (c.startswith('DBView') or c.startswith('RbsDbView')) and not c.startswith('DBViewType')
def _lists(raw, ix):
    dr = sorted(e for e, c in ix.items() if str(c) == 'DBDrawing'); assert dr, 'no sheets'
    pat = struct.pack('<I', len(dr)) + b''.join(struct.pack('<I', i) for i in dr); hits = []; k = raw.find(pat)
    while k >= 0: hits.append(k); k = raw.find(pat, k + 1)
    assert len(hits) == 1, ('sheet registry not unique', hits); sl = (hits[0], len(dr))
    views = {e for e, c in ix.items() if VIEWC(str(c))}; vl = set()
    drafting = {e for e, c in ix.items() if str(c) == 'DBViewDrafting'}      # the registry the new DBViewDrafting joins holds every drafting view (8/8 on rst_basic 2020/2022/2023; the other sorted view list (26) holds none)
    for v in sorted(drafting)[:1]:
        vb = struct.pack('<I', v); k = raw.find(vb)
        while k >= 0:
            for j in range(0, 4 * 400, 4):      # walk back to a count that covers this entry
                o = k - 4 - j
                if o < 0: break
                N = struct.unpack_from('<I', raw, o)[0]
                if 20 <= N <= 5000 and j // 4 < N and o + 4 + 4 * N <= len(raw):
                    ids = struct.unpack_from('<%dI' % N, raw, o + 4)
                    if all(i in views for i in ids) and list(ids) == sorted(set(ids)) and drafting <= set(ids): vl.add((o, N))
            k = raw.find(vb, k + 1)
    assert len(vl) == 1, ('view registry not unique', sorted(vl)[:5]); return vl.pop(), sl
def latest4(raw, ix, new_view, new_sheet, used):
    (vo, vn), (so, sn) = _lists(raw, ix); assert vo != so
    for (off, N), nid in (((vo, vn), new_view), ((so, sn), new_sheet)): assert struct.unpack_from('<I', raw, off + 4 + 4 * (N - 1))[0] < nid, 'new id must exceed registry tail'
    pos, cur = SP.counter2(raw); nb = bytearray(raw); nb[pos + 4:pos + 12] = SP.next_number(cur, used).encode('utf-16-le')
    for (off, N), nid in sorted([((vo, vn), new_view), ((so, sn), new_sheet)], reverse=True):
        end = off + 4 + 4 * N; nb[end:end] = struct.pack('<I', nid); struct.pack_into('<I', nb, off, N + 1)
    return bytes(nb)
_used = {x['number'] for x in FQ.sheets(base)}
_ix = GEO.file_geometry_index(base)
_tnum = SP.counter2(adiff.graw(tf, 'Global/Latest'))[1]      # the template sheet's own number = the template file's counter after Revit's add
_newn = SP.next_number(SP.counter2(adiff.graw(base, 'Global/Latest'))[1], _used)
rvt_name_guard.require_free(base, 'sheets', _newn)
def _lp(raw):
    try: return latest4(raw, _ix, nids[0], nids[3], _used)
    except AssertionError as e: raise SystemExit('REFUSED: Global/Latest sheet registries match no known 4-byte grammar (%s); nothing written' % (e,))
for t, nn in m.items():
    T = G2.template(t)
    rec = remap(T['rec']); hdr = remap(T['hdr']); item = remap(T['item'])
    if t == first and _tnum != _newn:
        c = bytes(rec).count(_tnum.encode('utf-16-le'))
        if c != 1: raise SystemExit('REFUSED: template sheet number %r occurs %d times in its record; nothing written' % (_tnum, c))
        rec = bytearray(bytes(rec).replace(_tnum.encode('utf-16-le'), _newn.encode('utf-16-le')))
    rec = g.stamp(bytes(rec)); item = restamp(bytes(item), W)      # no setphase: the template is Revit's own record in this same base
    row = remap(T['row'])
    tr = struct.unpack_from('<3I', row, 8); struct.pack_into('<3I', row, 8, ea, ea, ea if tr[2] != 0xffffffff else 0xffffffff)
    g.new.append((bytes(hdr), bytes(rec), bytes(item), nn)); g.rows.append(bytes(row))
g.latest_edits = [('Latest', _lp)]; g.edits = []
print('records staged', nids, 'triple', (ea, ea, ea))
LG.atomic_commit(g, out, base); print('wrote', out)
