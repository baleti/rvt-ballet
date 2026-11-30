"""EXPERIMENTAL Level ADD for Revit 2020-2023 files (4-byte element ids): clone of an existing Level record (new id, name, elevation),
ElemTable row with the newest-episode triple (rule of tools/rvt_add_clone.py), Global/Latest registered by rule
(tools/rvt_level_latest_patch.py set_width(4); byte-identical to Revit 2023's own level add on the rst_basic witness).
usage: rvt_add_level_gen4.py BASE OUT NAME ELEV_FT [TEMPLATE_LEVEL_ID]. Writes OUT only (never in place). Judge in the Revit VM before any claim."""
import sys, os, struct, zlib
def _refuse_hook(t, v, tb):
    if issubclass(t, (KeyboardInterrupt, SystemExit)): return sys.__excepthook__(t, v, tb)
    sys.stderr.write('REFUSED: input could not be read or edited safely (%s: %s); nothing written\n' % (t.__name__, str(v)[:160])); sys.exit(2)
sys.excepthook = _refuse_hook
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research'), HERE, os.path.join(HERE, '..')]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, rvt_level_latest_patch as P, rvt_layout_guard as LG, rvt_name_guard, rvtballet.fastquery as FQ
base, out, name, z = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
import math as _m      # c4x-opusadds 2026-11-30 (queue 123): NaN/inf/far values were parsed with float() and used unchecked (NaN also passes 'abs(a - b) > tol' tests)
if not all(_m.isfinite(v) and abs(v) <= 105600 for v in (z,)): raise SystemExit('REFUSED: level elevation must be finite and within 20 miles (105600 ft) of the origin; nothing written')
LG.require_year(base, ('2020', '2021', '2022', '2023'), '4-byte level ADD')
rvt_name_guard.require_free(base, 'levels', name)
L = FQ.levels_grids(base)['levels']; lv = sorted(x['id'] for x in L); names = [x['name'] for x in L]
g = rvtgen.Gen(base); W = g.W
if W != 4: raise SystemExit('REFUSED: element ids are %d bytes, this generator is for 4-byte (2020-2023) files; nothing written' % W)
IDF = g.IDF; pk = lambda i: struct.pack(IDF, i)

from rvtballet.save import worksharing_state
_ws = worksharing_state(open(base, 'rb').read())
if not (_ws or '').startswith('Not enabled'): raise SystemExit('REFUSED: workshared model (%r): ADD would lack worksets/central bookkeeping; nothing written' % (_ws,))
sys.path[:0] = [os.path.expanduser('~/rvt-research/edit-lab')]
import rvtedit
_ed = rvtedit.Edit(base)

cands = [int(sys.argv[5])] if len(sys.argv) > 5 else lv[len(lv) // 2:] + lv[:len(lv) // 2]
tid = T = None
for c in cands:
    t = g.template(c)
    if str(t['cls']) != 'Level': continue
    # dependents (elements whose header deletion list names the template) keep pointing at the original, so the copy is a level
    # with no dependents, as Revit's own Level.Create makes it. Unsafe only if the template RECORD itself refers to one of them
    # (the copy would share that element): refuse those templates.
    dep = _ed.dependents(c); rc = bytes(t['rec'])
    shared = [(d, str(_ed.g.e.trace(d)[2]['class'])) for d in dep if rc.count(struct.pack(IDF, d))]
    if shared: print('template', c, 'skipped: its record refers to dependents', shared[:6]); continue
    tid, T = c, t; print('template', c, 'dependents', len(dep), 'none referenced by its record'); break
if T is None: raise SystemExit('REFUSED: every Level record refers to one of its own dependents (a copy would share it); nothing written')
g.itag = T['item'][W + 8:W + 10]
et = g._et(); RW = g.RW; n_ = struct.unpack_from('<I', et, 2)[0]
best = max(range(n_), key=lambda k: (struct.unpack_from('<I', et, 6 + RW * k + 12)[0], struct.unpack_from('<I', et, 6 + RW * k + 8)[0]))
tr = struct.unpack_from('<3I', et, 6 + RW * best + 8)
nid = g.nextid; g.nextid += 1
if g.nextid - 1 <= g.maxid: raise SystemExit('REFUSED: ElemTable counter would collide with an existing id; nothing written')
idS, idN = pk(tid), pk(nid)
rec = bytearray(T['rec']); occ = rec.count(idS)
if occ != 2: raise SystemExit('REFUSED: template level id occurs %d times in its record (expected 2: record id + Element.m_id); nothing written' % occ)
genlib.rep(rec, idS, idN)
Lg = {n: (o, e) for n, o, e, _ in T['log']}
orgs = [o for n_f, o, e, _ in T['log'] if n_f == 'Plane.m_origin']      # Revit 2023's own Level.Create(55 ft) writes z = 55 in BOTH datum-plane origins (witness 1480130)
zs = {struct.unpack_from('<3d', rec, o)[2] for o in orgs}
if not orgs or len(orgs) > 2 or len(zs) != 1: raise SystemExit('REFUSED: level record has %d Plane.m_origin with elevations %s (expected 1-2 sharing one elevation); nothing written' % (len(orgs), sorted(zs)))
for o in orgs:
    x, y, _z = struct.unpack_from('<3d', rec, o); struct.pack_into('<3d', rec, o, x, y, z)
so, se = Lg['DatumPlane.m_text']; rec[so:se] = genlib.ustr(name)
rec = g.stamp(bytes(rec))
hdr, _ = genlib.hdr_ids(T, nid, W)
item = bytearray(T['item']); genlib.rep(item, idS, idN)
assert struct.unpack_from('<I', item, W + 4)[0] == len(item) - (W + 8), 'item layout'
struct.pack_into('<I', item, W, zlib.adler32(bytes(item[W + 8:])) & 0xffffffff)
row = bytearray(T['row']); genlib.rep(row, idS, idN); struct.pack_into('<3I', row, 8, *tr)
g.new.append((bytes(hdr), rec, bytes(item), nid)); g.rows.append(bytes(row))
def _lp(raw):
    P.set_width(4)
    try:
        try: return P.patch_v2(raw, lv, nid, names=names)[0]
        except AssertionError:
            try: return P.patch(raw, lv, nid, names=names)[0]
            except AssertionError:
                try: return P.patch_v3(raw, lv, nid, names=names)[0]      # c4x-opusadds 2026-11-23: general E0/D/E2/E3 chain (rme_basic 2023 witness byte-equal)
                except AssertionError as e: sys.exit('REFUSED: the Latest level registries of this file do not match the known 4-byte grammar (%s); nothing written' % (e,))
    finally: P.set_width(8)
g.latest_edits = [('Latest', _lp)]; g.edits = []
LG.atomic_commit(g, out, base); print('wrote', out, 'new level id', nid, 'template', tid, 'levels before', len(lv), 'triple', tr)
