import os, sys, struct, pytest
LAB = os.path.expanduser('~/rvt-research/write-lab')
pytestmark = pytest.mark.skipif(not os.path.exists(os.path.join(LAB, 'frontnew.py')), reason='lab module absent')

def _chain(ids, W=8):
    b = b''
    for i in ids: body = b'x' * 10; b += i.to_bytes(W, 'little') + struct.pack('<I', 10) + body + struct.pack('<I', 10)
    return b + b'\xff' * W

def test_front_new_count():
    sys.path.insert(0, LAB); import frontnew
    assert frontnew.front_new_count(_chain([5, 3, 9, 4]), 8) == 0              # Revit no-edit base: nothing above the rest
    assert frontnew.front_new_count(_chain([10, 11, 3, 9, 4]), 8) == 2          # two new ids in front (Revit-made 2-wall base)
    assert frontnew.front_new_count(_chain([20, 21, 22, 3, 9]), 8) == 3

def test_guard_wired():
    for p in (os.path.join(LAB, 'rvtgen.py'), os.path.expanduser('~/rvt-research/edit-lab/rvtgen_e.py')):
        assert 'front_new_count' in open(p).read()
