import os
from rvtsheets.viewdraw import wrap_text


def _inset():
    return float(os.environ.get('RVT_SCHED_HDRINSET', '0.0178'))


def test_header_inset_fits_s001_and_commercial():
    # source of truth: rvtsheets/schedule.py default (kept in step)
    src = open(os.path.join(os.path.dirname(__file__), '..', 'rvtsheets', 'schedule.py')).read()
    assert "RVT_SCHED_HDRINSET', '0.0178'" in src
    # 2022 rst_basic S001 'How Do I' note: W 0.87969 ft, em 12.5 pt; Revit's first line ends '... then select the'
    txt = ('To learn more about the contents of the sample project look for the Help Icon        near an element.  Select the icon and then select the '
           'Learning Link parameter in the properties palette.')
    lines = wrap_text(txt, 0.87969 - _inset(), 0.014468, 'Arial').split('\n')
    assert lines[0].endswith('then select the') and lines[1].startswith('Learning')
    # 2020 Commercial cover sheet legend note: Revit wraps inside 0.693 .. 0.7255 ft of a 0.74201 ft schedule
    assert 0.693 < 0.74201 - _inset() <= 0.7255
