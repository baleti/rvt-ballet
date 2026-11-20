"""set_num Int on Italic/Bold/Underline is refused on ANY element (Revit API readback ignores the stored integer: element 0, DimensionStyle, SpotElevationStyle). Fails without the guard, passes with it."""
import pytest
from rvtballet import edit

@pytest.mark.parametrize('eid', [0, 16, 5])
@pytest.mark.parametrize('p', ['Italic', 'Bold', 'Underline'])
def test_refused(p, eid, monkeypatch):
    monkeypatch.setenv('RVTBALLET_EDIT_BACKEND', 'rvtedit')
    with pytest.raises(edit.EditError, match='style flag'): edit.validate_op({'op': 'set_num', 'eid': eid, 'param': p, 'value': 1, 'kind': 'Int'})
