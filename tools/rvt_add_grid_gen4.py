"""EXPERIMENTAL Grid ADD for Revit 2020-2023 files (4-byte element ids): clone of an existing straight Grid record, renamed and moved
sideways (perpendicular to its line, in its plane), ElemTable row with the newest-episode triple, Global/Latest registered by rule
(tools/rvt_level_latest_patch.py patch_grid, set_width(4); byte-identical to Revit 2023's own grid add on the rst_basic witness).
Revit's own 2023 grid record differs from an existing grid only in id, name, Plane.m_origin/m_xVec and the plane-local envelope,
so a parallel copy changes only the id, the name and the plane origin.
usage: rvt_add_grid_gen4.py BASE OUT TEMPLATE_GRID_ID NEW_NAME OFFSET_FT. NEW_NAME must be the successor of the file's grid name counter.
Writes OUT only (never in place). Judge in the Revit VM before any claim."""
import sys, os, struct, zlib, math
def _refuse_hook(t, v, tb):
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:160])); sys.exit(2)
sys.excepthook = _refuse_hook
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'), HERE, os.path.join(HERE, '..')]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, rvt_geometry as GE, rvt_level_latest_patch as P, rvt_layout_guard as LG, rvt_name_guard, rvtballet.fastquery as FQ
base, out, tid, name, off = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4], float(sys.argv[5])
LG.require_year(base, ('2020', '2021', '2022', '2023'), '4-byte grid ADD')
if not (math.isfinite(off) and 0 < abs(off) <= 1000): raise SystemExit('REFUSED: offset must be finite, non-zero and at most 1000 ft; nothing written')
rvt_name_guard.require_free(base, 'grids', name)
from rvtballet.save import worksharing_state
_ws = worksharing_state(open(base, 'rb').read())
if not (_ws or '').startswith('Not enabled'): raise SystemExit('REFUSED: workshared model (%r); nothing written' % (_ws,))
Q = FQ.levels_grids(base); lv = sorted(x['id'] for x in Q['levels'])
gr = sorted(e for e, v in GE.file_geometry_index(base).items() if str(v) == 'Grid')
if tid not in gr: raise SystemExit('REFUSED: %d is not a Grid of this file; nothing written' % tid)
g = rvtgen.Gen(base); W = g.W
if W != 4: raise SystemExit('REFUSED: element ids are %d bytes, this generator is for 4-byte (2020-2023) files; nothing written' % W)
IDF = g.IDF; pk = lambda i: struct.pack(IDF, i)
sys.path[:0] = [os.path.expanduser('~/rvt-research/edit-lab')]
import rvtedit
_ed = rvtedit.Edit(base)
T = g.template(tid)
dep = _ed.dependents(tid); shared = [d for d in dep if bytes(T['rec']).count(pk(d))]
if shared: raise SystemExit('REFUSED: the template grid record refers to its own dependents %s (a copy would share them); nothing written' % shared[:6])
rec = bytearray(T['rec']); idS = pk(tid)
if rec.count(idS) != 2: raise SystemExit('REFUSED: template id occurs %d times in its record (expected 2); nothing written' % rec.count(idS))
F = {}
for n_f, o, e, _ in T['log']: F.setdefault(n_f, []).append(o)
orgs, xv, yv = F.get('Plane.m_origin', []), F.get('Plane.m_xVec', []), F.get('Plane.m_yVec', [])
if not (1 <= len(orgs) <= 2 and len(orgs) == len(xv) == len(yv)): raise SystemExit('REFUSED: grid record plane layout not understood (%d origins); nothing written' % len(orgs))
planes = {(bytes(rec[o:o + 24]), bytes(rec[x:x + 24]), bytes(rec[y:y + 24])) for o, x, y in zip(orgs, xv, yv)}
if len(planes) != 1: raise SystemExit('REFUSED: the grid planes in the record differ (curved or multi-segment grid?); nothing written')
X = struct.unpack_from('<3d', rec, xv[0]); Y = struct.unpack_from('<3d', rec, yv[0])
N = (X[1] * Y[2] - X[2] * Y[1], X[2] * Y[0] - X[0] * Y[2], X[0] * Y[1] - X[1] * Y[0]); nl = math.sqrt(sum(c * c for c in N))
if abs(nl - 1) > 1e-6: raise SystemExit('REFUSED: grid plane axes not orthonormal; nothing written')
# c4x-opusadds 2026-11-23: Revit's own grid add recomputes the GCSTracker list m_gridIntersections (witness rst_basic 2023: 103632
# 205 -> 203 entries, 8 naming the new grid); Revit 2023 opening + saving OUR grid add keeps 103632 byte-for-byte stale (b14 Revit-saved
# copies, rvt_diff --ids 103632: no change). The cache is not derivable by rule yet, so a grid that would add crossings to a non-empty
# tracker is refused (same policy as the product's grid-tracked column move refusal). RVTBALLET_GRID_STALE_TRACKER=1 = research only.
def _gridint_entries(base):
    n = 0
    for x in FQ.collect(base, cls='GCSTracker'):
        F = g.e.trace(int(x['id']))[2].get('fields'); st = [F]
        while st:
            o = st.pop()
            if isinstance(o, dict):
                for k, v in o.items():
                    if k == 'm_gridIntersections' and isinstance(v, list): n += len(v)
                    else: st.append(v)
            elif isinstance(o, list): st.extend(o)
    return n
