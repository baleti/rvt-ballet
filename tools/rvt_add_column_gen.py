"""c6x-rvtwrite item 4: EXPERIMENTAL structural column ADD on a Revit-saved 2024 project: clones an EXISTING structural column of the same file (same active type and level, so no symbol activation), new id and point, plus the two-list analytical Latest patch (tools/rvt_column_latest_patch.py). usage: rvt_add_column_gen.py BASE TEMPLATE_COLUMN_ID X_FT Y_FT OUT. Judge in the Revit VM before any claim; never in place."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, genlib2, rvt_geometry as G, rvt_column_latest_patch as P
base, tid, x, y, out = sys.argv[1], int(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5]
import math as _m      # c4x-opusadds 2026-11-30 (queue 123): NaN/inf/far values were parsed with float() and used unchecked (NaN also passes 'abs(a - b) > tol' tests)
if not all(_m.isfinite(v) and abs(v) <= 105600 for v in (x, y)): raise SystemExit('REFUSED: column position must be finite and within 20 miles (105600 ft) of the origin; nothing written')
if os.path.exists(out) and os.path.samefile(base, out): sys.exit('REFUSED: output is the input file (never in place); nothing written')      # c3x-opusjudge 2026-11-23
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024',), 'column ADD')
ix = G.file_geometry_index(base); assert str(ix.get(tid)) == 'FamilyInstance', 'template is not a FamilyInstance'
g = rvtgen.Gen(base); T = g.template(tid); g.itag = T['item'][8 + 8:8 + 10]
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from('<3I', et, 6 + 40 * best + 8); tr = (ea, eb, eb)
nid = g.nextid; g.nextid += 1
oz = struct.unpack_from('<3d', T['rec'], {nm: o for nm, o, e, _ in T['log']}['FamilyInstance.m_instOrigin'])[2]
import rvt_layout_guard as _lgp; _pr = _lgp.phase_swap_refusal([T['hdr'], T['rec'], T['item']], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=g.W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 60): genlib setphase would rewrite a foreign id 7019
try: hd, rec, it = genlib2.make_column(g, T, nid, x, y, oz)
except Exception as e: sys.exit('REFUSED: template %d is not a plain structural column record (%r); nothing written' % (tid, e))
g.new.append((hd, rec, it, nid)); g.rows.append(genlib._row(g, T, nid, 8, tr))
g.latest_edits = [('Latest', lambda raw: P.patch(raw, tid, nid, ix)[0])]; g.edits = []
g.commit(out); print('wrote', out, 'column id', nid, 'template', tid)
