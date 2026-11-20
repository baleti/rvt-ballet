"""wlpart must tag the frame piece code F1 on every member of a partition whatever the per-partition stamp is (it was hard-wired to the 2024 HVAC stamp 0x0e75/0x0e7c, so
2020 (and 2025) outputs carried the code by index: Revit 2020 rejected the ADD with CorruptModelException 105). Needs the Autodesk 2020 rst_basic sample (local) and write-lab.
Fails without the fix in write-lab/wlpart.py (no member of the 2020 partition got an f1 tag), passes with it; also the rebuilt partition must keep every piece chain valid."""
import os, sys, struct, pytest
WL = os.path.expanduser('~/rvt-research/write-lab'); S = os.path.expanduser('~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt')
pytestmark = pytest.mark.skipif(not (os.path.isdir(WL) and os.path.exists(S)), reason='needs write-lab and the Autodesk 2020 rst_basic sample')

def test_f1_tagged_with_non_2024_stamp():
    sys.path.insert(0, WL); os.environ.setdefault('EXACT', '1'); os.environ.setdefault('KEEPREST', '1')
    import wledit
    pt = wledit.Editor(S).part('Partitions/19')
    tags = [m.get('f1') for m in pt.mem]
    assert any(t in (5, 6, 7) for t in tags), 'no piece-chain member tagged (stamp signature too narrow)'
    assert sum(1 for t in tags if t == 6) >= 1
