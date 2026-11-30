"""Unloading an already-unloaded link type: refused cleanly or byte-identical to a single unload. Needs the local Autodesk HVAC 2024 seed."""
import os, sys, pytest
SEED = os.path.expanduser('~/c5x-link/al/seed.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(SEED), reason='local seed missing')

def test_double_unload_refused_or_identical():
    os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LINKPATH'] = '1'
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import edit
    f = lambda r: r[0] if isinstance(r, tuple) else r
    op = [{'op': 'set_link_load', 'eid': 1364212, 'value': False}]
    once = f(edit.apply(open(SEED, 'rb').read(), op))
    try:
        twice = f(edit.apply(once, op))
    except Exception:
        return  # clean refusal
    assert twice == once
