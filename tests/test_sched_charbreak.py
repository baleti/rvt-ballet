"""a one-word schedule heading wider than its column breaks by characters (Revit 2022 PDF rme_basic M701 'Manufactur' / 'er')"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets.schedule import char_break
from rvtsheets.viewdraw import _font

EM = 0.010416666666666668 * 1.3888888888888888


def test_manufacturer_breaks_like_revit():
    if _font('Arial', False) is None: return
    assert char_break('Manufacturer', 0.0833, EM, 'Arial') == ['Manufactur', 'er']


def test_fits_or_has_space_or_switch():
    assert char_break('Mark', 0.0833, EM, 'Arial') is None
    assert char_break('Family and Type', 0.01, EM, 'Arial') is None          # spaces wrap by the existing rule
    os.environ['RVT_SCHED_CHARWRAP'] = '0'
    try: assert char_break('Manufacturer', 0.0833, EM, 'Arial') is None
    finally: os.environ.pop('RVT_SCHED_CHARWRAP')
