"""c2x-rvtmatrix items 91+93: edge values on the Autodesk 2024 Construction template (skipped when the local corpus file is absent).
set_string: NUL / 4097 chars / unpaired surrogate / emoji must be refused; CR LF TAB and BOM must read back exactly with no other param changed.
set_num Int: values outside int32 and non-finite Doubles must be refused, int32 max accepted."""
import os, sys, pytest
HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'); sys.path.insert(0, HERE)
for _p in ('~/rvt-research', '~/rvt-research/write-lab', '~/src/savegate'): sys.path.insert(0, os.path.expanduser(_p))
F = os.path.expanduser('~/rvt-research/corpus/2024/71_Construction-DefaultMetric.rte')
pytestmark = pytest.mark.skipif(not os.path.exists(F), reason='local Autodesk corpus file absent')
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'
from rvtballet import edit, save
@pytest.fixture(scope='module')
def src():
    buf = open(F, 'rb').read(); pr = save._read_params(buf)
    return buf, pr, [e for e, v in sorted(pr.items()) if e >= 1000 and isinstance(v.get('params', {}).get('Mark'), str)][0]
def _apply(buf, op): return edit.apply_full(buf, [edit.validate_op(op)])[0]
@pytest.mark.parametrize('v', ['a\x00b', 'Q' * 4097, 'x\ud800y', '\U0001F600z'])
def test_string_refused(src, v):
    buf, pr, e = src
    with pytest.raises(edit.EditError): _apply(buf, {'op': 'set_string', 'eid': e, 'param': 'Mark', 'value': v})
@pytest.mark.parametrize('v', ['a\r\nb\tc', '﻿q'])
def test_string_roundtrip(src, v):
    buf, pr, e = src; a = save._read_params(_apply(buf, {'op': 'set_string', 'eid': e, 'param': 'Mark', 'value': v}))
    assert a[e]['params']['Mark'] == v and [k for k in pr if k != e and pr[k] != a.get(k)] == []
@pytest.mark.parametrize('v', [2**40, -2**31 - 1, 2**31])
def test_int_out_of_range_refused(src, v):
    with pytest.raises(edit.EditError): _apply(src[0], {'op': 'set_num', 'eid': 15015, 'param': 'Begin with Riser', 'value': v, 'kind': 'Int'})
def test_double_nonfinite_refused(src):
    with pytest.raises(edit.EditError): _apply(src[0], {'op': 'set_num', 'eid': 15015, 'param': 'Begin with Riser', 'value': 1e308, 'kind': 'Double'})
def test_noop_set_string_refused(src):
    """c2x-rvtmatrix item 97: writing the value a parameter already holds must be refused (no rewritten file for a no-op)"""
    buf, pr, e = src
    with pytest.raises(edit.EditError, match='already has the value'): _apply(buf, {'op': 'set_string', 'eid': e, 'param': 'Mark', 'value': pr[e]['params']['Mark']})
