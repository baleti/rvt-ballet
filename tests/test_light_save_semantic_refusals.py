"""The limited-verification SAVE AS (save_as_light) must apply the same semantic refusals as SAVE AS (save.group_warning: connected MEP move/rotate,
joined move, joined family-instance delete; all measured in the Revit VM) and must refuse every non-parameter op (no read-back exists for them there).
Before the fix save_as_light never called group_warning and wrote such outputs. Autodesk 2024 Construction template."""
import os, sys, glob, tempfile, shutil, hashlib
os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; T = tempfile.mkdtemp()
os.environ['SAVEGATE_JOURNAL'] = T + '/j'; os.environ['SAVEGATE_CACHE'] = T + '/c'
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path[:0] = [os.path.expanduser(p) for p in ('~/rvt-research', '~/rvt-research/write-lab')]
import pytest
from rvtballet import save, edit
F = (glob.glob(os.path.expanduser('~/rvt-research/corpus/2024/*Construction-DefaultMetric.rte')) or [None])[0]
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
pytestmark = pytest.mark.skipif(not F, reason='Autodesk 2024 template missing')

@pytest.fixture(scope='module')
def setup():
    import rvt_params
    src = T + '/s.rte'; shutil.copy(F, src)
    g = lambda x: (x.get('params', x) if isinstance(x, dict) else {})
    E = next(e for e, d in rvt_params.params(src).items() if g(d).get('Comments') == '')
    yield src, E
    shutil.rmtree(T, ignore_errors=True)

def _light(src, E, name, before=None):
    ss = save.SaveSessions(); dest = T + '/o_%s.rte' % name; h0 = sha(src)
    try:
        save.add_edit(ss, 'm', src, edit.validate_op({'op': 'set_string', 'eid': E, 'param': 'Comments', 'value': 'lt'}))
        if before: before()
        return save.save_as_light(ss, 'm', src, dest), dest
    finally:
        for d in ss.docs.values(): d.close()
        assert sha(src) == h0

def test_refusal_from_group_warning_blocks_light_save(setup, monkeypatch):
    src, E = setup
    def gw(ss, mid, buf): raise edit.EditError('element 7: move/rotate refused, it is connected to 4 MEP element(s)')
    monkeypatch.setattr(save, 'group_warning', gw)
    with pytest.raises(edit.EditError, match='connected to 4'): _light(src, E, 'a')
    assert not os.path.exists(T + '/o_a.rte')

@pytest.mark.parametrize('op', ['delete', 'move', 'rotate', 'add'])
def test_geometry_ops_refused_on_light_path(setup, monkeypatch, op):
    """item 109: _light_readback reads back parameter edits only; a delete skipped the survivor / dangling-reference checks (2024 HVAC: deleting connected
    fitting 1467511 leaves 3 ducts naming it in m_deletion, which Revit deletes on open). Limited SAVE AS now refuses every non-parameter op."""
    src, E = setup
    from rvtballet.lightverify import LightVerifyFailed
    with pytest.raises(LightVerifyFailed, match=op): _light(src, E, 'b' + op, before=lambda: monkeypatch.setattr(edit, 'compose', lambda ops: [{'op': op, 'eid': 7}]))
    assert not os.path.exists(T + '/o_b%s.rte' % op)

def test_plain_light_save_still_writes_and_carries_warning(setup, monkeypatch):
    src, E = setup
    monkeypatch.setattr(save, 'group_warning', lambda ss, mid, buf: 'element %d is part of a group (test)' % E)
    r, dest = _light(src, E, 'c')
    assert os.path.exists(dest) and any('part of a group (test)' in w for w in r.get('warnings', [])), r.get('warnings')
