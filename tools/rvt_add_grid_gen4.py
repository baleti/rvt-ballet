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
LG.atomic_commit(g, out, base); print('wrote', out, 'new grid id', nid, 'name', name, 'template', tid, 'offset', off, 'normal', tuple(round(c, 6) for c in N), 'triple', tr)
