"""Level heads: style-less solid fills print black, leaders print continuous (Revit 2020 rst_basic S202 'Section Wall')."""
import os
import pytest
from rvtsheets import datums

RST = os.path.expanduser('~/rvt-research/corpus/2020/18_rst_basic_sample_project.rvt')


def _stub(patterns):
    d = datums.Datums.__new__(datums.Datums)
    d.doc = {'fill_patterns': patterns}
    return d


def test_styleless_solid_fill_accepted(monkeypatch):
    d = _stub({3: {'name': 'Solid fill', 'solid': True}, 4: {'name': 'Diagonal up', 'solid': False}})
    assert d._styleless_solid({'t': 'fill', 'gs': None, 'pattern': 3})
    assert d._styleless_solid({'t': 'fill', 'gs': -1, 'pattern': 3})
    assert not d._styleless_solid({'t': 'fill', 'gs': None, 'pattern': 4})       # hatched: not a head quadrant
    assert not d._styleless_solid({'t': 'fill', 'gs': None, 'pattern': None})    # masking / no pattern
    assert not d._styleless_solid({'t': 'fill', 'gs': 23795, 'pattern': 3})      # styled fills take the normal path
    monkeypatch.setenv('RVT_HEAD_STYLELESS_FILL', '0')
    assert not d._styleless_solid({'t': 'fill', 'gs': None, 'pattern': 3})


@pytest.mark.skipif(not os.path.exists(RST), reason='public sample not present')
def test_rst_basic_level_head_quadrants_and_solid_leader(monkeypatch):
    from rvtsheets.decode import Decoder
    from rvtsheets.viewdraw import ViewDrawer
    dec = Decoder(RST); doc = dec.doc()
    vid = [k for k, v in doc['views'].items() if v.get('name') == 'Section Wall'][0]

    def datum_prims():
        return [p for p in ViewDrawer(dec, doc).draw(vid)['prims'] if p.get('layer') == 'datum']
    ds = datum_prims()
    fills = [p for p in ds if p['t'] == 'fill']
    assert len(fills) == 14 and all(p['color'] == [0, 0, 0] for p in fills)      # 7 levels x 2 black quadrants
    leaders = [p for p in ds if p.get('part') == 'leader']
    assert len(leaders) == 2 and all(p['style'].get('dash') is None and len(p['pts']) == 3 for p in leaders)      # Level 2 and Ref Beam system jog
    monkeypatch.setenv('RVT_HEAD_STYLELESS_FILL', '0'); monkeypatch.setenv('RVT_LEADER_SOLID', '0')
    ds = datum_prims()
    assert not [p for p in ds if p['t'] == 'fill'] and not [p for p in ds if p.get('part') == 'leader']
