"""c6x-rvtwrite item 3: EXPERIMENTAL Grid ADD on a Revit-saved 2024 Snowdon Structural base, record cloned from Revit's own add (template file = Revit-made after with the grid), geometry and name 'F' as Revit made it. usage: rvt_add_grid_gen.py BASE TEMPLATE_FILE TEMPLATE_GRID_ID OUT. Judge in the Revit VM before any claim."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, rvt_geometry as G, rvt_level_latest_patch as P
base, tf, tid, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024', '2025', '2026'), 'grid ADD')
ix = G.file_geometry_index(base); lv = sorted(e for e, v in ix.items() if str(v) == 'Level'); gr = sorted(e for e, v in ix.items() if str(v) == 'Grid')
g = rvtgen.Gen(base); T = rvtgen.Gen(tf).template(tid); g.itag = T['item'][8 + 8:8 + 10]
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8)
# c4x-opusadds 2026-11-24: Revit 2026 silently drops a NEW row whose f0 != f1 (level ADD VM b35/b45; Revit's own 2026 grid add writes (1062,1062,1062), wit26grid)
if str(_lg0.year_of(base)) == '2026' and ea != eb:
    # level ADD uses the newest creation row here (85b3906, VM b54); for grids no 2026 sample both has a mixed pick and a parseable Latest, so that
    # path is not VM-provable yet: refuse (Snowdon Electrical 2026: creation row (1253,1259) is mixed too; Site 2026: Latest grid layout unparsed)
    raise SystemExit('REFUSED: 2026 ElemTable pick (%d,%d) has f0 != f1 (Revit 2026 drops such rows); nothing written' % (ea, eb))
# 2025 added c4x-opusadds 2026-11-25 (VM b76): vendor Snowdon Structural 2025 grid with the global pick (1059x3 in /22, newest creation 1056)
# was SILENTLY DROPPED (ESCAPE); the (1056,1056,1056) row PASSED with Name exact. Single-partition (Revit-saved) bases: pick == cf, unchanged
if str(_lg0.year_of(base)) in ('2025', '2026'):
    # c4x-opusadds 2026-11-24 (VM b63): on Snowdon Facades 2026 the grid row (1121,1121,1121) in /15, whose newest creation episode is 1119, was
    # SILENTLY DROPPED (vcheck WARN predicted it), while Structural/HVAC/Plumbing rows equal to their partition's newest creation episode PASS
    # (b58/b61/b63). (A LEVEL row (1121x3) in the same /15 passed, b36: the rule is class-dependent and not understood, so grids refuse.)
    _ct = g.best_triple(own_partition=True, by_created=True); _cf = _ct[0]
    # 2025: only the NEWER-f0 pattern (pick f0 > cf, the drop of b76); an OLDER pick f0 is VM PASS on Revit-saved 2025 (witness2025g ours.rvt) and stays
    if ea != _cf and (str(_lg0.year_of(base)) == '2026' or ea > _cf):
        # c4x-opusadds 2026-11-25 (VM b72): the same Facades grid with the row set to the partition's newest CREATION episode (1119,1119,1119)
        # opened clean with the grid present and Name exact; the row is written (cf, cf, cf) even though /15's newest creation row is (1119, 1120)
        # (only 2026 picks with f0 == f1 reach this point: the f0 != f1 global pick refuses above)
        print('%s: pick f0 %d -> newest creation episode %d of %s' % (_lg0.year_of(base), ea, _cf, g.pn)); ea = eb = _cf
tr = (ea, eb, eb)
nid = g.nextid; g.nextid += 1; W = 8; idb = nid.to_bytes(W, 'little'); L = {nn: (o, e) for nn, o, e, _ in T['log']}
rec = bytearray(T['rec']); rec[4:12] = idb; genlib.rep(rec, T['tid'].to_bytes(W, 'little'), idb)
name = bytes(rec[L['DatumPlane.m_text'][0]:L['DatumPlane.m_text'][1]]); _nc = struct.unpack_from('<I', name, 0)[0] if len(name) >= 4 else 0
# c4x-opusadds 2026-11-24: m_text = u32 char count + UTF-16 text; multi-character names ('10', Revit 2026 HVAC witness) allowed since patch_grid's
# 0xb8 grid counter rewrite is byte-equal to Revit's Latest for a length-changing name
if not (1 <= _nc <= 16 and len(name) == 4 + 2 * _nc): raise SystemExit('REFUSED: template grid name field has an unknown layout (%d bytes, %r); nothing written' % (len(name), name))
ch = name[4:].decode('utf-16-le')
import rvt_name_guard; rvt_name_guard.require_free(base, 'grids', ch)
rec = g.stamp(bytes(rec)); hdr, _ = genlib.hdr_ids(T, nid, W)
item = bytearray(T['item']); item[0:W] = idb
g.new.append((bytes(hdr), rec, bytes(item), nid)); g.rows.append(genlib._row(g, T, nid, W, tr))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import rvtballet.fastquery as _FQ
_gn = list(_FQ.levels_grids(base)['grids'])
def _lp(raw):
    # c4x-opusadds 2026-11-24: Snowdon HVAC/Plumbing/Facades 2026 stopped here with a raw AssertionError traceback ('grid name counter not unique');
    # an unknown Latest layout is a clean refusal (nothing written), not a crash
    try: return P.patch_grid(raw, lv, gr, nid, ch, grid_names=_gn, counter_fallback=str(_lg0.year_of(base)) in ('2024', '2025', '2026'))[0]      # 2024 fallback: judge1 PASS 2026-12-05 (nf257); 2025 fallback: wit25hvacsg byte-equal ('10', c4x-opusadds 2026-11-25)
    except (AssertionError, IndexError, KeyError, ValueError, struct.error) as e: raise SystemExit('REFUSED: the Latest grid registries of this file do not match the known layout (%s); nothing written' % (e,))
g.latest_edits = [('Latest', _lp)]; g.edits = []
# item 188: Revit also rewrites the existing GridIntersection holder when the new grid crosses others (HVAC 2024 pair: element 379382). Opt-in: RVT_GRID_HOLDER=<id> copies that element's record+header from the TEMPLATE file.
_hid = os.environ.get('RVT_GRID_HOLDER')
if _hid:
    _hid = int(_hid); _G2 = rvtgen.Gen(tf)
    if _hid not in g.e.m.ids or _hid not in _G2.e.m.ids: raise AssertionError('holder %d must exist in BASE and TEMPLATE' % _hid)
    if set(g.e.m.ids) - set(_G2.e.m.ids): raise AssertionError('BASE is not contained in TEMPLATE project')
    _H = _G2.template(_hid); g.replace_existing(_hid, hdr=_H['hdr'], rec=_H['rec']); print('holder replaced', _hid)
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote', out, 'grid id', nid, 'name', ch, 'grids before', len(gr))
