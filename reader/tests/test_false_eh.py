import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from rvt_entities import false_eh
def H(c, f, o, d=-1): return {'m_categroryId': c, 'm_familyId': f, 'm_ownerViewId': o, 'm_designOptionId': d}
def test_triple_65536(): assert false_eh(H(65536, 65536, 65536, 131072))
def test_wrap_ids_legit_in_4byte_years(): assert not false_eh(H(4292967184, 4294967295, 4294967295, 4294967295))
def test_real_builtin(): assert not false_eh(H(-2000112, -1, -1))
def test_small_ids(): assert not false_eh(H(1234, 5678, 90, -1))
def test_missing_fields(): assert not false_eh({})
