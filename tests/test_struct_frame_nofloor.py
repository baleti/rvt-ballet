"""structural plans: floors do not hide framing edges (rst_basic 2023 S101 Level 1: joists of a joist system under the slab are drawn)"""
import os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw
from rvtsheets.hlr import DepthBuffer


def test_gate():
    assert viewdraw.struct_frame_nofloor({'kind': 'plan', 'discipline': 2}, False)
    assert not viewdraw.struct_frame_nofloor({'kind': 'plan', 'discipline': 1}, False)
    assert not viewdraw.struct_frame_nofloor({'kind': 'plan', 'discipline': 2}, True)
    assert not viewdraw.struct_frame_nofloor({'kind': 'section', 'discipline': 2}, False)
    os.environ['RVT_STRUCT_FRAME_NOFLOOR'] = '0'
    try: assert not viewdraw.struct_frame_nofloor({'kind': 'plan', 'discipline': 2}, False)
    finally: os.environ.pop('RVT_STRUCT_FRAME_NOFLOOR')


def test_floor_free_buffer_keeps_joist():
    floor = np.array([[[0, 0, 5.0], [10, 0, 5.0], [10, 10, 5.0]], [[0, 0, 5.0], [10, 10, 5.0], [0, 10, 5.0]]])
    joist = np.array([[[5, 1, 4.0], [5, 9, 4.0]]])
    db = DepthBuffer(0, 0, 10, 10, 0.1); db.add(floor)
    nf = DepthBuffer(0, 0, 10, 10, 0.1)
    assert db.visible_parts(joist, 0.2) == [] and len(nf.visible_parts(joist, 0.2)) == 1
