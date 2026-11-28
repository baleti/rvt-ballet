"""c3x-opusjudge 2026-11-28 (item 199): a 'Changed' Type expectation without twin_type gets the twin type id from our output's readback
(real line format from the VM: 'RBP 588559|Type storage=ElementId value=eid:589760 shown=50x87'), so the change gets a Revit-made ChangeTypeId twin."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J
import rvt_expect_check as X

PAR = X.parse_par('RB 588559|Type storage=ElementId value=eid:589760 shown=50x87')

def test_changed_type_gets_twin():
    exp = [{'kind': 'param', 'eid': 588559, 'name': 'Type', 'type': 'Changed'}]
    assert J.twin_string(J.fill_twin_type(exp, PAR)) == 'chtype|588559|589760'
    assert 'twin_type' not in exp[0]      # input not mutated

def test_other_cases_unchanged():
    keep = [{'kind': 'param', 'eid': 588559, 'name': 'Type', 'type': 'Changed', 'twin_type': 7}, {'kind': 'param', 'eid': 588559, 'name': 'Mark', 'type': 'Changed'}, {'kind': 'move', 'eid': 1, 'd': [1, 0, 0]}]
    assert J.fill_twin_type(keep, PAR) == keep
    assert J.fill_twin_type([{'kind': 'param', 'eid': 5, 'name': 'Type', 'type': 'Changed'}], PAR) == [{'kind': 'param', 'eid': 5, 'name': 'Type', 'type': 'Changed'}]

def test_family_and_type_name():
    par = X.parse_par('RB 1363537|Family and Type storage=ElementId value=eid:1363600 shown=x')
    assert J.twin_string(J.fill_twin_type([{'kind': 'param', 'eid': 1363537, 'name': 'Family and Type', 'type': 'Changed'}], par)) == 'chtype|1363537|1363600'
