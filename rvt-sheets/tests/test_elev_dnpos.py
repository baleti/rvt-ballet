"""RVT_ELEV_DNPOS: in 2022+ files an elevation arrow's detail number is centred 1.244 body radii out along the arrow, no upward offset."""
import types
import numpy as np
from rvtsheets import annot


class F:
    def __init__(self, new): self._c1x_2022p = new
    def eid(self, x): return x


def labels(new, monkeypatch, env=None):
    if env is None: monkeypatch.delenv('RVT_ELEV_DNPOS', raising=False)
    else: monkeypatch.setenv('RVT_ELEV_DNPOS', env)
    m = annot.Markers.__new__(annot.Markers)
    m.f = F(new); m.doc = {'views': {7: {'kind': 'sheet', 'sheetNumber': 'S-1.0', 'viewports': [{'view': 9, 'detail_number': '3'}]}, 9: {'name': 'South'}}, 'fonts': {}}
    m.d = types.SimpleNamespace(dec=types.SimpleNamespace())
    a = {'fields': {'m_dbViewId': 9}}
    out = m.arrow_labels(1, a, np.array([0.0, 1.0]), np.array([0.0, 0.0, 0.0]), 1.0, {}, None, 48)
    return [o for o in out if o['text'] == '3'][0]['origin']


def test_new_files(monkeypatch):
    assert np.allclose(labels(True, monkeypatch), [0.0, 1.244])
    assert np.allclose(labels(True, monkeypatch, '0'), [0.0, 1.4 + 0.33])
    assert np.allclose(labels(False, monkeypatch), [0.0, 1.4 + 0.33])
