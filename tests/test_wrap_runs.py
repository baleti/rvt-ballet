"""wrap_text measures a bold RTF run bold (Snowdon cover note: Revit wraps before 'as' because the bold 'Auto' run is wider)"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
from rvtsheets.viewdraw import wrap_text, _font


def test_bold_run_wraps_earlier():
    t = 'aaa Auto bbb ccc dd'
    L = lambda s, b=False: _font('Trebuchet MS', b).getlength(s) / 200
    w = (L(t) + L('aaa ') + L('Auto', True) + L(' bbb ccc dd')) / 2      # between the all-regular and the bold-run width
    assert wrap_text(t, w, 1.0, 'Trebuchet MS') == t
    sty = [[(4 <= k < 8, False) for k in range(len(t))]]
    assert wrap_text(t, w, 1.0, 'Trebuchet MS', styles=sty) == 'aaa Auto bbb ccc\ndd'


def test_styles_mismatch_ignored():
    t = 'aaa bbb'
    assert wrap_text(t, 100, 1.0, 'Trebuchet MS', styles=[[(True, False)]]) == t


if __name__ == '__main__':
    test_bold_run_wraps_earlier(); test_styles_mismatch_ignored(); print('ok')
