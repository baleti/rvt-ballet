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
    assert len(_labels(monkeypatch, _prims() + [tag], '1')) == 3
