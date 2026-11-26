#!/usr/bin/env python3
"""OBSOLETE (2026-11-26: product edit._move_roof reproduces Revit bytewise; this record-fields-only tool cannot move a floor). rvt_floor_move_exp.py SRC DST DX DY DZ EID [EID ...]: EXPERIMENT (not wired into the save path, gate stays off). Floor move pattern from the Revit-made flm24f
(synthetic floor 301567, 2024): add the vector to every Plane.m_origin and GLine.m_origin of the floor, its sketch and the sketch curve elements (pass all ids),
and shift the cached header Outline.m_minmax box. VM RESULT (2026-11-26): FAIL, Revit opens the file but the floor does NOT move (bbox 0..40 unchanged, Revit-made gives 1..41): the zone item (3700 B cached geometry, 12 x-doubles incl. unaligned ones) must shift too; a blind triple scan over-shifts (86 fields). Writes DST only; Autodesk samples / synthetic only."""
import os, sys, struct
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import rvtedit
src, dst = sys.argv[1], sys.argv[2]; v = [float(x) for x in sys.argv[3:6]]; ids = [int(x) for x in sys.argv[6:]]
if os.path.realpath(src) == os.path.realpath(dst): sys.exit('REFUSED: output equals input')
ed = rvtedit.Edit(src); pk = lambda *a: struct.pack('<%dd' % len(a), *a); n = 0
for eid in ids:
    tr = ed.g.e.trace(eid); body = ed.g.e.m.parts[tr[0]]['joined']; e = []
    for l in tr[3]:
        if l[1] in ('Plane.m_origin', 'GLine.m_origin') and l[3] - l[2] == 24:
            x = struct.unpack_from('<3d', body, l[2]); e.append((l[2], 24, pk(*[x[i] + v[i] for i in range(3)])))
    if not e: sys.exit('REFUSED: element %d has no Plane/GLine origin' % eid)
    T = ed.g.template(eid); hl = {k: (off, ee) for k, off, ee, _ in T['hlog']}; hdr = bytearray(T['hdr'])
    if 'Outline.m_minmax' in hl:
        ho = hl['Outline.m_minmax'][0]; bb = struct.unpack_from('<6d', hdr, ho)
        if all(abs(b) < 1e20 for b in bb): struct.pack_into('<6d', hdr, ho, *[bb[i] + v[i % 3] for i in range(6)])
    ed._rec_edit(eid, e); ed.g.replace_existing(eid, hdr=bytes(hdr)); n += len(e)
ed.save(dst); print('OK moved %s by %s: %d origin fields' % (ids, v, n))
