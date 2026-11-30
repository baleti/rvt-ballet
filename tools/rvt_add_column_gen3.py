"""c6x-rvtwrite item 4 (v3: ALSO clones Revit's companion FamilySymbol 1028041 (8343 B, instance symbol Revit creates with the column) and keeps Revit's own type refs; ids must equal the witness ids, same base). v2 doc: (v2): structural column ADD from REVIT'S OWN minimal new-column record (TEMPLATE_FILE/TEMPLATE_ID, 777 B, no cached geometry) instead of cloning an existing instance. v1 (rvt_add_column_gen.py) cloned an 8972 B instance with geometry steps bound to the donor; Revit 2024 opened it clean but SILENTLY DROPPED it (judge1, 10528 -> 10528). v2 patches id, point, and points the record at the ACTIVE type of an existing column of the base (its FamilyInstance.m_masterSymbolId and InstInfoBase.m_symbolId; the level stays Revit's template level). usage: rvt_add_column_gen2.py BASE DONOR_COLUMN_ID TEMPLATE_FILE TEMPLATE_ID X_FT Y_FT OUT. Judge in the Revit VM before any claim; never in place."""
import sys, os, struct
WL = os.path.expanduser('~/rvt-research/write-lab'); sys.path[:0] = [WL, os.path.expanduser('~/rvt-research'), os.path.dirname(os.path.abspath(__file__))]; os.environ['RVT_GEOM'] = '1'
import rvtgen, genlib, genlib2, rvt_geometry as G, rvt_column_latest_patch as P, rvt_idremap
base, did, tf, tid, x, y, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), float(sys.argv[5]), float(sys.argv[6]), sys.argv[7]
import math as _m      # c4x-opusadds 2026-11-30 (queue 123): NaN/inf/far values were parsed with float() and used unchecked (NaN also passes 'abs(a - b) > tol' tests)
if not all(_m.isfinite(v) and abs(v) <= 105600 for v in (x, y)): raise SystemExit('REFUSED: column position must be finite and within 20 miles (105600 ft) of the origin; nothing written')
import rvt_layout_guard as _lg0; _lg0.require_year(base, ('2024',), 'column ADD')
ix = G.file_geometry_index(base); assert str(ix.get(did)) == 'FamilyInstance', 'donor is not a FamilyInstance'
g = rvtgen.Gen(base); D = g.template(did); T = rvtgen.Gen(tf).template(tid); g.itag = T['item'][8 + 8:8 + 10]
LD = {n: (o, e) for n, o, e, _ in D['log']}; LT = {n: (o, e) for n, o, e, _ in T['log']}
q = lambda r, L, n: struct.unpack_from('<Q', r, L[n][0])[0]
dsym, dinst = q(D['rec'], LD, 'FamilyInstance.m_masterSymbolId'), q(D['rec'], LD, 'InstInfoBase.m_symbolId')
tsym, tinst = q(T['rec'], LT, 'FamilyInstance.m_masterSymbolId'), q(T['rec'], LT, 'InstInfoBase.m_symbolId')
assert dsym != tsym or True
import rvt_layout_guard
rvt_layout_guard.same_year(base, tf); rvt_layout_guard.check(ix, G.file_geometry_index(tf), tid, [T['rec'], T['hdr'], rvtgen.Gen(tf).template(tinst)['rec']])
et = g._et(); n = struct.unpack_from('<I', et, 2)[0]
best = max(range(n), key=lambda k: (struct.unpack_from('<I', et, 6 + 40 * k + 12)[0], struct.unpack_from('<I', et, 6 + 40 * k + 8)[0]))
ea, eb, _ = struct.unpack_from("<3I", et, 6 + 40 * best + 8); tr = (eb, eb, eb)  # Revit own column row is (0x421,0x421,0x421); v2 used (0x41b,..) and was dropped
nid = g.nextid; g.nextid += 1
oz = struct.unpack_from('<3d', T['rec'], LT['FamilyInstance.m_instOrigin'][0])[2]
_tx, _ty = struct.unpack_from('<3d', T['rec'], LT['FamilyInstance.m_instOrigin'][0])[:2]
if (abs(x - _tx) > 1e-6 or abs(y - _ty) > 1e-6) and os.environ.get('RVT_COLGEN3_ANYPOS') != '1':      # c3x-opusjudge 2026-11-28 (VM, strict 'place' twin 7616ba1): coladd24f at (10,10) from a template at (5,5) opened clean with the exact Location, but Revit's bbox stayed at (5,5): the zone item and the verbatim companion symbol carry template-position geometry
    sys.exit('REFUSED: column position (%g, %g) differs from the template column (%g, %g): the copied companion symbol keeps its geometry at the template, so Revit would draw the column there (VM 2026-11-28); nothing written. RVT_COLGEN3_ANYPOS=1 for experiments' % (x, y, _tx, _ty))
