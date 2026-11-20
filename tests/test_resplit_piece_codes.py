"""Frame piece codes (F1, 4 bytes at offset 8 of the 32-byte frame before a member: 4 ordinary, 6/7/5 first/middle/last piece of a record Revit cut mid-record) must follow their members.
Reproduces the add_fp defect (c5x-opusdiag, 2026-11-20): the lab writer kept the codes by member INDEX; after a merge + re-split of the two pieces of the HVAC 2024 giant record (members 61, 62) the codes
sat on the wrong members (6 on an ordinary member, 5 on the first piece, 4 on the last piece) and Revit 2024 rejected the file (CArchiveException 105); fixing only these codes made it open (VM, 2 repeats).
Needs the Autodesk HVAC 2024 sample (local) and write-lab; skipped otherwise. Fails without the f1 tagging in write-lab wlpart.py / the f1 copy in tools/rvt_resplit.py."""
import os, sys, subprocess, struct, pytest
WL = os.path.expanduser('~/rvt-research/write-lab'); HV = os.path.expanduser('~/c2x-lg/hvac24.rvt'); T = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools')
pytestmark = pytest.mark.skipif(not (os.path.isdir(WL) and os.path.exists(HV)), reason='needs write-lab and the Autodesk HVAC 2024 sample')

def codes(path):
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
    from rvtballet import segedit as S
    P = S.SegPart(path, 'Partitions/21'); out = []
    for k in range(1, len(P.mem)):
        fr = P.frame_before(k)[1]; c = struct.unpack_from('<I', fr, 8)[0]
        if c != 4: out.append((c, P.mem[k][2]))
    return out

def test_merge_then_resplit_keeps_piece_codes(tmp_path):
    merged, back = str(tmp_path / 'merged.rvt'), str(tmp_path / 'back.rvt')
    subprocess.run([sys.executable, os.path.join(T, 'rvt_memmerge.py'), HV, merged, 'Partitions/21', '61', HV, '61'], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(T, 'rvt_resplit.py'), merged, back, 'Partitions/21', '61', HV, '61'], check=True, capture_output=True)
    assert codes(back) == codes(HV)

def test_rvt_pieces_predicts_hvac_verdicts(tmp_path):
    """offline predictor tools/rvt_pieces.py: the untouched Autodesk original and the properly re-split file are clean; the merged file (Revit 2024 rejects it, M_merge) is flagged"""
    merged = str(tmp_path / 'merged.rvt'); back = str(tmp_path / 'back.rvt'); P = os.path.join(T, 'rvt_pieces.py')
    subprocess.run([sys.executable, os.path.join(T, 'rvt_memmerge.py'), HV, merged, 'Partitions/21', '61', HV, '61'], check=True, capture_output=True)
    subprocess.run([sys.executable, os.path.join(T, 'rvt_resplit.py'), merged, back, 'Partitions/21', '61', HV, '61'], check=True, capture_output=True)
    assert subprocess.run([sys.executable, P, HV]).returncode == 0
    assert subprocess.run([sys.executable, P, back]).returncode == 0
    assert subprocess.run([sys.executable, P, merged]).returncode == 1
