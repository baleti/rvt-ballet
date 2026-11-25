"""structural plans showing hidden lines: covered foundation edges are dashed, foundation lines under another foundation dropped
(Revit 2023 PDF rst_advanced S-1.0 '01 - Entry Level': dashed piles under their caps, no pile centre crosses)"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvtsheets import viewdraw


def _v(disc=2, hid=1, kind='plan'):
    return {'kind': kind, 'discipline': disc, 'display': {'m_model': {'m_showHiddenLinesVal': hid}}}


def test_gate():
    assert viewdraw.fnd_hidden_dashed(_v()) and viewdraw.fnd_hidden_dashed(_v(hid=2))
    assert not viewdraw.fnd_hidden_dashed(_v(hid=0)) and not viewdraw.fnd_hidden_dashed(_v(disc=1)) and not viewdraw.fnd_hidden_dashed(_v(kind='section'))
    os.environ['RVT_FND_HIDDEN'] = '0'
    try: assert not viewdraw.fnd_hidden_dashed(_v())
    finally: os.environ.pop('RVT_FND_HIDDEN')


def test_hidden_pattern_lookup():
    d = viewdraw.ViewDrawer.__new__(viewdraw.ViewDrawer)
    d.doc = {'line_patterns': {5: {'name': 'Dash'}, 21: {'name': 'Hidden'}, 9: {'name': 'Hidden 3/32"'}}}
    assert d._hidden_pattern() == 21
    d.doc = {'line_patterns': {9: {'name': 'Hidden 3/32"'}}}
    assert d._hidden_pattern() == 9
