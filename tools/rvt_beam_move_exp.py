#!/usr/bin/env python3
"""rvt_beam_move_exp.py SRC DST EID DX DY DZ: EXPERIMENT (BEAM_TRF_ONLY=1: only Trf.m_or, the pattern Revit shows for a move perpendicular to the beam axis, bmv24e) (not wired into the save path, gate stays off). Translates one curve-located family instance (beam)
by adding the vector to FamilyInstance.m_instOrigin, Trf.m_or, every GLine.m_origin and the cached header outline box. Hypothesis from the offline decode of Snowdon
Structural 2024 beam 606873; to be judged against a Revit-made move (bmv24b). Writes DST only; Autodesk samples / synthetic only."""
import os, sys, struct
for p in ('~/rvt-research/write-lab', '~/rvt-research/edit-lab', '~/rvt-research'): sys.path.insert(0, os.path.expanduser(p))
import rvtedit
src, dst, eid = sys.argv[1], sys.argv[2], int(sys.argv[3]); v = [float(x) for x in sys.argv[4:7]]
if os.path.realpath(src) == os.path.realpath(dst): sys.exit('REFUSED: output equals input')
ed = rvtedit.Edit(src); tr = ed.g.e.trace(eid); body = ed.g.e.m.parts[tr[0]]['joined']
if not any(str(l[1]).startswith('FamInstCurveDriver.') for l in tr[3]): sys.exit('REFUSED: not a curve-located instance')
pk = lambda *a: struct.pack('<%dd' % len(a), *a)
names = ('Trf.m_or',) if os.environ.get('BEAM_TRF_ONLY') else ('FamilyInstance.m_instOrigin', 'Trf.m_or', 'GLine.m_origin'); e = []
for l in tr[3]:
    if l[1] in names and l[3] - l[2] == 24:
        x = struct.unpack_from('<3d', body, l[2]); e.append((l[2], 24, pk(*[x[i] + v[i] for i in range(3)])))
if len(e) < (1 if os.environ.get('BEAM_TRF_ONLY') else 4): sys.exit('REFUSED: unexpected record shape (%d position fields)' % len(e))
T = ed.g.template(eid); hl = {k: (off, ee) for k, off, ee, _ in T['hlog']}
hdr = bytearray(T['hdr'])
if 'Outline.m_minmax' in hl:
    ho = hl['Outline.m_minmax'][0]; bb = struct.unpack_from('<6d', hdr, ho)
    if all(abs(b) < 1e20 for b in bb): struct.pack_into('<6d', hdr, ho, *[bb[i] + v[i % 3] for i in range(6)])
ed._rec_edit(eid, e); ed.g.replace_existing(eid, hdr=bytes(hdr)); ed.save(dst)
print('OK moved %d by %s: %d position fields' % (eid, v, len(e)))
