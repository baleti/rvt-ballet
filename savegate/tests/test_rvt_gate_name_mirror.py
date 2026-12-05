"""c4x-opusyears 221: a half rename of a name-mirror pair (type + FamSymSurrogate, Family + FamilySurrogate) must be refused by the gate
(name_mirror); Revit renames both halves together (VM strict twins). Half renames are made with the writer's internal surrogate pass
(the route a raw new_bytes caller could take); the product co-rename and the identity must not be flagged. Autodesk 2025 Construction
template from the local corpus (skipped when absent). Run: python3 -m pytest tests/test_rvt_gate_name_mirror.py -s"""
import os, sys, tempfile, shutil, pytest
SRC = os.path.expanduser('~/rvt-research/corpus/2025/74_Construction-DefaultMetric.rte')
RB = os.path.expanduser('~/src/rvt-ballet')
pytestmark = pytest.mark.skipif(not (os.path.exists(SRC) and os.path.isdir(RB)), reason='corpus or rvt-ballet absent (local only)')

def _flags(b0, b1):
    from savegate.adapters import RvtAdapter
    from savegate.rvt_elements import elements
    ad = RvtAdapter(elements_fn=elements); ad.snapshot(b0); ad.snapshot(b1)
    return ad.extra_checks({})

def _edit():
    os.environ.setdefault('RVTBALLET_EDIT_BACKEND', 'rvtedit'); os.environ.setdefault('RVT_GEOM', '1')
    for p in (RB, os.path.expanduser('~/rvt-research/write-lab'), os.path.expanduser('~/rvt-research')):
        if p not in sys.path: sys.path.insert(0, p)
    from rvtballet import edit
    return edit

def _half(edit, op):
    d = tempfile.mkdtemp(prefix='c221-')
    try:
        a, b = d + '/in.rte', d + '/out.rte'; shutil.copy(SRC, a)
        edit._rvtedit_pass(a, b, [op]); return open(b, 'rb').read()
    finally: shutil.rmtree(d, ignore_errors=True)

def test_name_mirror():
    edit = _edit(); b0 = open(SRC, 'rb').read()
    assert not [f for f in _flags(b0, b0) if f[0] == 'name_mirror']
    full = edit.apply_full(b0, [edit.validate_op({'op': 'set_string', 'eid': 407, 'field': 'SymbolInfo.m_name', 'value': 'c221 both'})])[0]
    assert full != b0 and not [f for f in _flags(b0, full) if f[0] == 'name_mirror']
    for eid, sid, fld in ((407, 408, 'FamilySurrogateBase.m_name'), (299184, 299518, 'FamilySurrogateBase.m_name')):
        h = _half(edit, {'op': 'set_string', 'eid': sid, 'field': fld, 'value': 'c221 half', 'match': None, '_surrogate_of': eid})
        assert h != b0
        fl = _flags(b0, h); print(eid, sid, 'flags', sorted({k for k, _ in fl}))
        assert [f for f in fl if f[0] == 'name_mirror' and str(eid) in f[1]], fl
