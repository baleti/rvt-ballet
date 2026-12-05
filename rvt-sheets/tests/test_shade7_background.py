"""3D views with display style 7 are drawn shaded; background type 256 is one solid colour (Revit 2024 PDF Snowdon Site G100: R .501 -> .980)"""
import os, sys, collections
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import shaded3d


def test_is_shaded_style_7():
    v = {'kind': '3d', 'display': {'m_model': {'m_surfaces': 7}}}
    assert shaded3d.is_shaded(v)
    assert not shaded3d.is_shaded({'kind': '3d', 'display': {'m_model': {'m_surfaces': 2}}})
    os.environ['RVT_SHADE7_3D'] = '0'
    try: assert not shaded3d.is_shaded(v)
    finally: os.environ.pop('RVT_SHADE7_3D')


def test_solid_background_colour(monkeypatch):
    seen = {}
    def fake_render(*a, **k): seen.update(k); return b'png', 10, 10
    monkeypatch.setattr(shaded3d, 'render', fake_render)
    import numpy as np
    T = np.zeros((1, 3, 3)); T[0, 1, 0] = 1; T[0, 2, 1] = 1
    monkeypatch.setattr(shaded3d, 'collect', lambda d, vid, m: (T, np.full((1, 3), 200.0), np.ones(1), (np.zeros(3), np.eye(3)[0], np.eye(3)[1], np.eye(3)[2], {'bounds': [[1, -1], [1, -1], [0, 0]], 'proj_dist': 1.0}, True), None))
    monkeypatch.setattr(shaded3d, 'view_background', lambda d, vid: {'m_type': 256, 'm_backgroundColor': 15921906})
    D = type('D', (), {})(); D.doc = {'views': {5: {'kind': '3d'}}}; D.stats = collections.Counter()
    shaded3d.view_image(D, 5, 100)
    assert seen['sky'] == ((242, 242, 242), (242, 242, 242))
