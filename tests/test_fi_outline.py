"""tools/rvt_fi_outline.py: synthetic templates (no files). The zone item box pair shape and the header outline are both checked against the
instance origin (VM-proven stale shapes, see the module docstring)."""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_fi_outline as F
W = 8

def _T(origin, hbox, ibox):
    rec = struct.pack('<3d', *origin); hdr = struct.pack('<6d', *hbox)
    item = bytes(W + 8) + struct.pack('<6d', *ibox) + struct.pack('<6d', *ibox) + bytes(120)
    return {'cls': 'FamilyInstance', 'rec': rec, 'hdr': hdr, 'item': item, 'log': [('Trf.m_or', 0, 24, None)], 'hlog': [('Outline.m_minmax', 0, 48, None)]}

def test_fresh_and_stale():
    ok = (9.58, 9.58, -22.9, 10.42, 10.42, -17.5); old = (4.58, 4.58, -22.9, 5.42, 5.42, -17.5)
    assert F.check_template(_T((10, 10, 0), ok, ok), W) == []
    assert [w for w, _, _ in F.check_template(_T((10, 10, 0), ok, old), W)] == ['item@16']      # gen3 shape: header right, item stale
    assert [w for w, _, _ in F.check_template(_T((10, 10, 0), old, ok), W)] == ['header']      # clone shape: header stale
    assert F.check_template(dict(_T((10, 10, 0), old, old), cls='TextNote'), W) == []
