import os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.vg import linkdraw as LD


def test_resolve_path_prefix_and_scene_names():
    with tempfile.TemporaryDirectory() as d:
        for n in ('46_Snowdon_Towers_Sample_Facades.rvt', '2026_vg_link_target.rvt', '2026_vg_links.rte'): open(os.path.join(d, n), 'w').close()
        host = os.path.join(d, '43_Snowdon_Towers_Sample_Structural.rvt'); open(host, 'w').close()
        assert LD.resolve_path(host, 'Snowdon Towers Sample Facades.rvt').endswith('46_Snowdon_Towers_Sample_Facades.rvt')
        assert LD.resolve_path(os.path.join(d, '2026_vg_links.rte'), 'C:\\wl\\vg_link_target.rvt').endswith('2026_vg_link_target.rvt')
        assert LD.resolve_path(host, 'Missing.rvt') is None


def test_host_frame_maps_to_same_view_coordinates():
    th = 0.7; R = np.array([[np.cos(th), -np.sin(th), 0], [np.sin(th), np.cos(th), 0], [0, 0, 1.0]]); t = np.array([5.0, -3.0, 2.0])
    v = {'origin': [1.0, 2.0, 0.0], 'right': [1, 0, 0], 'up': [0, 1, 0], 'dir': [0, 0, 1], 'crop': {}}
    w = LD.host_to_link_view(v, R, t, {'range': {'cut': 3.0, 'levels': []}})
    pL = np.array([4.0, 1.0, 0.5]); pH = R @ pL + t
    uvH = [(pH - v['origin']) @ np.array(v[k]) for k in ('right', 'up')]
    uvL = [(pL - np.array(w['origin'])) @ np.array(w[k]) for k in ('right', 'up')]
    assert np.allclose(uvH, uvL)


def test_halftone_mixes_with_white():
    p = LD._halftone({'style': {'rgb': [0, 100, 200], 'halftone': False}, 'fill': [0, 0, 0]})
    assert p['style']['rgb'] == [128, 178, 228] and p['style']['halftone'] and p['fill'] == [128, 128, 128]