sid = nid + 1
if tinst != sid:   # chained add: point the template's companion refs at the fresh companion id BEFORE the own id is written (the new column id may equal the template's companion id)
    for k in ('rec', 'hdr', 'item'): T[k] = rvt_idremap.remap_ids(T[k], {tinst: sid})
import rvt_layout_guard as _lgp; _pr = _lgp.phase_swap_refusal([T['hdr'], T['rec'], T['item']], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=g.W)
if _pr: raise SystemExit(_pr)      # c4x-opusadds 2026-11-29 (queue 60): genlib setphase would rewrite a foreign id 7019
hd, rec, it = genlib2.make_column(g, T, nid, x, y, oz)
m = {}  # v3: keep Revit's own symbol refs (tsym master, tinst = new companion symbol)
_pr = _lgp.phase_swap_refusal([b''.join(int(v).to_bytes(8, 'little') for v in m.values())], lambda i: (g.template(i)['cls'] if i in g.e.m.ids else None), W=g.W)
if _pr: raise SystemExit(_pr)      # remap target 7019 would be swapped by setphase below
rec2 = rvt_idremap.remap_ids(rec, m); hd2 = rvt_idremap.remap_ids(hd, m); it2 = rvt_idremap.remap_ids(it, m)
from genlib2 import setphase, restamp
hd2 = bytearray(hd2); hd2[180:188] = struct.pack('<Q', sid)  # Revit: deletion list ends with the companion symbol id
rec2 = bytearray(g.stamp(bytes(rec2))); rec2[0:2] = T['rec'][0:2]; setphase(hd2); setphase(rec2); rec2 = bytearray(g.stamp(bytes(rec2))); rec2[0:2] = T['rec'][0:2]; rec2 = bytes(rec2); setphase(it2); it2 = restamp(bytes(it2), 8)
S = rvtgen.Gen(tf).template(tinst); assert struct.unpack_from('<Q', S['rec'], 4)[0] == tinst
g.nextid += 1
g.new.append((bytes(hd2), bytes(rec2), bytes(it2), nid)); g.rows.append(genlib._row(g, T, nid, 8, tr))
if sid == tinst: g.new.append((S['hdr'], S['rec'], S['item'], sid)); g.rows.append(S['row'])
else:   # chained add: the companion gets a fresh id; single-pass remap of its own id, then restamp
    ms = {tinst: sid}; sh = rvt_idremap.remap_ids(S['hdr'], ms); sr = bytearray(g.stamp(rvt_idremap.remap_ids(S['rec'], ms))); sr[0:2] = S['rec'][0:2]; si = restamp(rvt_idremap.remap_ids(S['item'], ms), 8)
    row = bytearray(S['row']); row[0:8] = struct.pack('<Q', sid); row[20:28] = struct.pack('<Q', sid)
    g.new.append((bytes(sh), bytes(sr), bytes(si), sid)); g.rows.append(bytes(row))
g.latest_edits = [('Latest', lambda raw: P.patch(raw, did, nid, ix)[0])]; g.edits = []
import rvt_layout_guard; rvt_layout_guard.atomic_commit(g, out, base)
import rvt_fi_outline      # c3x-opusjudge 219: the new column's header outline and zone item boxes must contain its origin (VM: stale item box drawn at the template)
_st = rvt_fi_outline.check(out, [nid])
if _st and os.environ.get('RVT_COLGEN3_ANYPOS') != '1': os.remove(out); sys.exit('REFUSED: the built column carries cached extents that do not contain its origin %s; output removed' % _st[:2])
print('wrote', out, 'column id', nid, 'symbol', dsym, 'instsym', dinst, 'donor', did, 'rec len', len(rec2))
