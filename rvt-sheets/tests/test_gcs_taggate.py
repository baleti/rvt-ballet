from rvtsheets import gcsched
from tests.test_gcsched import _F, _prims


def _labels(monkeypatch, prims, gate):
    monkeypatch.setattr(gcsched, '_column_box', lambda f, eid: (1.0, 0.0, 9.0))
    monkeypatch.setattr(gcsched, '_type_name', lambda f, eid: 'HSS63.5X63.5X7.9')
    monkeypatch.setattr(gcsched, '_column_fill', lambda vd, f, eid: None)
    monkeypatch.setenv('RVT_GCS_TAGGATE', gate)
    out = gcsched.rebuild({}, _F(None), {'id': 1, 'scale': 100}, prims, vd={})
    return [p for p in out if p.get('part') == 'typelabel']


def test_no_stored_tags_no_labels(monkeypatch):
    # rst_basic S205: the GCS view stores no Structural Column Tag texts; Revit prints no member type labels (2020 / 2022 / 2023)
    assert _labels(monkeypatch, _prims(), '1') == []
    monkeypatch.delenv('RVT_GCS_TAGGATE'); assert gcsched.has_column_tags(_prims()) is False
    assert len(_labels(monkeypatch, _prims(), '0')) == 3


def test_stored_tags_keep_labels(monkeypatch):
    # rst_advanced S-2.x: tags stored (cat -2005018), labels kept
    tag = {'t': 'text', 'text': 'UC356', 'origin': [0, 5], 'size': 1, 'cat': gcsched.COLUMN_TAG_CAT, 'elem': 99, 'layer': 'text'}
    assert gcsched.has_column_tags([tag]) and not gcsched.has_column_tags(_prims())
    monkeypatch.setenv('RVT_GCS_TAGONLY', '0')      # untagged members keep their synthetic label here
    assert len(_labels(monkeypatch, _prims() + [tag], '1')) == 3


def test_label_at_stored_tag(monkeypatch):
    # RVT_GCS_TAGPOS: a label whose stored tag sits off mid-height / off centre prints at the tag (2023 S-2.1 450mm +150 mm, S-2.6 UC356 left)
    tag = {'t': 'text', 'text': 'HSS63.5X63.5X7.9', 'origin': [0, 0], 'size': 1, 'cat': gcsched.COLUMN_TAG_CAT, 'elem': 99, 'layer': 'text'}
    monkeypatch.setenv('RVT_GCS_TAGONLY', '0')
    monkeypatch.setenv('RVT_GCS_TAGPOS', '0')
    base = _labels(monkeypatch, _prims() + [tag], '1')
    ox, oy = base[0]['origin']
    moved = dict(tag, origin=[ox - 1.0, oy + 0.5])
    monkeypatch.setenv('RVT_GCS_TAGPOS', '1')
    got = _labels(monkeypatch, _prims() + [moved], '1')
    assert [round(v, 6) for v in got[0]['origin']] == [round(ox - 1.0, 6), round(oy + 0.5, 6)]
    assert [round(v, 6) for v in got[1]['origin']] == [round(v, 6) for v in base[1]['origin']]      # one tag, used once
    far = dict(tag, origin=[ox + 50.0, oy])                                                             # another cell: not this member's
    assert [round(v, 6) for v in _labels(monkeypatch, _prims() + [far], '1')[0]['origin']] == [round(ox, 6), round(oy, 6)]


def test_untagged_member_no_label(monkeypatch):
    # RVT_GCS_TAGONLY: the view stores tags but none for this member (another cell): no label
    tag = {'t': 'text', 'text': 'HSS63.5X63.5X7.9', 'origin': [0, 0], 'size': 1, 'cat': gcsched.COLUMN_TAG_CAT, 'elem': 99, 'layer': 'text'}
    monkeypatch.setenv('RVT_GCS_TAGPOS', '1'); monkeypatch.setenv('RVT_GCS_TAGONLY', '0')
    base = _labels(monkeypatch, _prims() + [tag], '1'); ox, oy = base[0]['origin']
    far = dict(tag, origin=[ox + 50.0, oy])
    assert len(_labels(monkeypatch, _prims() + [far], '1')) == 3
    monkeypatch.setenv('RVT_GCS_TAGONLY', '1')
    assert len(_labels(monkeypatch, _prims() + [far], '1')) == 0
    assert len(_labels(monkeypatch, _prims() + [dict(tag, origin=[ox, oy])], '1')) == 1
