"""single-line pipes (coarse / medium plans) print no cut region: a sloped sanitary pipe crossing the cut plane otherwise draws a long tapered
sliver outline (Revit 2024 PDF Snowdon Plumbing P100: none; P .797 -> .806)"""
import os, sys, inspect
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def test_cut_loop_skips_singleline_pipes():
    src = inspect.getsource(viewdraw.ViewDrawer._draw)
    i = src.index('# cut regions'); j = src.index('_plane_section(uvw', i)
    block = src[i:j]
    assert 'PIPE_CAT, PIPE_FITTING_CAT' in block and "RVT_PIPE_SINGLELINE_NOCUT" in block and 'pipe_singleline_cut_skipped' in block
    assert "<= 2" in block                                     # coarse and medium detail; fine keeps the double-line cut