def _normal(gid):
    t = g.template(gid); r = bytes(t['rec']); fx = [o for n_f, o, e, _ in t['log'] if n_f == 'Plane.m_xVec']; fy = [o for n_f, o, e, _ in t['log'] if n_f == 'Plane.m_yVec']
    if not fx or not fy: return None
    a = struct.unpack_from('<3d', r, fx[0]); b = struct.unpack_from('<3d', r, fy[0])
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
def crossing_grids(normal, others):
    """ids of grids whose plane normal is not parallel to normal (unbounded grid lines in plan then cross; conservative); None = unknown layout"""
    out = []
    for gid, n2 in others:
        if n2 is None: out.append(gid); continue
        cr = (normal[1] * n2[2] - normal[2] * n2[1], normal[2] * n2[0] - normal[0] * n2[2], normal[0] * n2[1] - normal[1] * n2[0])
        if math.sqrt(sum(c * c for c in cr)) > 1e-6: out.append(gid)
    return out
# c4x-opusadds 2026-11-24 (queue item 36): tracker update by rule (tools/rvt_gcs_tracker.py) is the DEFAULT; VM full-readback PASS on
# vendor rst_basic 2020/2021/2022/2023 and rme_basic 2021 (b27-b32). RVTBALLET_GRID_TRACKER=0 restores the old crossing refusal;
# RVTBALLET_GRID_STALE_TRACKER=1 (research) leaves the tracker untouched. Column re-association placements stay REFUSED inside tracker_patch.
_TRK = os.environ.get('RVTBALLET_GRID_TRACKER', '1') != '0' and os.environ.get('RVTBALLET_GRID_STALE_TRACKER') != '1'
if os.environ.get('RVTBALLET_GRID_STALE_TRACKER') != '1' and not _TRK:
    _ni = _gridint_entries(base)
    if _ni:
        _cx = crossing_grids(N, [(x, _normal(x)) for x in gr])
        if _cx: raise SystemExit('REFUSED: the new grid crosses %d existing grid(s) (e.g. %s) and the GCSTracker holds %d grid intersections; Revit recomputes that cache on its own grid add but keeps it stale when it opens ours (2023 VM); nothing written' % (len(_cx), _cx[:4], _ni))
nid = g.nextid; g.nextid += 1
if nid <= g.maxid: raise SystemExit('REFUSED: ElemTable counter would collide with an existing id; nothing written')
idN = pk(nid); genlib.rep(rec, idS, idN)
for o in orgs:
    p = struct.unpack_from('<3d', rec, o); struct.pack_into('<3d', rec, o, *(p[k] + off * N[k] for k in range(3)))
so, se = F['DatumPlane.m_text'][0], [e for n_f, o, e, _ in T['log'] if n_f == 'DatumPlane.m_text'][0]
rec[so:se] = genlib.ustr(name)
rec = g.stamp(bytes(rec))
hdr, _ = genlib.hdr_ids(T, nid, W)
item = bytearray(T['item']); genlib.rep(item, idS, idN)
assert struct.unpack_from('<I', item, W + 4)[0] == len(item) - (W + 8), 'item layout'
struct.pack_into('<I', item, W, zlib.adler32(bytes(item[W + 8:])) & 0xffffffff)
et = g._et(); RW = g.RW; n_ = struct.unpack_from('<I', et, 2)[0]
best = max(range(n_), key=lambda k: (struct.unpack_from('<I', et, 6 + RW * k + 12)[0], struct.unpack_from('<I', et, 6 + RW * k + 8)[0]))
tr = struct.unpack_from('<3I', et, 6 + RW * best + 8)
row = bytearray(T['row']); genlib.rep(row, idS, idN); struct.pack_into('<3I', row, 8, *tr)
g.itag = T['item'][W + 8:W + 10]
g.new.append((bytes(hdr), rec, bytes(item), nid)); g.rows.append(bytes(row))
def _lp(raw):
    P.set_width(4)
    try:
        try: return P.patch_grid(raw, lv, gr, nid, name, grid_names=Q['grids'])[0]
        except AssertionError as e: sys.exit('REFUSED: the Latest grid registries / name counter do not match the known 4-byte grammar for name %r (%s); nothing written' % (name, e))
    finally: P.set_width(8)
g.latest_edits = [('Latest', _lp)]; g.edits = []
if _TRK:
    import rvt_gcs_tracker as GT
    _trk = [int(x['id']) for x in FQ.collect(base, cls='GCSTracker')]
    if len(_trk) != 1: raise SystemExit('REFUSED: %d GCSTracker elements (expected 1); nothing written' % len(_trk))
    _G = GT.grid_geoms(base, [tid])
    if tid not in _G: raise SystemExit('REFUSED: template grid geometry not decoded; nothing written')
    _ng = dict(_G[tid]); _ng['o'] = [_ng['o'][k] + off * N[k] for k in range(3)]
    _TT = g.template(_trk[0])      # ValueError (other partition) -> refusal hook
    _tf = next(r['fields'] for (e, c), r in GT._fast().extract(base, only_ids=[_trk[0]], want_all=True)['recs'].items() if e == _trk[0])
    _nr, _k = GT.tracker_patch(base, bytes(_TT['rec']), _TT['log'], _tf, nid, _ng)
    if _k == 0: print('tracker: the new grid crosses no tracked grid; tracker unchanged')
    else: g.replace_existing(_trk[0], rec=_nr); print('tracker', _trk[0], 'inserted', _k, 'intersections')
LG.atomic_commit(g, out, base); print('wrote', out, 'new grid id', nid, 'name', name, 'template', tid, 'offset', off, 'normal', tuple(round(c, 6) for c in N), 'triple', tr)
