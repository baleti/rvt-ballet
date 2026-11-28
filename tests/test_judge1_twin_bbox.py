"""c3x-opusjudge 2026-11-28: judge1 compares the bbox of a retyped FamilyInstance with the Revit-made twin.
VM proof (Autodesk Structural 2024): change_type 588559 588556 -> 589760 with m_symbolId left on the old derived symbol opened clean, type
readback 589760, but Revit's bbox was the OLD type's (Y 20.21..23.54, top 1.417) while Revit's own ChangeTypeId twin had Y 19.79..23.96,
top 1.333. Without this check the strict twin compared only untouched elements, so the case PASSed. Synthetic log text, no VM."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import rvt_judge1 as J

EXP = [{'kind': 'param', 'eid': 588559, 'name': 'Type', 'type': 'Changed', 'twin_type': 589760}]
OURS = 'RB 588559 loc=1 2 3 rotdeg=0.0000 group=-1 mark=-\nBB 588559 -101.7433 20.2083 -5.9167 -99.6250 23.5417 1.4167\n'
TWIN = 'TWIN applied\nBB 588559 -101.7433 19.7917 -5.9167 -99.6250 23.9583 1.3333\n'

def test_type_change_ids_are_read_back():
    assert J.bb_ids(EXP) == ['588559']
    assert J.bb_ids([{'kind': 'move', 'eid': 7, 'd': [1, 0, 0]}, {'kind': 'param', 'eid': 9, 'name': 'Mark', 'type': 'String', 'value': 'x'}]) == ['7']
    assert '588559' in J.ids_for(EXP)[0]

def test_stale_geometry_fails():
    v = J.twin_bbox_verdict(TWIN, OURS, J.bb_ids(EXP))
    assert v.startswith('geometry differs from the Revit-made twin'), v

def test_same_geometry_passes_and_missing_line_is_no_verdict():
    assert J.twin_bbox_verdict(OURS, OURS, ['588559']) == ''
    assert J.twin_bbox_verdict('TWIN applied\n', OURS, ['588559']) == ''
    assert J.twin_bbox_verdict(TWIN.replace('19.7917', '19.7920'), TWIN, ['588559']) == ''      # within 1e-3 ft

def test_guest_script_emits_bb_line():
    cs = open(os.path.join(os.path.dirname(J.__file__), 'rvt_judge1.cs')).read()
    assert 'outp.AppendLine("BB " + s' in cs and 'CategoryType.Model' in cs

if __name__ == '__main__':
    for n, f in list(globals().items()):
        if n.startswith('test_'): f()
    print('OK judge1 twin bbox')


def test_strict_rules_also_after_untouched_recode():
    """c3x-opusjudge 2026-11-28 (VM, Structural 2024 non-derived change_type 671837): the first verdict was an 'untouched' FAIL, the twin proved the
    dependent and set PASS, but `strict` had been computed while code was 1, so neither the strict rules nor the bbox check ran and the output
    with the OLD bbox (z -44..-19, Revit twin -23.5..-17.5) PASSed. The strict block must also run for want_strict."""
    src = open(os.path.join(os.path.dirname(J.__file__), 'rvt_judge1.py')).read()
    assert 'if (strict or want_strict) and code == 0:' in src
    t = 'TWIN applied\nBB 671837 -92.2917 -29.7500 -23.5000 -89.2917 -26.7500 -17.5000\n'
    o = 'BB 671837 -92.0417 -29.5000 -44.0000 -89.5417 -27.0000 -19.0000\n'
    assert J.twin_bbox_verdict(t, o, ['671837']).startswith('geometry differs')
