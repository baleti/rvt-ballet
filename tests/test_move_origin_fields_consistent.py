"""Regression (c5x-rvtmatrix item 131): a moved FamilyInstance must shift FamilyInstance.m_instOrigin and Trf.m_or by the SAME delta.
Escape found 2026-11-21: unhosted lighting fixture (2024 Electrical sample) moved only Trf.m_or and the gate accepted it.
Set RVT_MOVE_SRC / RVT_MOVE_OUT (Autodesk sample and its SAVE AS output) and RVT_MOVE_EID; skipped otherwise."""
import os, struct, sys, pytest
SRC, OUT, EID = os.environ.get('RVT_MOVE_SRC'), os.environ.get('RVT_MOVE_OUT'), int(os.environ.get('RVT_MOVE_EID', '0') or 0)
pytestmark = pytest.mark.skipif(not (SRC and OUT and EID and os.path.exists(SRC or '') and os.path.exists(OUT or '')), reason='needs RVT_MOVE_SRC/OUT/EID')

def origins(p):
    from rvtballet import segedit as s
    S = s.Session(p, part=s.partition_of(p, [EID], None)); i, r, log, q = S.trace(EID)
    return {l[1]: struct.unpack('<3d', S.J.get(l[2], 24)) for l in log if l[1] in ('Trf.m_or', 'FamilyInstance.m_instOrigin')}

def test_both_origin_fields_shift_equally():
    a, b = origins(SRC), origins(OUT)
    d = {k: tuple(b[k][j] - a[k][j] for j in range(3)) for k in a}
    assert any(abs(x) > 1e-9 for v in d.values() for x in v), 'no origin changed'
    ks = list(d)
    for k in ks[1:]:
        assert all(abs(d[k][j] - d[ks[0]][j]) < 1e-9 for j in range(3)), 'origin fields moved differently: %r' % d
