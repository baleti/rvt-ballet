import os, sys, pytest
from savegate.adapters import _rvt_contents_damage
VGS = os.path.expanduser('~/rvt-research/vg-scenes/2024_vg_worksets.rvt')


@pytest.mark.skipif(not os.path.exists(VGS), reason='local scene absent')
def test_worksets_contents_tail_not_flagged():
    sys.path.insert(0, os.path.expanduser('~/rvt-research/write-lab'))
    import cfb
    d = cfb.CFB(open(VGS, 'rb').read()).streams()['Contents'].data
    assert not [e for e in _rvt_contents_damage(d) if 'after the gzip block' in e]
    assert [e for e in _rvt_contents_damage(d + bytes(100)) if 'after the gzip block' in e]   # still bounded
