import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'tools'))
import rvt_batch_judge as b

def test_rows_and_verdicts():
    t = ('ROW\ta\tok\t12\tFAILURE Warning x; DIALOG Dialog_Revit_DocWarnDialog; \n'
         'ROW\tb\tfail\t700\tCorruptModelException: ... (CArchiveException 105)\n'
         'ROW\tc\tok\t10\tDIALOG Dialog_Revit_RepairX; \n'
         'ROW\td\tok\t10\tFAILURE Error boom; \nBATCHDONE 4\n')
    r = b.parse_rows(t)
    assert set(r) == {'a', 'b', 'c', 'd'}
    v = {k: b.row_verdict(x[0], x[2])[0] for k, x in r.items()}
    assert v == {'a': 'PASS', 'b': 'FAIL', 'c': 'FAIL', 'd': 'FAIL'}
