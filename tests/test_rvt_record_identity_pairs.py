"""RvtAdapter._record_identity on real Revit-validated edit pairs (Autodesk 2024 sample projects, local only, skipped when absent):
the declared elements may change, nothing else may (c7x-fam2020 11-14)."""
import os, pytest
from savegate.adapters import RvtAdapter
H = os.path.expanduser('~')
ADD = (H + '/c3x-tmp/rvtadd/aw/src.rvt', H + '/c3x-tmp/rvtadd/aw2/valid.rvt')           # wall 1028040 added (Revit 2024 VM PASS)
DEL = (H + '/rb-tmp/res24_base.rvt', H + '/rb-tmp/c5x_door24del2.rvt')                # door 147505 + tag 233172 deleted
MOD = (H + '/rb-tmp/res24_base.rvt', H + '/rb-tmp/c3x_mark2.rvt')                     # Mark of 159330 and 159377 changed

def _chk(pair, manifest):
    return RvtAdapter()._record_identity([open(pair[0], 'rb').read(), open(pair[1], 'rb').read()], manifest)

@pytest.mark.skipif(not all(os.path.exists(p) for p in ADD), reason='local pair absent')
def test_add_declared_ok_and_undeclared_refused():
    assert _chk(ADD, {'added': ['el:1028040']}) == []
    assert _chk(ADD, {'modified': ['el:1']})          # new records with no add declared

@pytest.mark.skipif(not all(os.path.exists(p) for p in DEL), reason='local pair absent')
def test_delete_declared_ok_and_under_declared_refused():
    assert _chk(DEL, {'deleted': ['el:147505', 'el:233172']}) == []
    assert _chk(DEL, {'deleted': ['el:147505']})

@pytest.mark.skipif(not all(os.path.exists(p) for p in MOD), reason='local pair absent')
def test_modify_declared_ok_and_other_element_refused():
    assert _chk(MOD, {'modified': ['el:159330', 'el:159377']}) == []
    assert _chk(MOD, {'modified': ['el:159330']})
