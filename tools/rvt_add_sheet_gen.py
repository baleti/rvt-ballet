"""c6x-rvtwrite item 6: EXPERIMENTAL empty-sheet ADD on a Revit-saved 2024 project: replays the 5 records Revit 2024 itself creates for ViewSheet.Create(doc, InvalidElementId) (DBViewDrafting, Viewer, Viewport, DBDrawing, SketchPlane; template = a Revit-made file with the sheet, ids TEMPLATE_FIRST..+4) with remapped ids, plus the Global/Latest edits seen in Revit's own add: the id lists (97 entries each) of the drafting view and of the sheet get +1 id, and the next-sheet-number string S001 -> S002 (refused unless the base still has S001). usage: rvt_add_sheet_gen.py BASE TEMPLATE_FILE TEMPLATE_FIRST_ID OUT. Judge in the Revit VM before any claim; never in place."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib
from genlib2 import rep, setphase, restamp
base, tf, first, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024', '2025'), 'sheet ADD')
W = 8; tids = list(range(first, first + 5)); G2 = rvtgen.Gen(tf)
g = rvtgen.Gen(base); T0 = G2.template(first); g.itag = T0['item'][8 + 8:8 + 10]
import rvt_layout_guard, rvt_geometry as _G
rvt_layout_guard.same_year(base, tf); rvt_layout_guard.check(_G.file_geometry_index(base), _G.file_geometry_index(tf), first, [G2.template(t)[k] for t in tids for k in ('rec', 'hdr')])
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
nids = [g.nextid + k for k in range(5)]; g.nextid += 5; m = dict(zip(tids, nids))
import rvt_idremap
remap = lambda b: rvt_idremap.remap_ids(b, m)
import rvt_sheet_latest_patch as SP0, adiff
_pos, _k = SP0.counter(adiff.graw(base, 'Global/Latest')); _tpos, _tk = SP0.counter(adiff.graw(tf, 'Global/Latest'))   # template file counter is the template's own new number
import rvt_name_guard; rvt_name_guard.require_free(base, 'sheets', 'S%03d' % (_k + 1))
OLDN = ('S%03d' % _tk).encode('utf-16-le'); NEWN = ('S%03d' % (_k + 1)).encode('utf-16-le')
for t, nn in m.items():
    T = G2.template(t); rec = remap(T['rec']); c = bytes(rec).count(OLDN)
    if c: assert c == 1 and t == first, 'sheet number text occurrence'; rec = bytearray(bytes(rec).replace(OLDN, NEWN))
    hdr = remap(T['hdr']); item = remap(T['item'])
    rec = bytearray(g.stamp(bytes(rec))); setphase(hdr); setphase(rec); rec = g.stamp(bytes(rec)); setphase(item); item = restamp(bytes(item), W)
    g.new.append((bytes(hdr), bytes(rec), bytes(item), nn)); g.rows.append(genlib._row(g, T, nn, 8, tr))
import rvt_geometry as GEO, rvt_sheet_latest_patch as SP
ix = GEO.file_geometry_index(base)
g.latest_edits = [('Latest', lambda raw: SP.patch(raw, ix, nids[0], nids[3]))]
g.edits = []
print('records staged', nids)
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base); print('wrote ', out)
