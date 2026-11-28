"""set_num kind=Double on Italic/Bold/Underline is refused like the Int form: DimensionStyle/SpotElevationStyle store these flags as Doubles,
the writer accepted Bold=1.0 and 0.5 on Structural 2026 DimensionType 19034, and Revit 2026 (VM judge1 readback) still shows Bold as Integer 0
(c3x-opusjudge 242). Fails without the guard (validate_op returns an op), passes with it."""
import pytest
from rvtballet import edit

@pytest.mark.parametrize('v', [1.0, 0.5, 0.0])
@pytest.mark.parametrize('p', ['Italic', 'Bold', 'Underline'])
def test_double_style_flag_refused(p, v, monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    with pytest.raises(edit.EditError, match='style flag'): edit.validate_op({'op': 'set_num', 'eid': 19034, 'param': p, 'value': v, 'kind': 'Double'})
