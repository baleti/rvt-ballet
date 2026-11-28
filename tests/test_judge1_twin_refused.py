"""c3x-opusjudge 237: Revit 2026 refused its own Parameter.Set(Width Factor = 0) in the twin while our saved file opened clean and read 0 back;
judge1 reported 'no usable twin, PASS kept (infra)'. A twin whose parameter Set is refused by Revit must give a FAIL reason; read-only stays infra."""
import rvt_judge1 as J
REFUSED = 'T_OPEN 11417\nRESULT fail phase=twin Exception: twin parameter set refused Width Factor\nEXFULL System.Exception: twin parameter set refused Width Factor  |    at Submission#0'
def test_set_refused_is_fail():
    r = J.twin_refused(REFUSED)
    assert r.startswith('Revit refuses the same edit') and 'Width Factor' in r
def test_argument_exception_is_fail():
    assert J.twin_refused('RESULT fail phase=twin Autodesk.Revit.Exceptions.ArgumentOutOfRangeException: value out of range')
def test_read_only_param_stays_infra():
    assert J.twin_refused('RESULT fail phase=twin Exception: twin parameter unusable Define Thermal Properties by') == ''
def test_applied_twin_and_none():
    assert J.twin_refused('TWIN applied\nRESULT ok') == '' and J.twin_refused(None) == ''
