"""c3x-opusjudge 2026-11-28 (item 197): ADD 'at' cases get a Revit-made twin: Revit copies the 'like' template onto 'pos' (CopyElement) and the
copy's bbox is read back; our new element's bbox must equal it. Before, an ADD clone whose cached geometry stayed at the template PASSed on
location alone ('at' checks only the location point). Synthetic log text, no VM."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

EXP = [{'kind': 'at', 'eid': 900001, 'like': 606069, 'pos': [10.0, 2.0, 0.0]}]
OURS_STALE = 'RB 900001 loc=10.000000 2.000000 0.000000 rotdeg=0.0000 group=-1 mark=-\nBB 900001 -1.0000 -1.0000 0.0000 1.0000 1.0000 10.0000\n'
OURS_GOOD = 'RB 900001 loc=10.000000 2.000000 0.000000 rotdeg=0.0000 group=-1 mark=-\nBB 900001 9.0000 1.0000 0.0000 11.0000 3.0000 10.0000\n'
TWIN = 'TWIN applied\nTWINCOPY 606069 -> 950000\nBB 950000 9.0000 1.0000 0.0000 11.0000 3.0000 10.0000\n'

def test_twin_string_has_copyto():
    assert J.twin_string(EXP) == 'copyto|606069|10.0|2.0|0.0'

def test_stale_clone_geometry_fails():
    v = J.twin_add_bbox_verdict(TWIN, OURS_STALE, EXP)
    assert v.startswith('ADD geometry differs from the Revit-made copy'), v

def test_matching_clone_passes_and_no_verdict_cases():
    assert J.twin_add_bbox_verdict(TWIN, OURS_GOOD, EXP) == ''
    assert J.twin_add_bbox_verdict('TWIN applied\nTWINCOPY 606069 -> 950000,950001\n' + TWIN.split('\n', 2)[2], OURS_STALE, EXP) == ''      # copy made 2 elements: ambiguous
    assert J.twin_add_bbox_verdict('TWIN applied\nTWINCOPY 606069 -> 950000\n', OURS_STALE, EXP) == ''      # no BB line for the copy
    assert J.twin_add_bbox_verdict(TWIN, OURS_STALE, [{'kind': 'at', 'eid': 900001, 'pos': [10, 2, 0]}]) == ''      # no template: no twin

def test_guest_reads_back_the_copy():
    cs = open(os.path.join(os.path.dirname(J.__file__), 'rvt_judge1.cs')).read()
    i = cs.index('TWINCOPY')
    assert 'locIds = locIds.Concat(nC.Select' in cs[i:i + 400]

def test_place_twin_for_generated_adds():
    exp = [{'kind': 'at', 'eid': 1028040, 'pos': [10.0, 10.0, 0.0], 'place': {'symbol': 606050, 'level': 680325}}]
    assert J.twin_string(exp) == 'place|606050|680325|10.0|10.0|0.0|Column'
    tw = 'TWIN applied\nTWINPLACE 606050 -> 1028100\nBB 1028100 9.5830 9.5830 -22.9170 10.4170 10.4170 -17.5000\n'
    ours_ok = 'BB 1028040 9.5830 9.5830 -22.9170 10.4170 10.4170 -17.5000\n'
    assert J.twin_add_bbox_verdict(tw, ours_ok, exp) == ''
    assert J.twin_add_bbox_verdict(tw, ours_ok.replace('-17.5000', '-10.0000'), exp).startswith('ADD geometry differs')
    cs = open(os.path.join(os.path.dirname(J.__file__), 'rvt_judge1.cs')).read()
    assert 'TWINPLACE' in cs and 'NewFamilyInstance' in cs
