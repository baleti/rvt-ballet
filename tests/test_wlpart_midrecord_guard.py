"""wlpart.cascade must refuse (not emit an oversize member) when a dirty member holds one record longer than the member limit (no record boundary below LIMIT).
Reproduces the add_fp / r23c defect class: two members that Revit cut mid-record merged into one member > 131088 = CorruptModelException in Revit. Needs the Autodesk HVAC 2024 sample (local) and write-lab; skipped otherwise.
Fails without the guard in write-lab/wlpart.py (cascade used index -1 and kept the merged member)."""
import os, sys, pytest
WL = os.path.expanduser('~/rvt-research/write-lab'); HV = os.path.expanduser('~/c2x-lg/hvac24.rvt')
pytestmark = pytest.mark.skipif(not (os.path.isdir(WL) and os.path.exists(HV)), reason='needs write-lab and the Autodesk HVAC 2024 sample')

def test_merged_midrecord_members_are_refused():
    sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
    import wledit
    pt = wledit.Editor(HV).part('Partitions/21'); pt.LIMIT = 131071
    a, b = pt.mem[61], pt.mem[62]
    assert len(a['raw']) == 131088 and len(b['raw']) == 129941      # one record cut by Revit across two members
    a['raw'] = bytearray(bytes(a['raw']) + bytes(b['raw'])); b['raw'] = bytearray(); a['dirty'] = True
    with pytest.raises(AssertionError, match='no record boundary below the member limit'):
        pt.cascade()
