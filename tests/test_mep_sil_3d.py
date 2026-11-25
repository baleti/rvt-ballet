"""round MEP curves get silhouette edges in plans and orthographic 3D views (Revit 2024 PDF Snowdon HVAC M000 cover 3D)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.viewdraw import mep_silhouettes


def test_mep_silhouettes(monkeypatch):
    for k in ('RVT_MEP_SIL', 'RVT_MEP_SIL_3D'): monkeypatch.delenv(k, raising=False)
    assert mep_silhouettes('3d', -2008000) and mep_silhouettes('plan', -2008000) and not mep_silhouettes('section', -2008000)
    assert not mep_silhouettes('3d', -2000011)
    monkeypatch.setenv('RVT_MEP_SIL_3D', '0')
    assert not mep_silhouettes('3d', -2008000) and mep_silhouettes('plan', -2008000)
