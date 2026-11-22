"""c3x-rvtread 390: end to end through sg.save: a header-list entry flipped in an element the edit does not name is refused (reason header_list);
declaring that element as edited removes that reason. Local files (2024 Construction template + 8 flips of item 349/366)."""
import os, sys, pytest
import savegate as sg
from savegate.adapters import RvtAdapter
V = os.path.expanduser('~/c3x-tmp/vm351/'); CTL = V + 'ctl_2024_construction.rte'; FL = V + 'hl_varying1_len143_off14.rte'
pytestmark = pytest.mark.skipif(not (os.path.exists(CTL) and os.path.exists(FL)), reason='local flip files absent')
def _try(tmp_path, man):
    from savegate.rvt_elements import elements
    from test_savegate import cfg
    p = tmp_path / 'x.rte'; p.write_bytes(open(CTL, 'rb').read())
    doc = sg.open_doc(str(p), RvtAdapter(elements_fn=elements), cfg())
    try: sg.save(doc, open(FL, 'rb').read(), man); return ''
    except sg.VerifyFailed as e: return str(e)
def test_flip_refused_with_header_list_reason(tmp_path):
    from savegate.rvt_elements import elements
    ids = sorted(elements(open(CTL, 'rb').read()))
    assert 'header-list' in _try(tmp_path, {'modified': ['el:%d' % ids[0]]})
def test_declared_flip_with_unchanged_element_refused(tmp_path):
    # item 392: naming the flipped id as the edit must not excuse a header-list change when the element's decoded content did not change
    assert 'header-list' in _try(tmp_path, {'modified': ['el:163744']})
