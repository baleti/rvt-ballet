"""MEP-discipline shaded sections: architectural / structural faces do not hide MEP elements behind them in the shaded image
(shaded3d.mep_arch_noocc, RVT_MEP_ARCH_NOOCC); Revit 2022 PDF rme_basic E301 'Section 18' prints flex duct 490596 and pipe 730453 behind walls 580916 / 573756"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import numpy as np
from rvtsheets.shaded3d import mep_arch_noocc
from rvtsheets.viewdraw import _MEP_DISC

WALL, FLOOR, PIPE, DUCT = -2000011, -2000032, -2008044, -2008000


class _D:
    doc = {'categories': {}}


def test_mep_section_drops_arch(monkeypatch):
    monkeypatch.delenv('RVT_MEP_ARCH_NOOCC', raising=False)     # default on
    monkeypatch.delenv('RVT_MEP_SHADE_PAPER', raising=False)
    keep = mep_arch_noocc(_D(), {'discipline': sorted(_MEP_DISC)[0]}, np.array([WALL, PIPE, FLOOR, DUCT]))
    assert keep.tolist() == [False, True, False, True]


def test_other_disciplines_and_switch(monkeypatch):
    monkeypatch.setenv('RVT_MEP_ARCH_NOOCC', '1')
    assert mep_arch_noocc(_D(), {'discipline': 1}, np.array([WALL, PIPE])) is None          # architectural views keep occlusion
    assert mep_arch_noocc(_D(), {'discipline': sorted(_MEP_DISC)[0]}, np.array([PIPE])) is None
    monkeypatch.setenv('RVT_MEP_ARCH_NOOCC', '0')
    assert mep_arch_noocc(_D(), {'discipline': sorted(_MEP_DISC)[0]}, np.array([WALL, PIPE])) is None
