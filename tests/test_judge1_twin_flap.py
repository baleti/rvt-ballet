"""c3x-opusjudge 2026-11-28: a 'Revit-made twin also changes X' miss whose SECOND twin of the same edit leaves X equal to the control is
twin-side hash noise (VM, rst_basic 2020 door copy: joist AnalyticalModelStick 1315695 twin hashes e5010b8d / 0b5ccada / eda20078 / e5010b8d over
4 twins, control e5010b8d, every parameter equal). A reproducible twin change, or an unusable second twin, stays a FAIL. Synthetic log text."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

CH = {1315695: 'e5010b8d', 7: 'aaaaaaaa'}

def test_second_twin_equal_control_is_flap():
    t2 = 'TWIN applied\nEH 1315695 e5010b8d\nEH 7 bbbbbbbb\n'
    assert J.twin_flap_ids(t2, CH, [1315695, 7]) == [1315695]      # 7 reproduces: real

def test_unusable_or_missing_second_twin_is_no_flap():
    assert J.twin_flap_ids('EH 1315695 e5010b8d\n', CH, [1315695]) == []      # twin not applied
    assert J.twin_flap_ids('TWIN applied\nFAILURE Error x\nEH 1315695 e5010b8d\n', CH, [1315695]) == []      # rolled back
    assert J.twin_flap_ids('', CH, [1315695]) == []
