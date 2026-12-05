"""wireframe / hidden-line 3D: framing / column family symbolic curves are not printed; shaded 3D and plans keep them"""
from rvtsheets.viewdraw import framing_symbolic_3d_hidden as f


def _v(kind='3d', surf=2):
    return {'kind': kind, 'display': {'m_model': {'m_surfaces': surf}}}


def test_hidden_line_3d_skips_framing_symbols(monkeypatch):
    monkeypatch.delenv('RVT_FRAMEGATE3D', raising=False)
    assert f(_v(), 'FamilyInstance', -2001320, 0x1088004)
    assert f(_v(surf=1), 'FamilyInstance', -2001330, 0x9088104)


def test_kept_elsewhere(monkeypatch):
    monkeypatch.delenv('RVT_FRAMEGATE3D', raising=False)
    assert not f(_v(surf=8), 'FamilyInstance', -2001320, 0x1088004)      # shaded / realistic 3D (rst_basic S001)
    assert not f(_v(kind='plan'), 'FamilyInstance', -2001320, 0x1088004)
    assert not f(_v(), 'FamilyInstance', -2001320, 0x1000000)            # other curves (model lines of the family)
    assert not f(_v(), 'FamilyInstance', -2000011, 0x1088004)
    monkeypatch.setenv('RVT_FRAMEGATE3D', '0')
    assert not f(_v(), 'FamilyInstance', -2001320, 0x1088004)
