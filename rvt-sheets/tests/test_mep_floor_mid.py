"""MEP coarse hidden-line sections: cut floors print a halftone outline and a black mid-height line at twice the cut pen (viewdraw.mep_floor_mid_on /
mep_floor_mid_segs, RVT_MEP_FLOOR_MID); measured on Revit 2022 / 2023 PDF rme_basic E301 view 503820 (Section 6) and sheet S545964"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from rvtsheets.viewdraw import mep_floor_mid_on, mep_floor_mid_segs, halftone_style


def test_switch_and_view_gate(monkeypatch):
    monkeypatch.delenv('RVT_MEP_FLOOR_MID', raising=False)                # default on
    assert mep_floor_mid_on({'kind': 'section'}, shaded=False)
    assert not mep_floor_mid_on({'kind': 'section'}, shaded=True)      # shaded riser sections (rme E101): floors are in the shaded image
    assert not mep_floor_mid_on({'kind': 'plan'}, shaded=False)
    monkeypatch.setenv('RVT_MEP_FLOOR_MID', '0')
    assert not mep_floor_mid_on({'kind': 'section'}, shaded=False)


def test_mid_height_line_per_loop():
    # floor 573418 in view 503820: cut 1.747 .. 2.731 ft, Revit's black line at 2.246 (2.239 + Revit's constant .007 page offset)
    slab = [[-129.494, 1.747], [46.258, 1.747], [46.258, 2.731], [-129.494, 2.731], [-129.494, 1.747]]
    thin = [[-102.378, 2.731], [18.874, 2.731], [18.874, 3.223], [-102.378, 3.223], [-102.378, 2.731]]
    segs = mep_floor_mid_segs([slab, thin])
    assert sum(segs[0], []) == pytest.approx([-129.494, 2.239, 46.258, 2.239])
    assert sum(segs[1], []) == pytest.approx([-102.378, 2.977, 18.874, 2.977])


def test_halftone_outline():
    assert halftone_style({'rgb': [0, 0, 0], 'w': 0.5}) == {'rgb': [170, 170, 170], 'w': 0.5}
