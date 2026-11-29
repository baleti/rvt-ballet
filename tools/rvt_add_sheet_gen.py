"""c6x-rvtwrite item 6: EXPERIMENTAL empty-sheet ADD on a Revit-saved 2024 project: replays the 5 records Revit 2024 itself creates for ViewSheet.Create(doc, InvalidElementId) (DBViewDrafting, Viewer, Viewport, DBDrawing, SketchPlane; template = a Revit-made file with the sheet, ids TEMPLATE_FIRST..+4) with remapped ids, plus the Global/Latest edits seen in Revit's own add: the id lists (97 entries each) of the drafting view and of the sheet get +1 id, and the next-sheet-number string S001 -> S002 (refused unless the base still has S001). usage: rvt_add_sheet_gen.py BASE TEMPLATE_FILE TEMPLATE_FIRST_ID OUT. Judge in the Revit VM before any claim; never in place."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib
from genlib2 import rep, setphase, restamp
base, tf, first, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024', '2025', '2026'), 'sheet ADD')      # 2026 opened c4x-opusadds 2026-11-25: VM b71 PASS on vendor Snowdon HVAC 2026, readback equal to Revit's own ViewSheet.Create twin
W = 8; tids = list(range(first, first + 5)); G2 = rvtgen.Gen(tf)
g = rvtgen.Gen(base); T0 = G2.template(first); g.itag = T0['item'][8 + 8:8 + 10]
import rvt_layout_guard, rvt_geometry as _G
rvt_layout_guard.same_year(base, tf)
try: rvt_layout_guard.check(_G.file_geometry_index(base), _G.file_geometry_index(tf), first, [G2.template(t)[k] for t in tids for k in ('rec', 'hdr')])
except AssertionError as e: raise SystemExit('REFUSED: %s; use a sheet made by Revit in this same file as template; nothing written' % (e.args[0][0] if e.args and isinstance(e.args[0], tuple) else e,))      # c4x-opusadds 2026-11-25: was a raw AssertionError (Snowdon Facades/Site 2026 with the HVAC witness)
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
if str(_lg0.year_of(base)) == '2026':
    # c4x-opusadds 2026-11-24: Revit 2026 silently drops new rows whose f0 != f1 (level ADD b35/b45) or whose f0 is not the partition's newest
    # creation episode (grid ADD Facades b63); refuse both before any 2026 sheet build
    if ea != eb: raise SystemExit('REFUSED: 2026 ElemTable pick (%d,%d) has f0 != f1 (Revit 2026 drops such rows); nothing written' % (ea, eb))
    _cf = g.best_triple(own_partition=True, by_created=True)[0]
    if ea != _cf: raise SystemExit('REFUSED: 2026 ElemTable pick f0 %d is not the newest creation episode %d (Revit 2026 dropped such rows); nothing written' % (ea, _cf))
if str(_lg0.year_of(base)) == '2025' and len(g.e.m.parts) > 1:
    # c4x-opusadds 2026-11-25: on vendor (multi-partition) 2025 the global pick can be NEWER than the target partition's newest creation episode
    # (Snowdon HVAC 2025: 1101 into /23, cf 1099), the pattern Revit 2025 silently drops for text (b72) and grids (b76) and keeps with (cf,cf,cf)
    # (b75, b76); vcheck b3a55b3 = ERROR. Same rule here (sheet VM proof: b77)
    _cf = g.best_triple(own_partition=True, by_created=True)[0]
    if ea > _cf: print('2025: pick f0 %d -> newest creation episode %d of %s' % (ea, _cf, g.pn)); ea = eb = _cf; tr = (_cf, _cf, _cf)
nids = [g.nextid + k for k in range(5)]; g.nextid += 5; m = dict(zip(tids, nids))
import rvt_idremap
remap = lambda b: rvt_idremap.remap_ids(b, m)
import rvt_sheet_latest_patch as SP0, adiff
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); import rvtballet.fastquery as _FQ
_used = {x['number'] for x in _FQ.sheets(base)}
try:
    _pos, _k = SP0.counter(adiff.graw(base, 'Global/Latest')); _tpos, _tk = SP0.counter(adiff.graw(tf, 'Global/Latest'))   # template file counter is the template's own new number
    _old, _new = 'S%03d' % _tk, 'S%03d' % (_k + 1)
except AssertionError:
    # c4x-opusadds 2026-11-24: Revit 2026 grammar (Snowdon HVAC 2026 witness, byte-equal): counter tagged 0x6a, any letter prefix, the next number
    # steps past numbers already used; the template's counter holds the template sheet's own number
    try: _old = SP0.counter2(adiff.graw(tf, 'Global/Latest'))[1]; _new = SP0.next_number(SP0.counter2(adiff.graw(base, 'Global/Latest'))[1], _used)
    except AssertionError as e: raise SystemExit('REFUSED: sheet number counter of this file matches no known grammar (%s); nothing written' % (e,))
import rvt_name_guard; rvt_name_guard.require_free(base, 'sheets', _new)
OLDN = _old.encode('utf-16-le'); NEWN = _new.encode('utf-16-le')
_pr = rvt_layout_guard.phase_swap_refusal([remap(G2.template(t)[k]) for t in tids for k in ('hdr', 'rec', 'item')], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 60): setphase below would rewrite a foreign id 7019
for t, nn in m.items():
    T = G2.template(t); rec = remap(T['rec']); c = bytes(rec).count(OLDN)
    if c: assert c == 1 and t == first, 'sheet number text occurrence'; rec = bytearray(bytes(rec).replace(OLDN, NEWN))
    hdr = remap(T['hdr']); item = remap(T['item'])
    rec = bytearray(g.stamp(bytes(rec))); setphase(hdr); setphase(rec); rec = g.stamp(bytes(rec)); setphase(item); item = restamp(bytes(item), W)
    g.new.append((bytes(hdr), bytes(rec), bytes(item), nn)); g.rows.append(genlib._row(g, T, nn, 8, tr))
import rvt_geometry as GEO, rvt_sheet_latest_patch as SP
ix = GEO.file_geometry_index(base)
def _lp(raw):
    try: return SP.patch(raw, ix, nids[0], nids[3], used=_used)
    except AssertionError as e: raise SystemExit('REFUSED: Global/Latest sheet registries match no known grammar (%s); nothing written' % (e,))
g.latest_edits = [('Latest', _lp)]
g.edits = []
print('records staged', nids)
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote ', out)
