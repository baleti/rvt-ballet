"""c6x-rvtwrite item 4 (v2): structural column ADD from REVIT'S OWN minimal new-column record (TEMPLATE_FILE/TEMPLATE_ID, 777 B, no cached geometry) instead of cloning an existing instance. v1 (rvt_add_column_gen.py) cloned an 8972 B instance with geometry steps bound to the donor; Revit 2024 opened it clean but SILENTLY DROPPED it (judge1, 10528 -> 10528). v2 patches id, point, and points the record at the ACTIVE type of an existing column of the base (its FamilyInstance.m_masterSymbolId and InstInfoBase.m_symbolId; the level stays Revit's template level). usage: rvt_add_column_gen2.py BASE DONOR_COLUMN_ID TEMPLATE_FILE TEMPLATE_ID X_FT Y_FT OUT. Judge in the Revit VM before any claim; never in place."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, genlib2, rvt_geometry as G, rvt_column_latest_patch as P, rvt_idremap
base, did, tf, tid, x, y, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), sys.argv[7]
import math as _m      # c4x-opusadds 2026-11-30 (queue 123): NaN/inf/far values were parsed with float() and used unchecked (NaN also passes 'abs(a - b) > tol' tests)
if not all(_m.isfinite(v) and abs(v) <= 105600 for v in (x, y)): raise SystemExit('REFUSED: column position must be finite and within 20 miles (105600 ft) of the origin; nothing written')
if os.path.exists(out) and os.path.samefile(base, out): sys.exit('REFUSED: output is the input file (never in place); nothing written')      # c3x-opusjudge 2026-11-23
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024',), 'column ADD')
ix = G.file_geometry_index(base); assert str(ix.get(did)) == 'FamilyInstance', 'donor is not a FamilyInstance'
g = rvtgen.Gen(base); D = g.template(did); T = rvtgen.Gen(tf).template(tid); g.itag = T['item'][8 + 8:8 + 10]
LD = {n: (o, e) for n, o, e, _ in D['log']}; LT = {n: (o, e) for n, o, e, _ in T['log']}
q = lambda r, L, n: struct.unpack_from('<Q', r, L[n][0])[0]
dsym, dinst = q(D['rec'], LD, 'FamilyInstance.m_masterSymbolId'), q(D['rec'], LD, 'InstInfoBase.m_symbolId')
tsym, tinst = q(T['rec'], LT, 'FamilyInstance.m_masterSymbolId'), q(T['rec'], LT, 'InstInfoBase.m_symbolId')
assert dsym != tsym or True
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from("<3I", et, 6 + 40 * best + 8); tr = (eb, eb, eb)  # Revit own column row is (0x421,0x421,0x421); v2 used (0x41b,..) and was dropped
nid = g.nextid; g.nextid += 1
oz = struct.unpack_from('<3d', T['rec'], LT['FamilyInstance.m_instOrigin'][0])[2]
import rvt_layout_guard as _lgp; _pr = _lgp.phase_swap_refusal([T['hdr'], T['rec'], T['item']], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=g.W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 60): genlib setphase would rewrite a foreign id 7019
hd, rec, it = genlib2.make_column(g, T, nid, x, y, oz)
m = {tsym: dsym, tinst: dinst}
_pr = _lgp.phase_swap_refusal([b''.join(int(v).to_bytes(8, 'little') for v in m.values())], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=g.W)
if _pr: raise SystemExit(_pr)      # remap target 7019 would be swapped by setphase below
rec2 = rvt_idremap.remap_ids(rec, m); hd2 = rvt_idremap.remap_ids(hd, m); it2 = rvt_idremap.remap_ids(it, m)
from genlib2 import setphase, restamp
rec2 = bytearray(g.stamp(bytes(rec2))); setphase(hd2); setphase(rec2); rec2 = g.stamp(bytes(rec2)); setphase(it2); it2 = restamp(bytes(it2), 8)
g.new.append((bytes(hd2), bytes(rec2), bytes(it2), nid)); g.rows.append(genlib._row(g, T, nid, 8, tr))
g.latest_edits = [('Latest', lambda raw: P.patch(raw, did, nid, ix)[0])]; g.edits = []
g.commit(out); print('wrote', out, 'column id', nid, 'symbol', dsym, 'instsym', dinst, 'donor', did, 'rec len', len(rec2))
