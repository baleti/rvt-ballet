"""Two set_link_path ops in one batch must not put two link types on one path (case variant). Needs the local Autodesk HVAC 2024 seed."""
import os, sys, pytest
SEED = os.path.expanduser('~/c5x-link/al/seed.rvt')
pytestmark = pytest.mark.skipif(not os.path.exists(SEED), reason='local seed missing')

def test_batch_duplicate_path_refused():
    os.environ['RVTBALLET_EDIT_BACKEND'] = 'rvtedit'; os.environ['RVTBALLET_ENABLE_LINKPATH'] = '1'
    for p in ('~/rvt-research', '~/rvt-research/write-lab', '~/rvt-research/edit-lab'): sys.path.insert(0, os.path.expanduser(p))
    from rvtballet import edit
    buf = open(SEED, 'rb').read()
    with pytest.raises(Exception, match='same edit batch'):
        edit.apply(buf, [{'op': 'set_link_path', 'eid': 1364212, 'value': 'C:\\x\\p.rvt'}, {'op': 'set_link_path', 'eid': 1367753, 'value': 'c:\\X\\P.rvt'}])
