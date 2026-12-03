"""set_num must refuse a NEGATIVE value for a size parameter (Width/Thickness/Length/...), on every year: c5x-opusyears 2026-11-22 saved
'Width on side 2' = -5.0 on the Autodesk Construction 2022 template (research path) AND on the 2024 template through the CLI default
(rvtedit backend): the writer stores it unchecked while Revit's UI never allows a negative width. Offsets/elevations stay signed. No sample needed."""
import os, sys
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from rvtballet import edit

def refused(o):
    try: edit.validate_op(o); return False
    except edit.EditError: return True

def test_negative_size_refused():
    for p in ('Width on side 2', 'Thickness', 'Length', 'Unconnected Height'):
        assert refused({'op': 'set_num', 'eid': 407, 'param': p, 'value': -5.0}), p
    for p, v in (('Height Offset From Level', -5.0), ('Base Offset', -1.0), ('Width on side 2', 5.0), ('Elevation', -3.0)):
        assert not refused({'op': 'set_num', 'eid': 407, 'param': p, 'value': v}), (p, v)
    print('PASS')



def test_negative_pid_only_refused():
    assert refused({'op': 'set_num', 'eid': 407, 'pid': -1234, 'value': -5.0})
    assert not refused({'op': 'set_num', 'eid': 407, 'pid': -1234, 'value': 5.0})
    assert not refused({'op': 'set_num', 'eid': 407, 'pid': -1234, 'param': 'Base Offset', 'value': -5.0})
    print('PASS pid')




def test_zero_size_refused():
    assert refused({'op': 'set_num', 'eid': 407, 'param': 'Width on side 2', 'value': 0.0})
    assert not refused({'op': 'set_num', 'eid': 407, 'param': 'Base Offset', 'value': 0.0})
    print('PASS zero')


if __name__ == "__main__": test_negative_size_refused(); test_negative_pid_only_refused(); test_zero_size_refused()
